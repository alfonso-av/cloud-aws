# jobs.py
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
import os, uuid, subprocess

from auth import authenticate_token
from files import FILES  # where uploaded files are tracked

router = APIRouter(tags=["jobs"])

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "data", "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Just a dictionary to remember jobs
JOBS = {}

@router.post("/jobs")
async def create_job(file_id: str, user=Depends(authenticate_token)):
    """Very simple: take an uploaded file and transcode it with ffmpeg."""
    file_info = FILES.get(file_id)
    if not file_info:
        raise HTTPException(status_code=404, detail="File not found")

    job_id = str(uuid.uuid4())
    output_path = os.path.join(OUTPUT_DIR, f"{job_id}.mp4")

    # Basic ffmpeg command (always H.264 + AAC)
    # https://www.gumlet.com/learn/ffmpeg-python/ <--- using subprocess to run ffmpeg
    cmd = ["ffmpeg", "-y", "-i", file_info["path"], "-c:v", "libx264", "-c:a", "aac", output_path]

    # Run ffmpeg (blocking, very simple)
    result = subprocess.run(cmd, capture_output=True, text=True)

    JOBS[job_id] = {
        "status": "done" if result.returncode == 0 else "error",
        "output": output_path if result.returncode == 0 else None,
        # "log": result.stderr[-300:]
    }

    return {"job_id": job_id, "status": JOBS[job_id]["status"]}

@router.get("/jobs/{job_id}")
async def get_job(job_id: str, user=Depends(authenticate_token)):
    """Check if the job finished."""
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@router.get("/download/{job_id}")
async def download(job_id: str, user=Depends(authenticate_token)):
    """Download the finished video."""
    job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(status_code=404, detail="Output not ready")
    return FileResponse(job["output"], media_type="video/mp4", filename=f"{job_id}.mp4")
