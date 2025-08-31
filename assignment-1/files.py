from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
import os, uuid
from auth import authenticate_token
from models import FileUploadResponse
from utils import _now_iso

router = APIRouter(tags=["files"])

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

FILES = {}

@router.post("/files", response_model=FileUploadResponse)
async def upload_file(uploaded: UploadFile = File(...), user=Depends(authenticate_token)):
    username = user.get("username") or "unknown"
    file_id = str(uuid.uuid4())
    safe_name = uploaded.filename or "input.bin"
    dest_path = os.path.join(UPLOAD_DIR, f"{file_id}__{safe_name}")

    try:
        with open(dest_path, "wb") as out_f:
            while True:
                chunk = await uploaded.read(1024 * 1024)
                if not chunk:
                    break
                out_f.write(chunk)
    finally:
        await uploaded.close()

    FILES[file_id] = {
        "path": dest_path,
        "original_name": safe_name,
        "owner": username,
        "created_at": _now_iso(),
    }

    return FileUploadResponse(file_id=file_id, filename=safe_name, message="Upload successful")

@router.get("/files/{file_id}")
async def get_file(file_id: str, user=Depends(authenticate_token)):
    """
    Get info about an uploaded file, including any attached movie metadata.
    """
    file_info = FILES.get(file_id)
    if not file_info:
        raise HTTPException(status_code=404, detail="File not found")

    return {
        "file_id": file_id,
        "filename": file_info["original_name"],
        "path": file_info["path"],
        "owner": file_info["owner"],
        "created_at": file_info["created_at"],
        "movie_info": file_info.get("movie_info")  # new: show attached movie if present
    }

