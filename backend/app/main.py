from __future__ import annotations

import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .processor import download_youtube_video, parse_time, probe_duration, process_video

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("AUTOCLIP_DATA_DIR", str(BASE_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("AUTOCLIP_MAX_UPLOAD_MB", "2048"))
MAX_VIDEO_SECONDS = int(os.getenv("AUTOCLIP_MAX_VIDEO_SECONDS", "21600"))

app = FastAPI(title="AutoClip Studio API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://frontend-ob8hgd3fh-ayans-projects-dbd6c12e.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Local single-user starter: jobs live in memory and are cleared on backend restart.
JOBS: dict[str, dict] = {}


class CreateJobResponse(BaseModel):
    job_id: str
    status: str


class JobStatus(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    message: str = ""
    clips: list[str] = []
    error: str | None = None


def job_dir(job_id: str) -> Path:
    return DATA_DIR / job_id


def form_options(
    clip_seconds: int = Form(50, ge=5, le=600),
    position: Literal["top", "center", "bottom"] = Form("top"),
    start_time: str = Form(""),
    end_time: str = Form(""),
    first_part: int = Form(1, ge=1, le=9999),
    size: Literal["original", "short", "long", "square", "custom"] = Form("original"),
    width: int = Form(1080),
    height: int = Form(1920),
    fit: Literal["fill", "blur", "fit"] = Form("blur"),
    subtitles: bool = Form(False),
    sub_style: Literal["pop", "neon", "karaoke", "boxed", "minimal", "mix"] = Form("pop"),
    sub_lang: Literal["auto", "en", "hi"] = Form("auto"),
) -> dict:
    try:
        start = parse_time(start_time, 0.0)
        end = parse_time(end_time, 0.0)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if end and end <= start:
        raise HTTPException(400, "End time must be after start time.")
    if size == "custom" and not (240 <= width <= 4096 and 240 <= height <= 4096):
        raise HTTPException(400, "Custom width and height must be between 240 and 4096 pixels.")
    return dict(clip_seconds=clip_seconds, position=position, start=start, end=end, first_part=first_part,
                size=size, width=width, height=height, fit=fit, subtitles=subtitles,
                sub_style=sub_style, sub_lang=sub_lang)


def _validate_youtube_url(url: str) -> None:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    allowed = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtube-nocookie.com"}
    if parsed.scheme not in {"http", "https"} or host not in allowed:
        raise HTTPException(400, "Enter a valid YouTube or youtu.be URL.")


def _run_job(job_id: str, source_path: Path, opts: dict) -> None:
    folder = job_dir(job_id)
    try:
        JOBS[job_id].update(status="processing", progress=3, message="Checking video...")
        total_duration = probe_duration(source_path)
        if total_duration <= 0:
            raise RuntimeError("Could not read the video's duration.")
        if total_duration > MAX_VIDEO_SECONDS:
            raise RuntimeError(f"Video is longer than the configured limit ({MAX_VIDEO_SECONDS // 3600} hours).")
        if opts["start"] >= total_duration:
            raise RuntimeError("Start time is past the end of the video.")

        def progress(pct: int, msg: str) -> None:
            status = "transcribing" if "ranscrib" in msg or "Listening" in msg else "processing"
            JOBS[job_id].update(status=status, progress=pct, message=msg)

        process_video(
            input_path=source_path,
            output_dir=folder / "clips",
            clip_seconds=opts["clip_seconds"], position=opts["position"],
            start=opts["start"], end=opts["end"], first_part=opts["first_part"],
            size=opts["size"], width=opts["width"], height=opts["height"], fit=opts["fit"],
            subtitles=opts["subtitles"], sub_style=opts["sub_style"], sub_lang=opts["sub_lang"],
            progress_callback=progress,
        )
        clips_dir = folder / "clips"
        clip_names = sorted(p.name for p in clips_dir.glob("part_*.mp4"))
        if not clip_names:
            raise RuntimeError("No clips were generated.")
        zip_path = folder / "autoclip_parts.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
            for name in clip_names:
                zf.write(clips_dir / name, arcname=name)
            readme = (
                "AutoClip Studio export\n"
                f"Clip duration setting: {opts['clip_seconds']} seconds\n"
                f"Range: {opts['start']:.0f}s to {opts['end'] or total_duration:.0f}s\n"
                f"Output size: {opts['size']}\n"
                f"Number of clips: {len(clip_names)} ({clip_names[0]} to {clip_names[-1]})\n\n"
                "Clips are numbered in playback order.\n"
            )
            zf.writestr("README.txt", readme)
        JOBS[job_id].update(
            status="completed", progress=100, message=f"Done — {len(clip_names)} clips created.",
            clips=clip_names, clip_count=len(clip_names)
        )
    except Exception as exc:
        JOBS[job_id].update(status="failed", error=str(exc), message="Processing failed.")
    finally:
        # Keep the generated clips and ZIP; remove only the source video to save space.
        try:
            if source_path.exists():
                source_path.unlink()
        except OSError:
            pass


@app.get("/api/health")
def health():
    return {"ok": True, "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "ffprobe_available": shutil.which("ffprobe") is not None}


@app.post("/api/jobs/youtube", response_model=CreateJobResponse)
def create_youtube_job(
    background_tasks: BackgroundTasks,
    url: str = Form(...),
    opts: dict = Depends(form_options),
):
    _validate_youtube_url(url)
    job_id = uuid.uuid4().hex
    folder = job_dir(job_id)
    folder.mkdir(parents=True, exist_ok=True)
    JOBS[job_id] = {"job_id": job_id, "status": "queued", "progress": 0,
                    "message": "Preparing authorized YouTube download...", "clips": [], "error": None}
    source_path = folder / "source.mp4"

    def download_then_process():
        try:
            JOBS[job_id].update(status="downloading", progress=1, message="Downloading source video...")
            downloaded = download_youtube_video(url, folder)
            if downloaded != source_path:
                shutil.move(str(downloaded), str(source_path))
            _run_job(job_id, source_path, opts)
        except Exception as exc:
            JOBS[job_id].update(status="failed", error=str(exc), message="Download failed.")

    background_tasks.add_task(download_then_process)
    return {"job_id": job_id, "status": "queued"}


@app.post("/api/jobs/upload", response_model=CreateJobResponse)
async def create_upload_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    opts: dict = Depends(form_options),
):
    suffix = Path(file.filename or "video.mp4").suffix.lower()
    allowed = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
    if suffix not in allowed:
        raise HTTPException(400, "Supported file types: MP4, MOV, MKV, WEBM, AVI, M4V.")
    job_id = uuid.uuid4().hex
    folder = job_dir(job_id)
    folder.mkdir(parents=True, exist_ok=True)
    source_path = folder / f"source{suffix}"
    max_bytes = MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    try:
        with source_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(413, f"Upload exceeds the {MAX_UPLOAD_MB} MB limit.")
                out.write(chunk)
    except Exception:
        source_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    JOBS[job_id] = {"job_id": job_id, "status": "queued", "progress": 0,
                    "message": "Upload received. Starting processing...", "clips": [], "error": None}
    background_tasks.add_task(_run_job, job_id, source_path, opts)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}", response_model=JobStatus)
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found. The server may have restarted.")
    return job


@app.get("/api/jobs/{job_id}/download")
def download_zip(job_id: str):
    if job_id not in JOBS:
        raise HTTPException(404, "Job not found.")
    if JOBS[job_id].get("status") != "completed":
        raise HTTPException(409, "Your clips are not ready yet.")
    path = job_dir(job_id) / "autoclip_parts.zip"
    if not path.exists():
        raise HTTPException(404, "ZIP file not found.")
    return FileResponse(path, media_type="application/zip", filename="AutoClip_Studio_Parts.zip")


@app.get("/api/jobs/{job_id}/clips/{filename}")
def download_clip(job_id: str, filename: str):
    if job_id not in JOBS or JOBS[job_id].get("status") != "completed":
        raise HTTPException(404, "Clip not found.")
    if not re.fullmatch(r"part_\d{3,}\.mp4", filename):
        raise HTTPException(400, "Invalid clip filename.")
    path = job_dir(job_id) / "clips" / filename
    if not path.exists():
        raise HTTPException(404, "Clip not found.")
    return FileResponse(path, media_type="video/mp4", filename=filename)
