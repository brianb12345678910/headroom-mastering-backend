from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from processing import process_track

app = FastAPI(
    title="Headroom Mastering Backend",
    description="Audio mastering backend API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # change to your frontend domain later
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return the service health status."""
    return {"status": "ok"}


@app.post("/master")
async def master_track(
    file: UploadFile = File(...),
    console: str = Form("none"),
) -> Response:
    """Process an uploaded audio track and return the mastered WAV file."""
    input_bytes = await file.read()
    try:
        processed_bytes = await run_in_threadpool(process_track, input_bytes, console)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return Response(
        content=processed_bytes,
        media_type="audio/wav",
        headers={"Content-Disposition": 'attachment; filename="mastered.wav"'},
    )
