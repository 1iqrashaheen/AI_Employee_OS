from datetime import date, datetime
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from backend_client import BackendConfigError, BackendError, save_meeting_to_backend
from storage import list_meetings, save_meeting
from summarize import MeetingResult, summarize_transcript
from transcribe import transcribe_audio

app = FastAPI(title="Meeting Assistant API")


class SummarizeRequest(BaseModel):
    transcript: str
    meeting_date: Optional[str] = None  # YYYY-MM-DD, defaults to today
    participants: Optional[str] = None  # e.g. "Ali, Sara, Usman"


class SaveToBackendRequest(BaseModel):
    meeting_date: str
    result: MeetingResult
    create_tasks: bool = True


class AudioMeetingResult(BaseModel):
    transcript: str
    result: MeetingResult


def parse_date(meeting_date: Optional[str]) -> date:
    if not meeting_date:
        return date.today()
    try:
        return datetime.strptime(meeting_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="meeting_date must be in YYYY-MM-DD format.")


def try_save(meeting_date: str, source: str, result: MeetingResult, transcript: str):
    """Saving history must never break the main response."""
    try:
        save_meeting(meeting_date, source, result.model_dump(), transcript)
    except Exception as e:
        print(f"Could not save meeting history: {e}")


@app.get("/")
def health():
    return {"status": "ok", "module": "meeting-assistant"}


@app.post("/meetings/summarize", response_model=MeetingResult)
def summarize(req: SummarizeRequest):
    if not req.transcript.strip():
        raise HTTPException(status_code=400, detail="Transcript is empty.")

    d = parse_date(req.meeting_date)
    try:
        result = summarize_transcript(
            req.transcript,
            meeting_date=d.isoformat(),
            weekday=d.strftime("%A"),
            participants=req.participants,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI service error: {e}")

    try_save(d.isoformat(), "text", result, req.transcript)
    return result


@app.post("/meetings/summarize-audio", response_model=AudioMeetingResult)
async def summarize_audio(
    file: UploadFile = File(...),
    meeting_date: Optional[str] = Form(None),
    participants: Optional[str] = Form(None),
):
    d = parse_date(meeting_date)
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")

    try:
        transcript = transcribe_audio(audio_bytes, file.filename or "audio.mp3")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Transcription error: {e}")

    try:
        result = summarize_transcript(
            transcript,
            meeting_date=d.isoformat(),
            weekday=d.strftime("%A"),
            participants=participants,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI service error: {e}")

    try_save(d.isoformat(), "audio", result, transcript)
    return AudioMeetingResult(transcript=transcript, result=result)


@app.get("/meetings")
def get_meetings():
    """List meetings summarized so far (newest first), saved locally in data/meetings.json."""
    return list_meetings()


@app.post("/meetings/save-to-backend")
def save_to_backend(req: SaveToBackendRequest):
    """Save a summarized meeting (and its action items as tasks) to the shared team backend."""
    try:
        return save_meeting_to_backend(req.result.model_dump(), req.meeting_date, req.create_tasks)
    except BackendConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BackendError as e:
        raise HTTPException(status_code=502, detail=str(e))
