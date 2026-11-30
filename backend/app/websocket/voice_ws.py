"""
MIRA Backend - Real-Time Voice WebSocket Handler
Provides bidirectional low-latency audio streaming, live transcriptions, AI responses,
Piper TTS speech audio playback, and barge-in (interruption) handling.
"""
import io
import json
import base64
import logging
import asyncio
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db, get_session_factory
from app.database.crud import UserCRUD
from app.auth.security import decode_access_token, TokenExpired, TokenInvalid
from app.websocket.connection_manager import get_connection_manager
from app.services.conversation.conversation_service import (
    ConversationService,
    VoiceTurnResult,
    TextTurnResult,
)
from app.services.ai.base_provider import AIProviderError
from app.services.tts.piper_service import PiperTTSError

logger = logging.getLogger("mira.websocket.voice")

router = APIRouter(tags=["WebSocket Voice"])


@router.websocket("/ws/voice")
async def voice_websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = None,
    session: AsyncSession = Depends(get_db),
):
    """
    Real-time voice interaction WebSocket endpoint.
    Query param `token` must contain a valid JWT access token.
    """
    # Step 1: Authenticate WebSocket connection
    if not token:
        logger.warning("WebSocket rejected: Missing authentication token")
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Missing authentication token",
        )
        return

    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
    except (TokenExpired, TokenInvalid) as e:
        logger.warning(f"WebSocket rejected: Invalid/expired token ({e})")
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid or expired token",
        )
        return

    # Verify user existence and active status in DB
    user = await UserCRUD.get_by_id(session, user_id)
    if not user or not user.is_active:
        logger.warning(f"WebSocket rejected: User {user_id} inactive or not found")
        await websocket.close(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="User account inactive or not found",
        )
        return
    username = user.username

    # Step 2: Register connection
    manager = get_connection_manager()
    conn_id = await manager.connect(websocket, user_id)

    # Audio stream buffer and configuration state
    audio_buffer = bytearray()
    turn_config = {
        "conversation_id": None,
        "language": "en",
        "provider": None,
        "voice": None,
        "speed": 1.0,
    }

    try:
        # Initial greeting / handshake confirmation
        await manager.send_json(
            conn_id,
            {
                "type": "session_ready",
                "user_id": user_id,
                "username": username,
                "message": "Connected to MIRA Voice WebSocket",
            },
        )

        # Step 3: Message handling loop
        while True:
            # Receive either text (JSON) or binary (raw audio chunk)
            message = await websocket.receive()

            if "bytes" in message and message["bytes"]:
                # Binary audio chunk from microphone
                audio_buffer.extend(message["bytes"])
                continue

            if "text" in message and message["text"]:
                try:
                    payload = json.loads(message["text"])
                except json.JSONDecodeError:
                    await manager.send_json(conn_id, {"type": "error", "message": "Invalid JSON format."})
                    continue

                msg_type = payload.get("type", "")

                # Heartbeat keepalive
                if msg_type == "ping":
                    await manager.send_json(conn_id, {"type": "pong"})
                    continue

                # Barge-in / Interruption
                if msg_type == "interrupt":
                    logger.info(f"User interrupted turn on connection {conn_id}")
                    manager.cancel_task(conn_id)
                    audio_buffer.clear()
                    await manager.send_json(conn_id, {"type": "interrupted"})
                    await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                    continue

                # Start voice turn
                if msg_type == "start_turn":
                    # If previously speaking/processing, interrupt
                    manager.cancel_task(conn_id)
                    audio_buffer.clear()

                    turn_config["conversation_id"] = payload.get("conversation_id")
                    turn_config["language"] = payload.get("language") or "en"
                    turn_config["provider"] = payload.get("provider")
                    turn_config["voice"] = payload.get("voice")
                    turn_config["speed"] = float(payload.get("speed", 1.0))

                    await manager.send_json(conn_id, {"type": "status", "state": "listening"})
                    continue

                # Audio chunk sent as base64 in JSON
                if msg_type == "audio_chunk":
                    raw_b64 = payload.get("data", "")
                    if raw_b64:
                        try:
                            audio_buffer.extend(base64.b64decode(raw_b64))
                        except Exception as e:
                            logger.warning(f"Corrupt base64 audio chunk: {e}")
                    continue

                # Stop voice turn -> Trigger processing pipeline
                if msg_type == "stop_turn":
                    await manager.send_json(conn_id, {"type": "status", "state": "processing"})
                    audio_payload = bytes(audio_buffer)
                    audio_buffer.clear()

                    # Define asynchronous pipeline worker
                    async def run_voice_pipeline():
                        try:
                            turn_result: VoiceTurnResult = await ConversationService.process_voice_turn(
                                session=session,
                                user_id=user_id,
                                audio_data=audio_payload,
                                conversation_id=turn_config.get("conversation_id"),
                                language=turn_config.get("language"),
                                provider=turn_config.get("provider"),
                                voice=turn_config.get("voice"),
                                speed=turn_config.get("speed", 1.0),
                            )

                            if turn_result.is_empty:
                                await manager.send_json(
                                    conn_id,
                                    {
                                        "type": "turn_empty",
                                        "message": "No speech detected.",
                                    },
                                )
                                await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                                return

                            # 1. Send user transcript
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "transcript",
                                    "text": turn_result.user_transcript,
                                    "language": turn_result.user_language,
                                    "message_id": turn_result.user_message_id,
                                },
                            )

                            # 2. Send AI response text
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "ai_response",
                                    "text": turn_result.mira_response_text,
                                    "provider": turn_result.ai_provider,
                                    "model": turn_result.ai_model,
                                    "message_id": turn_result.mira_message_id,
                                },
                            )

                            # 3. Send synthesized audio payload
                            await manager.send_json(conn_id, {"type": "status", "state": "speaking"})
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "audio",
                                    "data": turn_result.mira_audio_base64,
                                    "format": "wav",
                                    "duration_ms": turn_result.mira_audio_duration_ms,
                                    "voice": turn_result.mira_voice,
                                },
                            )

                            # 4. Turn complete
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "turn_complete",
                                    "conversation_id": turn_result.conversation_id,
                                    "conversation_title": turn_result.conversation_title,
                                    "user_transcript": turn_result.user_transcript,
                                    "mira_response": turn_result.mira_response_text,
                                },
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})

                        except asyncio.CancelledError:
                            logger.info(f"Voice turn cancelled due to barge-in on {conn_id}")
                            await manager.send_json(conn_id, {"type": "interrupted"})
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                        except AIProviderError as e:
                            logger.error(f"AI Provider error in WebSocket turn: {e}")
                            await manager.send_json(
                                conn_id,
                                {"type": "error", "message": f"AI Provider error: {str(e)}"},
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                        except PiperTTSError as e:
                            logger.error(f"TTS error in WebSocket turn: {e}")
                            await manager.send_json(
                                conn_id,
                                {"type": "error", "message": f"Speech synthesis error: {str(e)}"},
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                        except Exception as e:
                            logger.exception("Unexpected error during WebSocket voice turn")
                            await manager.send_json(
                                conn_id,
                                {"type": "error", "message": f"Pipeline error: {str(e)}"},
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})

                    # Run background task and register with manager for cancellation support
                    task = asyncio.create_task(run_voice_pipeline())
                    manager.set_task(conn_id, task)
                    continue

                # Text Message turn over WebSocket
                if msg_type == "text_message":
                    user_msg = payload.get("text", "").strip()
                    if not user_msg:
                        continue

                    manager.cancel_task(conn_id)
                    await manager.send_json(conn_id, {"type": "status", "state": "processing"})

                    async def run_text_pipeline():
                        try:
                            text_result: TextTurnResult = await ConversationService.process_text_turn(
                                session=session,
                                user_id=user_id,
                                text=user_msg,
                                conversation_id=payload.get("conversation_id"),
                                language=payload.get("language") or "en",
                                provider=payload.get("provider"),
                                voice=payload.get("voice"),
                                speed=float(payload.get("speed", 1.0)),
                            )

                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "ai_response",
                                    "text": text_result.mira_response_text,
                                    "provider": text_result.ai_provider,
                                    "model": text_result.ai_model,
                                    "message_id": text_result.mira_message_id,
                                },
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "speaking"})
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "audio",
                                    "data": text_result.mira_audio_base64,
                                    "format": "wav",
                                    "duration_ms": text_result.mira_audio_duration_ms,
                                    "voice": text_result.mira_voice,
                                },
                            )
                            await manager.send_json(
                                conn_id,
                                {
                                    "type": "turn_complete",
                                    "conversation_id": text_result.conversation_id,
                                    "conversation_title": text_result.conversation_title,
                                    "user_transcript": text_result.user_text,
                                    "mira_response": text_result.mira_response_text,
                                },
                            )
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})

                        except asyncio.CancelledError:
                            logger.info(f"Text turn cancelled due to barge-in on {conn_id}")
                            await manager.send_json(conn_id, {"type": "interrupted"})
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})
                        except Exception as e:
                            logger.exception("Error in WebSocket text turn")
                            await manager.send_json(conn_id, {"type": "error", "message": str(e)})
                            await manager.send_json(conn_id, {"type": "status", "state": "idle"})

                    task = asyncio.create_task(run_text_pipeline())
                    manager.set_task(conn_id, task)
                    continue

    except WebSocketDisconnect:
        logger.info(f"WebSocket client disconnected cleanly: conn={conn_id}")
    except Exception as e:
        logger.warning(f"WebSocket connection exception: {e}")
    finally:
        await manager.disconnect(conn_id)
