import os
import tempfile
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

MIME_TYPES = {
    ".mp3": "audio/mp3",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".mp4": "video/mp4",
}

# Small files are sent inside the request. Bigger files are uploaded
# through the Gemini Files API, which allows much longer recordings.
INLINE_LIMIT_BYTES = 10 * 1024 * 1024   # 10 MB
MAX_BYTES = 100 * 1024 * 1024           # 100 MB

TRANSCRIBE_PROMPT = (
    "Transcribe this meeting recording word for word. "
    "Write in the same language that is spoken. "
    "If you can tell speakers apart, label them as Speaker 1, Speaker 2, etc. "
    "Return only the transcript text, nothing else."
)


def _generate(contents) -> str:
    last_error = None
    for attempt in range(5):  # up to 5 attempts
        try:
            response = client.models.generate_content(model=MODEL, contents=contents)
            text = (response.text or "").strip()
            if not text:
                raise ValueError("No speech could be transcribed from this audio.")
            return text

        except Exception as e:
            last_error = e
            msg = str(e)
            # Retry only when the service is busy or the rate limit is hit
            if "503" in msg or "429" in msg or "UNAVAILABLE" in msg:
                wait = 5 * (attempt + 1)
                print(f"Service busy, retrying in {wait} seconds ({attempt + 1}/5)...")
                time.sleep(wait)
            else:
                raise

    raise last_error


def _transcribe_large(audio_bytes: bytes, ext: str) -> str:
    """Upload a big file through the Files API, transcribe it, then delete it."""
    tmp_path = None
    uploaded = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        uploaded = client.files.upload(
            file=tmp_path,
            config=types.UploadFileConfig(mime_type=MIME_TYPES[ext]),
        )

        # Wait until Google has finished processing the file
        waited = 0
        while uploaded.state is not None and uploaded.state.name == "PROCESSING" and waited < 180:
            time.sleep(3)
            waited += 3
            uploaded = client.files.get(name=uploaded.name)

        if uploaded.state is not None and uploaded.state.name == "FAILED":
            raise ValueError("The AI service could not process this audio file.")

        return _generate([TRANSCRIBE_PROMPT, uploaded])

    finally:
        if uploaded is not None:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


def transcribe_audio(audio_bytes: bytes, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext not in MIME_TYPES:
        raise ValueError(f"Unsupported audio type '{ext}'. Use: {', '.join(MIME_TYPES)}")
    if len(audio_bytes) > MAX_BYTES:
        raise ValueError("Audio file is too large. Please use a recording under 100 MB.")

    if len(audio_bytes) <= INLINE_LIMIT_BYTES:
        audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=MIME_TYPES[ext])
        return _generate([TRANSCRIBE_PROMPT, audio_part])

    return _transcribe_large(audio_bytes, ext)
