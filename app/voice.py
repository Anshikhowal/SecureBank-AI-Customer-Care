
import asyncio
import base64

from sarvamai import SarvamAI

from app.config import settings
from app.ai import get_reply


def get_sarvam_client():
    """Create Sarvam client using the API key from .env."""
    if not settings.sarvam_api_key:
        raise RuntimeError(
            "SARVAM_API_KEY is missing. Add it to your .env file."
        )

    return SarvamAI(
        api_subscription_key=settings.sarvam_api_key
    )


def transcribe_audio(audio_path: str):
    """
    Convert an audio file into text using Sarvam Saaras.
    Supports Hindi and English detection.
    """

    client = get_sarvam_client()

    with open(audio_path, "rb") as audio_file:
        response = client.speech_to_text.transcribe(
            file=audio_file,
            model=settings.sarvam_stt_model,
            mode="transcribe"
        )

    return {
        "text": response.transcript,
        "language": getattr(response, "language_code", None)
    }


def generate_speech(text: str, language: str = "en-IN"):
    """
    Convert AI response into 8 kHz Linear16 audio.
    Suitable as the PCM output for our telephony adapter.
    """

    client = get_sarvam_client()

    if language not in ("en-IN", "hi-IN"):
        language = "en-IN"

    response = client.text_to_speech.convert(
        text=text[:2500],
        model=settings.sarvam_tts_model,
        speaker=settings.sarvam_tts_speaker,
        language_code=language,
        speech_sample_rate=8000,
        output_audio_codec="linear16"
    )

    return base64.b64decode(response.audios[0])


async def process_voice_turn(audio_path: str, history=None):
    """
    Process one customer speech turn:

    Audio -> Speech to text -> Gemini/FAQ -> Text to speech
    """

    # Step 1: Recognize caller's speech
    stt_result = await asyncio.to_thread(
        transcribe_audio,
        audio_path
    )

    customer_text = stt_result["text"]

    if not customer_text or not customer_text.strip():
        return {
            "transcript": "",
            "response": "Sorry, I could not hear you. Please repeat.",
            "audio": None,
            "language": "en-IN"
        }

    # Step 2: Identify the caller's language
    language = stt_result["language"] or "en-IN"

    if language not in ("en-IN", "hi-IN"):
        language = "en-IN"

    # Step 3: Generate the banking response
    answer = await asyncio.to_thread(
        get_reply,
        customer_text,
        language,
        history
    )

    # Step 4: Convert the answer into voice
    audio_output = await asyncio.to_thread(
        generate_speech,
        answer,
        language
    )

    return {
        "transcript": customer_text,
        "response": answer,
        "audio": audio_output,
        "language": language
    }
