from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
import os, uuid, subprocess, asyncio
from datetime import datetime

from auth import authenticate_token
from files import FILES  # uploaded files dictionary

router = APIRouter(tags=["jobs"])

# Folder where transcoded outputs will be stored
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "data", "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Store job details in memory since no db
JOBS = {}

# ---------------- PARALLEL JOB RUNNER ----------------
# This function is responsible for actually runing ffmpeg to transcode a file
# runs in parallel using asyncio.create_task so multiple jobs can happen at once
async def run_job(job_id: str):
    job = JOBS.get(job_id)
    if not job or job["status"] != "queued":
        return

    job["status"] = "processing"
    job["started_at"] = datetime.now().isoformat(timespec="seconds")

    # ffmpeg command: upscale to 4K, encode to H.264 video and AAC audio
    cmd = [
        "ffmpeg", "-y",
        "-i", job["input"],
        "-vf", "scale=3840:2160:flags=lanczos",   # upscale to 4K
        "-c:v", "libx264",                       # H.264 video codec
        "-preset", "fast",                       # tradeoff between speed/quality
        "-c:a", "aac",                           # AAC audio codec
        job["output"]
    ]

    try:
        # Run ffmpeg in a background thread so FastAPI event loop is not blocked
        result = await asyncio.to_thread(
            lambda: subprocess.run(cmd, capture_output=True, text=True)
        )
        # mark done if ffmpeg finishes successfully
        if result.returncode == 0 and os.path.exists(job["output"]):
            job["status"] = "done"
        else:
            job["status"] = "error"
            job["error_log"] = result.stderr[-400:]  # keep only last part of error log
    except Exception as e:
        job["status"] = "error"
        job["error_log"] = str(e)
    finally:
        job["finished_at"] = datetime.now().isoformat(timespec="seconds")

# ---------------- ROUTES ----------------
@router.post("/jobs")
async def create_job(file_id: str, user=Depends(authenticate_token)):
    """
    Create a new transcoding job.
    Ditched FIFO queue idea cause of blocking issues 
    so now this immediately launches the job in parallel
    """
    file_info = FILES.get(file_id)
    if not file_info:
        raise HTTPException(status_code=404, detail="File not found")

    # Make a new job entry
    job_id = str(uuid.uuid4())
    original_filename = file_info["original_name"]
    timestamp = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
    transcoded_name = f"{os.path.splitext(original_filename)[0]}_transcoded_{timestamp}.mp4"
    output_path = os.path.join(OUTPUT_DIR, transcoded_name)

    JOBS[job_id] = {
        "job_id": job_id,
        "file_id": file_id, 
        "owner": user.get("username"),     # who created the job
        "status": "queued",
        "original_file": original_filename,
        "transcoded_file": transcoded_name,
        "input": file_info["path"],        # path to uploaded file
        "output": output_path,             # path for transcoded output
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "started_at": None,
        "finished_at": None,
    }

    # Start transcoding immediately (in parallel)
    asyncio.create_task(run_job(job_id))

    return {
        "job_id": job_id,
        "status": "queued",
        "message": f"Parallel job created for {original_filename}, now processing."
    }

@router.post("/jobs/parallel")
async def create_job_parallel(file_id: str, user=Depends(authenticate_token)):
    file_info = FILES.get(file_id)
    if not file_info:
        raise HTTPException(status_code=404, detail="File not found")

    job_id = str(uuid.uuid4())
    original_filename = file_info["original_name"]
    timestamp = datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
    transcoded_name = f"{os.path.splitext(original_filename)[0]}_transcoded_{timestamp}.mp4"
    output_path = os.path.join(OUTPUT_DIR, transcoded_name)

    JOBS[job_id] = {
        "job_id": job_id,
        "owner": user.get("username"),
        "status": "queued",
        "original_file": original_filename,
        "transcoded_file": transcoded_name,
        "input": file_info["path"],
        "output": output_path,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "started_at": None,
        "finished_at": None,
    }

    # run immediately in parallel
    asyncio.create_task(run_job(job_id))

    return {
        "job_id": job_id,
        "status": "queued",
        "message": f"Parallel job created for {original_filename}, now processing."
    }

@router.get("/jobs/{job_id}")
async def get_job(job_id: str, user=Depends(authenticate_token)):
    """Get the details of a single job, with access control applied."""
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Regular users can only see their own jobs
    if not user.get("admin") and job["owner"] != user["username"]:
        raise HTTPException(status_code=403, detail="Not allowed to access this job")

    return job

@router.get("/jobs")
async def list_jobs(user=Depends(authenticate_token)):
    """
    List all jobs.
    - Admins can see everything
    - Normal users only see their own
    - Also show uploaded files that haven’t been started as jobs yet
    """
    job_entries = list(JOBS.values())

    # Include uploaded files that don't yet have a job
    for fid, f in FILES.items():
        already_has_job = any(j.get("input") == f["path"] for j in job_entries)
        if not already_has_job:
            job_entries.append({
                "job_id": None,
                "file_id": fid,
                "owner": f.get("owner", "N/A"),
                "status": "uploaded",  # 👈 special state
                "original_file": f["original_name"],
                "transcoded_file": None,
                "created_at": f.get("created_at"),
            })


    # Apply access control
    if user.get("admin"):
        return {"jobs": job_entries}
    else:
        return {"jobs": [j for j in job_entries if j["owner"] == user["username"]]}

@router.get("/download/{job_id}")
async def download(job_id: str, user=Depends(authenticate_token)):
    """Download a transcoded file if it’s finished."""
    job = JOBS.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(status_code=404, detail="Output not ready")

    # makes sure that users can only download their own jobs
    if not user.get("admin") and job["owner"] != user["username"]:
        raise HTTPException(status_code=403, detail="Not allowed to download this job")

    return FileResponse(job["output"], media_type="video/mp4", filename=job["transcoded_file"])
