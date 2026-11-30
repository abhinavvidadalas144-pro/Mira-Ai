"""
Automated unit tests for Authentication, JWT Security, and User Isolation
"""
import pytest
from datetime import timedelta

from app.auth.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    TokenExpired,
    TokenInvalid,
)
from app.database.crud import UserCRUD, ConversationCRUD, ApiKeyCRUD
from app.schemas.user import UserCreate


# ============================================================================
# Security Unit Tests
# ============================================================================

def test_password_hashing():
    """Verify bcrypt hashing and constant-time verification."""
    password = "MySecurePassword123!"
    hashed = hash_password(password)

    assert hashed != password
    assert hashed.startswith("$2b$12$")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword123!", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password(password, "") is False

    with pytest.raises(ValueError):
        hash_password("")


def test_jwt_lifecycle_and_expiration():
    """Verify token generation, claim extraction, and expiration rejection."""
    user_id = "test-user-uuid-12345"
    token = create_access_token(user_id, expires_delta=timedelta(minutes=15))
    assert isinstance(token, str)

    # Valid decode
    payload = decode_access_token(token)
    assert payload["sub"] == user_id
    assert "exp" in payload
    assert "iat" in payload

    # Expired token
    expired_token = create_access_token(user_id, expires_delta=timedelta(seconds=-10))
    with pytest.raises(TokenExpired):
        decode_access_token(expired_token)

    # Invalid token
    with pytest.raises(TokenInvalid):
        decode_access_token("not.a.valid.jwt.token")

    with pytest.raises(TokenInvalid):
        decode_access_token(token + "tampered")


# ============================================================================
# Endpoint Tests: Registration
# ============================================================================

@pytest.mark.asyncio
async def test_register_success(async_client):
    """Test successful user registration endpoint."""
    payload = {
        "email": "sarah@example.com",
        "username": "sarah_connor",
        "password": "Password123!",
    }
    res = await async_client.post("/api/auth/register", json=payload)
    assert res.status_code == 201

    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "user" in data
    assert data["user"]["email"] == "sarah@example.com"
    assert data["user"]["username"] == "sarah_connor"
    assert "password" not in data["user"]
    assert "hashed_password" not in data["user"]


@pytest.mark.asyncio
async def test_register_duplicate_email_rejection(async_client):
    """Registration must reject duplicate email with 409 Conflict."""
    payload1 = {"email": "dup@example.com", "username": "user_one", "password": "Password123!"}
    res1 = await async_client.post("/api/auth/register", json=payload1)
    assert res1.status_code == 201

    payload2 = {"email": "dup@example.com", "username": "user_two", "password": "Password123!"}
    res2 = await async_client.post("/api/auth/register", json=payload2)
    assert res2.status_code == 409
    assert "email address already exists" in res2.json()["detail"]


@pytest.mark.asyncio
async def test_register_duplicate_username_rejection(async_client):
    """Registration must reject duplicate username with 409 Conflict."""
    payload1 = {"email": "alpha@example.com", "username": "same_name", "password": "Password123!"}
    res1 = await async_client.post("/api/auth/register", json=payload1)
    assert res1.status_code == 201

    payload2 = {"email": "beta@example.com", "username": "same_name", "password": "Password123!"}
    res2 = await async_client.post("/api/auth/register", json=payload2)
    assert res2.status_code == 409
    assert "username is already taken" in res2.json()["detail"]


@pytest.mark.asyncio
async def test_register_weak_password_validation(async_client):
    """Password < 8 characters must be rejected with 422."""
    payload = {"email": "weak@example.com", "username": "weak_pw", "password": "123"}
    res = await async_client.post("/api/auth/register", json=payload)
    assert res.status_code == 422


# ============================================================================
# Endpoint Tests: Login
# ============================================================================

@pytest.mark.asyncio
async def test_login_success_with_username_and_email(async_client):
    """Login succeeds with either username or email."""
    # Register user
    reg_payload = {"email": "login_test@example.com", "username": "logintest", "password": "SecurePassword123!"}
    await async_client.post("/api/auth/register", json=reg_payload)

    # 1. Login with username
    res1 = await async_client.post(
        "/api/auth/login",
        json={"username_or_email": "logintest", "password": "SecurePassword123!"},
    )
    assert res1.status_code == 200
    assert "access_token" in res1.json()

    # 2. Login with email
    res2 = await async_client.post(
        "/api/auth/login",
        json={"username_or_email": "login_test@example.com", "password": "SecurePassword123!"},
    )
    assert res2.status_code == 200
    assert "access_token" in res2.json()


@pytest.mark.asyncio
async def test_login_invalid_credentials_rejection(async_client):
    """Invalid password or nonexistent account must return generic 401."""
    # Register user
    reg_payload = {"email": "valid@example.com", "username": "validuser", "password": "CorrectPassword123!"}
    await async_client.post("/api/auth/register", json=reg_payload)

    # Wrong password
    res1 = await async_client.post(
        "/api/auth/login",
        json={"username_or_email": "validuser", "password": "WrongPassword123!"},
    )
    assert res1.status_code == 401
    assert "Invalid username/email or password" in res1.json()["detail"]

    # Nonexistent user
    res2 = await async_client.post(
        "/api/auth/login",
        json={"username_or_email": "does_not_exist@example.com", "password": "AnyPassword123!"},
    )
    assert res2.status_code == 401
    assert "Invalid username/email or password" in res2.json()["detail"]


# ============================================================================
# Endpoint Tests: Current User (/api/auth/me) & Token Rejection
# ============================================================================

@pytest.mark.asyncio
async def test_get_me_authenticated(async_client):
    """Authenticated request returns current user profile."""
    reg = await async_client.post(
        "/api/auth/register",
        json={"email": "me_test@example.com", "username": "metest", "password": "Password123!"},
    )
    token = reg.json()["access_token"]

    res = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert res.json()["email"] == "me_test@example.com"
    assert res.json()["username"] == "metest"


@pytest.mark.asyncio
async def test_get_me_unauthenticated_rejection(async_client):
    """Unauthenticated request must be rejected with 401."""
    res = await async_client.get("/api/auth/me")
    assert res.status_code == 401
    assert "Authentication required" in res.json()["detail"]


@pytest.mark.asyncio
async def test_get_me_invalid_and_expired_token(async_client):
    """Invalid or expired JWT must be rejected with 401."""
    # Invalid token
    res1 = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer bad.token.string"},
    )
    assert res1.status_code == 401

    # Expired token
    expired = create_access_token("some-user", expires_delta=timedelta(seconds=-10))
    res2 = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {expired}"},
    )
    assert res2.status_code == 401
    assert "expired" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_get_me_inactive_user_rejection(async_client, db_session):
    """Deactivated user account must be rejected with 403 Forbidden."""
    user_in = UserCreate(email="inactive@example.com", username="inactive_user", password="Password123!")
    user = await UserCRUD.create(db_session, user_in, hash_password("Password123!"))
    await UserCRUD.update(db_session, user, {"is_active": False})
    await db_session.commit()

    token = create_access_token(user.id)
    res = await async_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403
    assert "deactivated" in res.json()["detail"].lower()


# ============================================================================
# User Isolation Tests
# ============================================================================

@pytest.mark.asyncio
async def test_user_isolation(db_session):
    """
    Verify strict data isolation:
    User A's API configurations and conversations cannot be accessed by User B.
    """
    # Create User A
    user_a = await UserCRUD.create(
        db_session,
        UserCreate(email="user_a@example.com", username="user_a", password="Password123!"),
        hash_password("Password123!"),
    )
    # Create User B
    user_b = await UserCRUD.create(
        db_session,
        UserCreate(email="user_b@example.com", username="user_b", password="Password123!"),
        hash_password("Password123!"),
    )
    await db_session.commit()

    # User A stores an API key and creates a conversation
    await ApiKeyCRUD.create_or_update(db_session, user_a.id, "groq", "gsk_user_a_secret_key")
    conv_a = await ConversationCRUD.create(db_session, user_a.id, "User A Secret Voice Chat")
    await db_session.commit()

    # Verify User B cannot access User A's conversation
    conv_for_b = await ConversationCRUD.get_by_id(db_session, conv_a.id, user_b.id)
    assert conv_for_b is None

    # Verify User B cannot retrieve User A's decrypted API key
    key_for_b = await ApiKeyCRUD.get_decrypted_key(db_session, user_b.id, "groq")
    assert key_for_b is None

    # Verify User A's keys are intact
    key_for_a = await ApiKeyCRUD.get_decrypted_key(db_session, user_a.id, "groq")
    assert key_for_a == "gsk_user_a_secret_key"
