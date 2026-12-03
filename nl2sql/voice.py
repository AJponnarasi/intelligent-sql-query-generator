"""Voice input: turn a recorded question (WAV audio) into text.

- Gemini provider -> Gemini itself listens to the audio (multimodal model)
- Groq provider   -> Whisper large-v3-turbo speech-to-text (supports Tamil)

Both handle English, Tamil and Tamil-English mixed speech.
"""

GEMINI_TRANSCRIBE_PROMPT = (
    "Transcribe this spoken question exactly as it was said. "
    "If it is spoken in Tamil, write it in Tamil script. "
    "If it mixes Tamil and English, keep English words (like CSE, CGPA, students) in English. "
    "Return only the transcript, with no quotes or extra words."
)
WHISPER_MODEL = "whisper-large-v3-turbo"
# Hint for Whisper: vocabulary from the college domain improves recognition of codes and names.
WHISPER_HINT = "College database question. CSE, IT, ECE, EEE, MECH, CIVIL, CGPA, HOD, attendance, marks."


class TranscriptionError(RuntimeError):
    pass


def transcribe(audio: bytes, provider: str, api_key: str, model: str | None = None) -> str:
    if not audio:
        raise TranscriptionError("No audio was recorded.")
    try:
        if provider == "gemini":
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=model,
                contents=[types.Part.from_bytes(data=audio, mime_type="audio/wav"), GEMINI_TRANSCRIBE_PROMPT],
            )
            text = response.text or ""
        elif provider == "groq":
            from groq import Groq

            client = Groq(api_key=api_key, timeout=60)
            result = client.audio.transcriptions.create(
                model=WHISPER_MODEL, file=("question.wav", audio), prompt=WHISPER_HINT, temperature=0,
            )
            text = result.text or ""
        else:
            raise TranscriptionError(f"Voice input is not supported for provider '{provider}'.")
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(f"Could not transcribe the audio: {exc}") from exc

    text = text.strip().strip('"').strip()
    if not text:
        raise TranscriptionError("Couldn't hear a question in the recording. Please try again.")
    return text
