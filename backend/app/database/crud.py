"""
MIRA Backend - Database CRUD Operations
"""
import logging
from typing import Optional, List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, desc
from sqlalchemy.orm import selectinload

from app.models.user import User
from app.models.api_key import UserApiKey
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.user import UserCreate
from app.schemas.api_key import ApiKeyResponse
from app.utils.crypto import encrypt_api_key, decrypt_api_key, mask_api_key

logger = logging.getLogger("mira.crud")


# ============================================================================
# User CRUD
# ============================================================================

class UserCRUD:
    @staticmethod
    async def create(session: AsyncSession, user_in: UserCreate, hashed_password: str) -> User:
        """Create a new user with pre-hashed password."""
        user = User(
            email=user_in.email.lower().strip(),
            username=user_in.username.strip(),
            hashed_password=hashed_password,
        )
        session.add(user)
        await session.flush()
        await session.refresh(user)
        return user

    @staticmethod
    async def get_by_id(session: AsyncSession, user_id: str) -> Optional[User]:
        """Fetch user by primary key ID."""
        result = await session.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalars().first()

    @staticmethod
    async def get_by_email(session: AsyncSession, email: str) -> Optional[User]:
        """Fetch user by unique email."""
        result = await session.execute(
            select(User).where(User.email == email.lower().strip())
        )
        return result.scalars().first()

    @staticmethod
    async def get_by_username(session: AsyncSession, username: str) -> Optional[User]:
        """Fetch user by unique username."""
        result = await session.execute(
            select(User).where(User.username == username.strip())
        )
        return result.scalars().first()

    @staticmethod
    async def update(session: AsyncSession, user: User, update_data: Dict[str, Any]) -> User:
        """Update user fields."""
        for field, value in update_data.items():
            if value is not None and hasattr(user, field):
                setattr(user, field, value)
        await session.flush()
        await session.refresh(user)
        return user

    @staticmethod
    async def delete(session: AsyncSession, user: User) -> bool:
        """Delete user (cascades to api_keys, conversations, messages)."""
        await session.delete(user)
        await session.flush()
        return True


# ============================================================================
# UserApiKey CRUD (with transparent encryption at rest)
# ============================================================================

class ApiKeyCRUD:
    @staticmethod
    async def create_or_update(
        session: AsyncSession,
        user_id: str,
        provider: str,
        plain_key: str,
        selected_model: Optional[str] = None,
        custom_endpoint: Optional[str] = None,
    ) -> UserApiKey:
        """
        Encrypt and store user's AI provider API key.
        Upserts if the provider configuration already exists for this user.
        """
        encrypted = encrypt_api_key(plain_key)
        normalized_provider = provider.lower().strip()

        # Check existing
        result = await session.execute(
            select(UserApiKey).where(
                UserApiKey.user_id == user_id,
                UserApiKey.provider == normalized_provider,
            )
        )
        existing = result.scalars().first()

        if existing:
            existing.encrypted_key = encrypted
            if selected_model is not None:
                existing.selected_model = selected_model
            if custom_endpoint is not None:
                existing.custom_endpoint = custom_endpoint
            existing.is_active = True
            await session.flush()
            await session.refresh(existing)
            return existing
        else:
            api_key = UserApiKey(
                user_id=user_id,
                provider=normalized_provider,
                encrypted_key=encrypted,
                selected_model=selected_model,
                custom_endpoint=custom_endpoint,
                is_active=True,
            )
            session.add(api_key)
            await session.flush()
            await session.refresh(api_key)
            return api_key

    @staticmethod
    async def get_by_provider(
        session: AsyncSession, user_id: str, provider: str
    ) -> Optional[UserApiKey]:
        """Fetch API key model for a user and provider."""
        result = await session.execute(
            select(UserApiKey).where(
                UserApiKey.user_id == user_id,
                UserApiKey.provider == provider.lower().strip(),
            )
        )
        return result.scalars().first()

    @staticmethod
    async def get_all_for_user(
        session: AsyncSession, user_id: str
    ) -> List[UserApiKey]:
        """Fetch all configured providers for a user."""
        result = await session.execute(
            select(UserApiKey).where(UserApiKey.user_id == user_id)
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_decrypted_key(
        session: AsyncSession, user_id: str, provider: str
    ) -> Optional[str]:
        """
        Retrieve and decrypt the API key for backend AI client execution.
        NEVER expose this in API endpoints or responses.
        """
        record = await ApiKeyCRUD.get_by_provider(session, user_id, provider)
        if not record or not record.is_active:
            return None
        return decrypt_api_key(record.encrypted_key)

    @staticmethod
    async def delete(session: AsyncSession, user_id: str, provider: str) -> bool:
        """Remove a saved API key configuration for a user."""
        record = await ApiKeyCRUD.get_by_provider(session, user_id, provider)
        if not record:
            return False
        await session.delete(record)
        await session.flush()
        return True

    @staticmethod
    def to_response(api_key: UserApiKey) -> ApiKeyResponse:
        """Convert ORM model to safe ApiKeyResponse with masked preview."""
        try:
            plain = decrypt_api_key(api_key.encrypted_key)
            preview = mask_api_key(plain)
        except Exception:
            preview = "••••••••"

        return ApiKeyResponse(
            id=api_key.id,
            provider=api_key.provider,
            selected_model=api_key.selected_model,
            custom_endpoint=api_key.custom_endpoint,
            is_active=api_key.is_active,
            key_preview=preview,
            created_at=api_key.created_at,
            updated_at=api_key.updated_at,
        )


# ============================================================================
# Conversation CRUD
# ============================================================================

class ConversationCRUD:
    @staticmethod
    async def create(
        session: AsyncSession,
        user_id: str,
        title: str = "New Conversation",
        language: str = "en",
    ) -> Conversation:
        """Create a new conversation session."""
        conv = Conversation(
            user_id=user_id,
            title=title.strip() if title else "New Conversation",
            language=language.strip().lower() if language else "en",
        )
        session.add(conv)
        await session.flush()
        await session.refresh(conv)
        return conv

    @staticmethod
    async def get_by_id(
        session: AsyncSession, conversation_id: str, user_id: str
    ) -> Optional[Conversation]:
        """Get conversation by ID, strictly verifying user ownership."""
        result = await session.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(
                Conversation.id == conversation_id,
                Conversation.user_id == user_id,
            )
        )
        return result.scalars().first()

    @staticmethod
    async def list_by_user(
        session: AsyncSession,
        user_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Conversation]:
        """List user conversations ordered by updated_at descending."""
        result = await session.execute(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.user_id == user_id)
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    @staticmethod
    async def update(
        session: AsyncSession,
        conversation: Conversation,
        title: Optional[str] = None,
        language: Optional[str] = None,
    ) -> Conversation:
        """Update conversation title or language."""
        if title is not None:
            conversation.title = title.strip()
        if language is not None:
            conversation.language = language.strip().lower()
        await session.flush()
        await session.refresh(conversation)
        return conversation

    @staticmethod
    async def delete(session: AsyncSession, conversation: Conversation) -> bool:
        """Delete conversation and all its messages."""
        await session.delete(conversation)
        await session.flush()
        return True


# ============================================================================
# Message CRUD
# ============================================================================

class MessageCRUD:
    @staticmethod
    async def create(
        session: AsyncSession,
        conversation_id: str,
        sender: str,
        text: str,
        language: Optional[str] = None,
        audio_path: Optional[str] = None,
        duration_ms: Optional[int] = None,
    ) -> Message:
        """Append a message to a conversation."""
        msg = Message(
            conversation_id=conversation_id,
            sender=sender.strip().lower(),
            text=text.strip(),
            language=language.strip().lower() if language else None,
            audio_path=audio_path,
            duration_ms=duration_ms,
        )
        session.add(msg)
        await session.flush()
        await session.refresh(msg)
        return msg

    @staticmethod
    async def list_for_conversation(
        session: AsyncSession, conversation_id: str
    ) -> List[Message]:
        """Fetch all messages for a conversation ordered chronologically."""
        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )
        return list(result.scalars().all())
