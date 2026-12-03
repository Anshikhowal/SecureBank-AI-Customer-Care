
import base64

from app.voice import get_sarvam_client
from app.config import settings

client = get_sarvam_client()

print("Sending greeting to Sarvam AI...")

response = client.text_to_speech.convert(
    text="Welcome to SecureBank. How may I help you today?",
    model=settings.sarvam_tts_model,
    speaker=settings.sarvam_tts_speaker,
    language_code="en-IN",
    speech_sample_rate=8000,
    output_audio_codec="wav"
)

audio_data = base64.b64decode(response.audios[0])

with open("securebank_greeting.wav", "wb") as audio_file:
    audio_file.write(audio_data)

print("TTS successful!")
print("Audio saved as securebank_greeting.wav")
print("Audio size:", len(audio_data), "bytes")
