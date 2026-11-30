"""
MIRA Backend - Complete AI Conversation Pipeline Service
Orchestrates: USER AUDIO → WHISPER STT → ONLINE AI → PIPER TTS → AUDIO PLAYBACK & DB STORAGE
"""
import io
import base64
import logging
from typing import Optional, List, Dict, Any, Union
from dataclasses import dataclass, field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.crud import ConversationCRUD, MessageCRUD
from app.models.conversation import Conversation
from app.models.message import Message
from app.services.speech.whisper_service import get_whisper_service, TranscriptionResult
from app.services.ai.ai_service import AIService
from app.services.ai.base_provider import AIResponse, AIProviderError
from app.services.tts.piper_service import get_piper_service, SynthesisResult, PiperTTSError

logger = logging.getLogger("mira.conversation.service")


@dataclass
class VoiceTurnResult:
    """Unified result of an end-to-end voice interaction turn."""
    conversation_id: str
    conversation_title: str
    user_transcript: str
    user_language: str
    mira_response_text: str
    mira_audio_base64: str
    mira_audio_duration_ms: int
    mira_voice: str
    user_message_id: str
    mira_message_id: str
    ai_provider: str
    ai_model: str
    is_empty: bool = False


@dataclass
class TextTurnResult:
    """Result of a text message turn with synthesized voice output."""
    conversation_id: str
    conversation_title: str
    user_text: str
    mira_response_text: str
    mira_audio_base64: str
    mira_audio_duration_ms: int
    mira_voice: str
    user_message_id: str
    mira_message_id: str
    ai_provider: str
    ai_model: str


class ConversationService:
    """
    Core orchestrator coordinating the voice conversation lifecycle:
    Speech Recognition, AI Generation, Speech Synthesis, and Database Persistence.
    """

    @staticmethod
    async def process_voice_turn(
        session: AsyncSession,
        user_id: str,
        audio_data: Union[bytes, io.BytesIO],
        conversation_id: Optional[str] = None,
        language: Optional[str] = None,
        provider: Optional[str] = None,
        voice: Optional[str] = None,
        speed: float = 1.0,
    ) -> VoiceTurnResult:
        """
        Execute full voice interaction pipeline:
        1. Transcribe audio using Faster-Whisper.
        2. Detect language and filter silence.
        3. Retrieve or create conversation session.
        4. Save user transcript message in DB.
        5. Build conversation context and generate AI response.
        6. Save MIRA response message in DB.
        7. Synthesize MIRA response to natural speech via Piper TTS.
        8. Return consolidated turn result with audio and transcript.
        """
        whisper = get_whisper_service()
        piper = get_piper_service()

        # Step 1: Transcribe user audio
        stt_result: TranscriptionResult = await whisper.transcribe(
            audio_data=audio_data,
            language=language,
        )

        detected_lang = stt_result.language or language or "en"

        # Handle empty/silence
        if stt_result.is_empty or not stt_result.text:
            logger.info("Voice turn received silence or empty audio payload.")
            return VoiceTurnResult(
                conversation_id=conversation_id or "",
                conversation_title="",
                user_transcript="",
                user_language=detected_lang,
                mira_response_text="",
                mira_audio_base64="",
                mira_audio_duration_ms=0,
                mira_voice="",
                user_message_id="",
                mira_message_id="",
                ai_provider="",
                ai_model="",
                is_empty=True,
            )

        user_text = stt_result.text.strip()
        logger.info(f"User speech transcribed [{detected_lang}]: '{user_text}'")

        # Step 2: Resolve Conversation
        conv = None
        if conversation_id:
            conv = await ConversationCRUD.get_by_id(session, conversation_id, user_id)

        if not conv:
            # Generate a clean initial title from the first query
            title = user_text[:40].strip() + ("..." if len(user_text) > 40 else "")
            conv = await ConversationCRUD.create(
                session=session,
                user_id=user_id,
                title=title,
                language=detected_lang,
            )
            await session.commit()
            logger.info(f"Created new conversation '{conv.title}' ({conv.id})")

        # Step 3: Save User Message
        user_msg = await MessageCRUD.create(
            session=session,
            conversation_id=conv.id,
            sender="user",
            text=user_text,
            language=detected_lang,
        )
        await session.commit()

        # Step 4: Build History Context (up to last 10 messages)
        all_messages = await MessageCRUD.list_for_conversation(session, conv.id)
        recent_messages = all_messages[-10:] if len(all_messages) > 10 else all_messages
        formatted_history = []
        for msg in recent_messages:
            role = "user" if msg.sender == "user" else "assistant"
            formatted_history.append({"role": role, "content": msg.text})

        # Step 5: Generate Online AI Response
        ai_resp: AIResponse = await AIService.generate_response_for_user(
            session=session,
            user_id=user_id,
            messages=formatted_history,
            provider=provider,
            language=detected_lang,
        )
        mira_text = ai_resp.text.strip()
        logger.info(f"MIRA response generated [{ai_resp.provider}/{ai_resp.model}]: '{mira_text}'")

        # Step 6: Synthesize Voice Response via Piper TTS
        tts_result: SynthesisResult = await piper.synthesize(
            text=mira_text,
            voice_name=voice,
            language=detected_lang,
            speed=speed,
        )

        # Step 7: Save MIRA Message in DB
        mira_msg = await MessageCRUD.create(
            session=session,
            conversation_id=conv.id,
            sender="mira",
            text=mira_text,
            language=detected_lang,
            duration_ms=tts_result.duration_ms,
        )
        await session.commit()

        # Step 8: Encode audio to base64 for real-time frontend delivery
        audio_b64 = base64.b64encode(tts_result.audio_bytes).decode("utf-8")

        return VoiceTurnResult(
            conversation_id=conv.id,
            conversation_title=conv.title,
            user_transcript=user_text,
            user_language=detected_lang,
            mira_response_text=mira_text,
            mira_audio_base64=audio_b64,
            mira_audio_duration_ms=tts_result.duration_ms,
            mira_voice=tts_result.voice,
            user_message_id=user_msg.id,
            mira_message_id=mira_msg.id,
            ai_provider=ai_resp.provider,
            ai_model=ai_resp.model,
            is_empty=False,
        )

    @staticmethod
    async def process_text_turn(
        session: AsyncSession,
        user_id: str,
        text: str,
        conversation_id: Optional[str] = None,
        language: Optional[str] = None,
        provider: Optional[str] = None,
        voice: Optional[str] = None,
        speed: float = 1.0,
    ) -> TextTurnResult:
        """
        Process a text message turn:
        Generates AI response and synthesizes speech audio.
        """
        piper = get_piper_service()
        clean_user_text = text.strip()
        if not clean_user_text:
            raise ValueError("Message text cannot be empty.")

        target_lang = language or "en"

        # Resolve Conversation
        conv = None
        if conversation_id:
            conv = await ConversationCRUD.get_by_id(session, conversation_id, user_id)

        if not conv:
            title = clean_user_text[:40].strip() + ("..." if len(clean_user_text) > 40 else "")
            conv = await ConversationCRUD.create(
                session=session,
                user_id=user_id,
                title=title,
                language=target_lang,
            )
            await session.commit()

        # Save User Message
        user_msg = await MessageCRUD.create(
            session=session,
            conversation_id=conv.id,
            sender="user",
            text=clean_user_text,
            language=target_lang,
        )
        await session.commit()

        # Build Context
        all_messages = await MessageCRUD.list_for_conversation(session, conv.id)
        recent_messages = all_messages[-10:] if len(all_messages) > 10 else all_messages
        formatted_history = []
        for msg in recent_messages:
            role = "user" if msg.sender == "user" else "assistant"
            formatted_history.append({"role": role, "content": msg.text})

        # Generate AI Response
        ai_resp: AIResponse = await AIService.generate_response_for_user(
            session=session,
            user_id=user_id,
            messages=formatted_history,
            provider=provider,
            language=target_lang,
        )
        mira_text = ai_resp.text.strip()

        # Synthesize Voice Response
        tts_result: SynthesisResult = await piper.synthesize(
            text=mira_text,
            voice_name=voice,
            language=target_lang,
            speed=speed,
        )

        # Save MIRA Message
        mira_msg = await MessageCRUD.create(
            session=session,
            conversation_id=conv.id,
            sender="mira",
            text=mira_text,
            language=target_lang,
            duration_ms=tts_result.duration_ms,
        )
        await session.commit()

        audio_b64 = base64.b64encode(tts_result.audio_bytes).decode("utf-8")

        return TextTurnResult(
            conversation_id=conv.id,
            conversation_title=conv.title,
            user_text=clean_user_text,
            mira_response_text=mira_text,
            mira_audio_base64=audio_b64,
            mira_audio_duration_ms=tts_result.duration_ms,
            mira_voice=tts_result.voice,
            user_message_id=user_msg.id,
            mira_message_id=mira_msg.id,
            ai_provider=ai_resp.provider,
            ai_model=ai_resp.model,
        )
