"""
Automated unit tests for Database Models, Relationships, Cascades, and CRUD operations
"""
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select

from app.database.crud import UserCRUD, ApiKeyCRUD, ConversationCRUD, MessageCRUD
from app.models import User, UserApiKey, Conversation, Message
from app.schemas.user import UserCreate


@pytest.mark.asyncio
async def test_user_crud_lifecycle(db_session):
    """Test creating, reading, updating, and deleting a user."""
    # 1. Create
    user_in = UserCreate(email="alice@example.com", username="alice", password="password123")
    user = await UserCRUD.create(db_session, user_in, hashed_password="hashed_pw_alice")
    await db_session.commit()
    assert user.id is not None
    assert user.email == "alice@example.com"
    assert user.username == "alice"
    assert user.hashed_password == "hashed_pw_alice"

    # 2. Get by ID
    by_id = await UserCRUD.get_by_id(db_session, user.id)
    assert by_id is not None
    assert by_id.username == "alice"

    # 3. Get by Email
    by_email = await UserCRUD.get_by_email(db_session, "alice@example.com")
    assert by_email is not None
    assert by_email.id == user.id

    # 4. Get by Username
    by_username = await UserCRUD.get_by_username(db_session, "alice")
    assert by_username is not None
    assert by_username.id == user.id

    # 5. Update
    updated = await UserCRUD.update(db_session, user, {"username": "alice_updated"})
    await db_session.commit()
    assert updated.username == "alice_updated"

    # 6. Delete
    deleted = await UserCRUD.delete(db_session, user)
    await db_session.commit()
    assert deleted is True
    assert await UserCRUD.get_by_id(db_session, user.id) is None


@pytest.mark.asyncio
async def test_user_uniqueness_constraints(db_session):
    """Verify email and username unique constraints."""
    user1 = UserCreate(email="unique@example.com", username="unique_user", password="password123")
    await UserCRUD.create(db_session, user1, "hash1")
    await db_session.commit()

    # Duplicate email
    with pytest.raises(IntegrityError):
        dup_email = UserCreate(email="unique@example.com", username="other_user", password="password123")
        await UserCRUD.create(db_session, dup_email, "hash2")
        await db_session.commit()
    await db_session.rollback()

    # Duplicate username
    with pytest.raises(IntegrityError):
        dup_name = UserCreate(email="other@example.com", username="unique_user", password="password123")
        await UserCRUD.create(db_session, dup_name, "hash3")
        await db_session.commit()
    await db_session.rollback()


@pytest.mark.asyncio
async def test_api_key_encryption_and_crud(db_session):
    """Test API key storage, transparent encryption at rest, and masked responses."""
    user_in = UserCreate(email="bob@example.com", username="bob", password="password123")
    user = await UserCRUD.create(db_session, user_in, "hash_bob")
    await db_session.commit()

    plain_key = "gsk_bob_very_secret_key_123456789"
    key_record = await ApiKeyCRUD.create_or_update(
        db_session,
        user_id=user.id,
        provider="groq",
        plain_key=plain_key,
        selected_model="llama-3.3-70b-versatile",
    )
    await db_session.commit()

    assert key_record.id is not None
    assert key_record.provider == "groq"
    # Verify encrypted at rest: stored ciphertext must NOT contain plaintext key
    assert plain_key not in key_record.encrypted_key

    # Retrieve decrypted for internal AI client use
    decrypted = await ApiKeyCRUD.get_decrypted_key(db_session, user.id, "groq")
    assert decrypted == plain_key

    # Retrieve masked response for client/UI
    response = ApiKeyCRUD.to_response(key_record)
    assert response.provider == "groq"
    assert response.key_preview.startswith("gsk_")
    assert response.key_preview.endswith("6789")
    assert plain_key not in response.key_preview

    # Upsert (update existing key for same provider)
    new_plain = "gsk_bob_updated_key_999999999"
    updated_key = await ApiKeyCRUD.create_or_update(
        db_session,
        user_id=user.id,
        provider="groq",
        plain_key=new_plain,
        selected_model="mixtral-8x7b-32768",
    )
    await db_session.commit()
    assert updated_key.id == key_record.id
    assert updated_key.selected_model == "mixtral-8x7b-32768"
    assert await ApiKeyCRUD.get_decrypted_key(db_session, user.id, "groq") == new_plain

    # Delete
    deleted = await ApiKeyCRUD.delete(db_session, user.id, "groq")
    await db_session.commit()
    assert deleted is True
    assert await ApiKeyCRUD.get_by_provider(db_session, user.id, "groq") is None


@pytest.mark.asyncio
async def test_conversation_and_messages_lifecycle(db_session):
    """Test conversation creation, message addition, and chronological ordering."""
    user_in = UserCreate(email="carol@example.com", username="carol", password="password123")
    user = await UserCRUD.create(db_session, user_in, "hash_carol")
    await db_session.commit()

    # Create conversation
    conv = await ConversationCRUD.create(
        db_session, user_id=user.id, title="Voice Chat with Mira", language="en"
    )
    await db_session.commit()
    assert conv.id is not None
    assert conv.title == "Voice Chat with Mira"
    assert conv.language == "en"

    # Add messages
    m1 = await MessageCRUD.create(
        db_session,
        conversation_id=conv.id,
        sender="user",
        text="Hello MIRA, what can you do?",
        language="en",
    )
    m2 = await MessageCRUD.create(
        db_session,
        conversation_id=conv.id,
        sender="mira",
        text="I am MIRA, your voice assistant. I can converse in English, Hindi, and Telugu.",
        language="en",
        duration_ms=4500,
    )
    await db_session.commit()

    # Refresh messages relationship on conv
    await db_session.refresh(conv, attribute_names=["messages"])

    # Verify conversation with messages
    assert len(conv.messages) == 2
    assert conv.messages[0].sender == "user"
    assert conv.messages[0].text == "Hello MIRA, what can you do?"
    assert conv.messages[1].sender == "mira"
    assert conv.messages[1].duration_ms == 4500

    # User isolation: another user cannot access this conversation
    other_conv = await ConversationCRUD.get_by_id(db_session, conv.id, "random-other-user-id")
    assert other_conv is None


@pytest.mark.asyncio
async def test_cascading_deletes(db_session):
    """Verify that deleting a User automatically cascades and deletes all related API keys, conversations, and messages."""
    user_in = UserCreate(email="dave@example.com", username="dave", password="password123")
    user = await UserCRUD.create(db_session, user_in, "hash_dave")
    await db_session.commit()

    user_id = user.id

    # Add an API key
    await ApiKeyCRUD.create_or_update(
        db_session, user_id, "gemini", "AIzaSyDaveKey12345"
    )

    # Add a conversation and message
    conv = await ConversationCRUD.create(db_session, user_id, "Dave's Conv", "hi")
    conv_id = conv.id
    await MessageCRUD.create(db_session, conv_id, "user", "नमस्ते मीरा", "hi")
    await db_session.commit()

    # Verify records exist before delete
    keys_before = await ApiKeyCRUD.get_all_for_user(db_session, user_id)
    assert len(keys_before) == 1
    conv_before = await ConversationCRUD.get_by_id(db_session, conv_id, user_id)
    assert conv_before is not None

    # Delete User
    await UserCRUD.delete(db_session, user)
    await db_session.commit()

    # Verify cascades: all related records must now be gone from the database
    keys_after = await db_session.execute(
        select(UserApiKey).where(UserApiKey.user_id == user_id)
    )
    assert len(keys_after.scalars().all()) == 0

    convs_after = await db_session.execute(
        select(Conversation).where(Conversation.user_id == user_id)
    )
    assert len(convs_after.scalars().all()) == 0

    msgs_after = await db_session.execute(
        select(Message).where(Message.conversation_id == conv_id)
    )
    assert len(msgs_after.scalars().all()) == 0
