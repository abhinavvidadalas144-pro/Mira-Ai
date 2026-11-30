"""
MIRA Backend - Standalone Piper TTS Voice Generation Verification Script
Generates sample speech audio for English and Hindi and tests WAV header integrity.
"""
import os
import sys
import wave
import io
import asyncio

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.tts.piper_service import PiperService, clean_text_for_speech


async def main():
    print("=" * 65)
    print("Piper TTS Voice Generation Verification")
    print("=" * 65)

    service = PiperService()
    print(f"Default Voice: {service.default_voice}")

    # 1. Text Sanitization
    raw_markdown = "Hello! **I am MIRA**, your *voice assistant*. Visit https://example.com for more `details`!"
    cleaned = clean_text_for_speech(raw_markdown)
    print(f"\n1. Text sanitization test:")
    print(f"   Raw:     '{raw_markdown}'")
    print(f"   Cleaned: '{cleaned}'")
    assert "**" not in cleaned and "http" not in cleaned

    # 2. English Voice Synthesis
    test_text_en = "Hello! I am MIRA, your personal artificial intelligence voice assistant."
    print(f"\n2. Synthesizing English speech with voice '{service.default_voice}'...")
    res_en = await service.synthesize(test_text_en, language="en")
    print(f"   Generated WAV Bytes: {len(res_en.audio_bytes)} bytes")
    print(f"   Sample Rate:         {res_en.sample_rate} Hz")
    print(f"   Duration:            {res_en.duration_ms} ms")
    print(f"   Voice Used:          {res_en.voice}")
    assert len(res_en.audio_bytes) > 10000
    assert res_en.duration_ms > 1000

    # Verify WAV validity
    with wave.open(io.BytesIO(res_en.audio_bytes), "rb") as wf:
        assert wf.getnchannels() == 1  # Mono
        assert wf.getsampwidth() == 2  # 16-bit
        assert wf.getframerate() == 22050
    print("   [SUCCESS] English speech synthesis and WAV structure verified.")

    # 3. Hindi Voice Synthesis
    test_text_hi = "नमस्ते, मैं मीरा हूँ, आपकी व्यक्तिगत आवाज सहायक।"
    print(f"\n3. Synthesizing Hindi speech with voice 'hi_IN-priyamvada-medium'...")
    res_hi = await service.synthesize(test_text_hi, language="hi")
    print(f"   Generated WAV Bytes: {len(res_hi.audio_bytes)} bytes")
    print(f"   Sample Rate:         {res_hi.sample_rate} Hz")
    print(f"   Duration:            {res_hi.duration_ms} ms")
    print(f"   Voice Used:          {res_hi.voice}")
    assert len(res_hi.audio_bytes) > 5000
    assert res_hi.duration_ms > 500
    print("   [SUCCESS] Hindi speech synthesis verified.")

    # 4. Save sample file for manual listening
    sample_file = "sample_mira_speech.wav"
    with open(sample_file, "wb") as f:
        f.write(res_en.audio_bytes)
    print(f"\n4. Saved sample audio to '{sample_file}' ({os.path.getsize(sample_file)} bytes).")

    print("\n" + "=" * 65)
    print("[PASSED] Piper TTS voice generation verified fully functional!")
    print("=" * 65)


if __name__ == "__main__":
    asyncio.run(main())
