"""
MIRA Backend - Conversation & Interaction API Endpoints
"""
import logging
from typing import List, Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
    Form,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.database.crud import ConversationCRUD, MessageCRUD
from app.auth.dependencies import get_current_user
from app.models.user import User
from app.schemas.conversation import (
    ConversationCreate,
    ConversationResponse,
    ConversationDetailResponse,
    VoiceTurnResponse,
    TextTurnRequest,
    TextTurnResponse,
)
from app.schemas.message import MessageResponse
from app.services.conversation.conversation_service import (
    ConversationService,
    VoiceTurnResult,
    TextTurnResult,
)
from app.services.ai.base_provider import AIProviderError
from app.services.tts.piper_service import PiperTTSError

logger = logging.getLogger("mira.api.conversations")

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.get("", response_model=List[ConversationResponse])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    limit: int = 50,
    offset: int = 0,
):
    """List all conversations for the authenticated user, ordered by most recently updated."""
    conversations = await ConversationCRUD.list_by_user(
        session=session,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
    result = []
    for conv in conversations:
        result.append(
            ConversationResponse(
                id=conv.id,
                user_id=conv.user_id,
                title=conv.title,
                language=conv.language,
                created_at=conv.created_at,
                updated_at=conv.updated_at,
                message_count=len(conv.messages) if conv.messages else 0,
            )
        )
    return result


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Explicitly create a new conversation session."""
    conv = await ConversationCRUD.create(
        session=session,
        user_id=current_user.id,
        title=payload.title or "New Conversation",
        language=payload.language or "en",
    )
    await session.commit()
    return ConversationResponse(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        language=conv.language,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=0,
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Retrieve full conversation details with message history. Strictly isolated per user."""
    conv = await ConversationCRUD.get_by_id(
        session=session,
        conversation_id=conversation_id,
        user_id=current_user.id,
    )
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied",
        )

    messages = [
        MessageResponse.model_validate(msg)
        for msg in (conv.messages or [])
    ]

    return ConversationDetailResponse(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        language=conv.language,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=len(messages),
        messages=messages,
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_200_OK)
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """Delete a conversation and all its messages. Cascades automatically."""
    conv = await ConversationCRUD.get_by_id(
        session=session,
        conversation_id=conversation_id,
        user_id=current_user.id,
    )
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied",
        )

    await ConversationCRUD.delete(session, conv)
    await session.commit()
    return {"message": "Conversation deleted successfully", "id": conversation_id}


@router.post("/voice", response_model=VoiceTurnResponse)
async def process_voice_turn(
    file: UploadFile = File(..., description="Audio file (WAV, WebM, MP3, OGG)"),
    conversation_id: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    provider: Optional[str] = Form(None),
    voice: Optional[str] = Form(None),
    speed: float = Form(1.0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    End-to-end voice interaction turn:
    Receives user audio → Faster-Whisper STT → Online AI intelligence → Piper TTS speech → Response.
    """
    if not file or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Audio file must be provided.",
        )

    audio_bytes = await file.read()
    if len(audio_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provided audio file is empty.",
        )

    try:
        turn_result: VoiceTurnResult = await ConversationService.process_voice_turn(
            session=session,
            user_id=current_user.id,
            audio_data=audio_bytes,
            conversation_id=conversation_id,
            language=language,
            provider=provider,
            voice=voice,
            speed=speed,
        )

        return VoiceTurnResponse(
            conversation_id=turn_result.conversation_id,
            conversation_title=turn_result.conversation_title,
            user_transcript=turn_result.user_transcript,
            user_language=turn_result.user_language,
            mira_response_text=turn_result.mira_response_text,
            mira_audio_base64=turn_result.mira_audio_base64,
            mira_audio_duration_ms=turn_result.mira_audio_duration_ms,
            mira_voice=turn_result.mira_voice,
            user_message_id=turn_result.user_message_id,
            mira_message_id=turn_result.mira_message_id,
            ai_provider=turn_result.ai_provider,
            ai_model=turn_result.ai_model,
            is_empty=turn_result.is_empty,
        )

    except AIProviderError as e:
        logger.error(f"AI Provider error during voice turn: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI Provider Error: {str(e)}",
        )
    except PiperTTSError as e:
        logger.error(f"TTS error during voice turn: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech Synthesis Error: {str(e)}",
        )
    except Exception as e:
        logger.exception("Unexpected error processing voice turn")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal Voice Processing Error: {str(e)}",
        )


@router.post("/{conversation_id}/messages", response_model=TextTurnResponse)
async def process_text_message(
    conversation_id: str,
    payload: TextTurnRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    """
    Send a text message in a conversation and receive an AI response with synthesized speech.
    """
    try:
        turn_result: TextTurnResult = await ConversationService.process_text_turn(
            session=session,
            user_id=current_user.id,
            text=payload.text,
            conversation_id=conversation_id,
            language=payload.language,
            provider=payload.provider,
            voice=payload.voice,
            speed=payload.speed or 1.0,
        )

        return TextTurnResponse(
            conversation_id=turn_result.conversation_id,
            conversation_title=turn_result.conversation_title,
            user_text=turn_result.user_text,
            mira_response_text=turn_result.mira_response_text,
            mira_audio_base64=turn_result.mira_audio_base64,
            mira_audio_duration_ms=turn_result.mira_audio_duration_ms,
            mira_voice=turn_result.mira_voice,
            user_message_id=turn_result.user_message_id,
            mira_message_id=turn_result.mira_message_id,
            ai_provider=turn_result.ai_provider,
            ai_model=turn_result.ai_model,
        )

    except AIProviderError as e:
        logger.error(f"AI Provider error during text turn: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI Provider Error: {str(e)}",
        )
    except PiperTTSError as e:
        logger.error(f"TTS error during text turn: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech Synthesis Error: {str(e)}",
        )
    except Exception as e:
        logger.exception("Unexpected error processing text message")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal Message Processing Error: {str(e)}",
        )
