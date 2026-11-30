"""
MIRA Backend - Authentication Router
"""
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.database.crud import UserCRUD
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse
from app.schemas.auth import LoginRequest, TokenResponse
from app.auth.security import hash_password, verify_password, create_access_token
from app.auth.dependencies import get_current_user
from app.config.settings import get_settings

logger = logging.getLogger("mira.api.auth")

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def register(
    user_in: UserCreate,
    session: AsyncSession = Depends(get_db),
):
    """
    Create a new user account.
    Validates uniqueness of email and username.
    Returns access token and user profile on success.
    """
    settings = get_settings()

    # Check email uniqueness
    existing_email = await UserCRUD.get_by_email(session, user_in.email)
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # Check username uniqueness
    existing_username = await UserCRUD.get_by_username(session, user_in.username)
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This username is already taken. Please choose another.",
        )

    # Hash password and create user
    hashed_pw = hash_password(user_in.password)
    user = await UserCRUD.create(session, user_in, hashed_pw)

    # Create access token
    token = create_access_token(user.id)
    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    logger.info(f"New user registered: {user.username} ({user.id})")

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in with credentials",
)
async def login(
    credentials: LoginRequest,
    session: AsyncSession = Depends(get_db),
):
    """
    Authenticate user with username or email and password.
    Returns access token and user profile on success.
    Does not disclose whether username/email exists on failure.
    """
    settings = get_settings()
    identifier = credentials.username_or_email.strip()

    # Find user by email if it contains '@', otherwise check username first
    user = None
    if "@" in identifier:
        user = await UserCRUD.get_by_email(session, identifier)
    else:
        user = await UserCRUD.get_by_username(session, identifier)
        if not user:
            user = await UserCRUD.get_by_email(session, identifier)

    # Secure generic failure response
    invalid_creds_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid username/email or password.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not user or not verify_password(credentials.password, user.hashed_password):
        raise invalid_creds_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated. Please contact support.",
        )

    token = create_access_token(user.id)
    expires_in = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    logger.info(f"User logged in: {user.username} ({user.id})")

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current authenticated user profile",
)
async def get_me(
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve profile details for the authenticated user session.
    """
    return UserResponse.model_validate(current_user)
