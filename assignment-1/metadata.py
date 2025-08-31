from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from typing import Optional

import requests, shutil
from fastapi.responses import FileResponse
import subprocess, json, os
import uuid


from auth import authenticate_token
from files import FILES  # access uploaded files dictionary

OMDB_API_KEY = "8ee90913"
OMDB_URL = "http://www.omdbapi.com/"

# Directory to store downloaded posters
POSTERS_DIR = os.path.join(os.path.dirname(__file__), "data", "posters")
os.makedirs(POSTERS_DIR, exist_ok=True)

router = APIRouter(tags=["metadata"])


@router.get("/movies/search")
async def search_movies(query: str, user=Depends(authenticate_token)):
    """
    Search OMDb for possible matches.
    Example: GET /movies/search?query=Harry Potter
    """
    params = {"s": query, "apikey": OMDB_API_KEY}
    resp = requests.get(OMDB_URL, params=params)

    if resp.status_code != 200:
        raise HTTPException(status_code=500, detail="OMDb API request failed")

    data = resp.json()
    if data.get("Response") == "False":
        return {"query": query, "results": [], "note": "No matches found"}

    return {
        "query": query,
        "results": data.get("Search", [])  # list of dicts with Title, Year, imdbID, Poster
    }


@router.post("/files/upload_with_movie")
async def upload_with_movie(
    uploaded: UploadFile = File(...),
    movie_title: Optional[str] = Form(None),
    imdbID: Optional[str] = Form(None),
    user=Depends(authenticate_token)
):
    """
    Upload a video file.
    - If movie_title is given (but no imdbID), we only return OMDb matches (file not saved yet).
    - If imdbID is provided, we save the file and attach that movie’s metadata.
    - If nothing is provided, we just save the file (plain upload).
    """
    # If movie_title given but no imdbID then search only, don’t upload
    if movie_title and not imdbID:
        resp = requests.get(OMDB_URL, params={"s": movie_title, "apikey": OMDB_API_KEY})
        if resp.status_code != 200:
            raise HTTPException(status_code=500, detail="OMDb request failed")

        data = resp.json()
        if data.get("Response") == "False":
            return {"matches": [], "message": f"No matches for '{movie_title}'"}

        return {
            "matches": data.get("Search", []),  # list of {Title, Year, imdbID, Poster}
            "message": "These are the possible matches. Choose an imdbID and try again."
        }

    # if imdbID is provided now we actually save the file and attach metadata
    file_id = str(uuid.uuid4())
    filename = uploaded.filename or "video.mp4"
    dest = os.path.join("data", "uploads", f"{file_id}__{filename}")
    os.makedirs(os.path.dirname(dest), exist_ok=True)

    with open(dest, "wb") as f:
        shutil.copyfileobj(uploaded.file, f)

    FILES[file_id] = {
        "path": dest,
        "original_name": filename,
        "owner": user.get("username"),
        "created_at": "now"
    }

    movie_info = None
    if imdbID:
        resp = requests.get(OMDB_URL, params={"i": imdbID, "apikey": OMDB_API_KEY})
        if resp.status_code == 200:
            data = resp.json()
            if data.get("Response") != "False":
                movie_info = {
                    "Title": data.get("Title"),
                    "Year": data.get("Year"),
                    "Genre": data.get("Genre"),
                    "Director": data.get("Director"),
                    "Plot": data.get("Plot"),
                    "Rating": data.get("imdbRating"),
                    "Poster": data.get("Poster"),
                    "imdbID": imdbID
                }
                FILES[file_id]["movie_info"] = movie_info

    return {
        "file_id": file_id,
        "filename": filename,
        "movie_info": movie_info,
        "message": "Uploaded successfully" if not imdbID else "Uploaded with movie metadata"
    }



@router.get("/files/{file_id}/full_metadata")
async def get_full_metadata(file_id: str, user=Depends(authenticate_token)):
    """
    Combines ffprobe technical metadata with any attached movie metadata.
    """
    file_info = FILES.get(file_id)
    if not file_info:
        raise HTTPException(status_code=404, detail="File not found")

    # --- File metadata via ffprobe ---
    input_path = file_info["path"]
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        input_path
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        metadata = json.loads(result.stdout)
    except Exception as e:
        metadata = {"error": f"ffprobe failed: {e}"}

    # --- Attached movie info ---
    movie_info = file_info.get("movie_info")

    return {
        "file_id": file_id,
        "filename": file_info["original_name"],
        "metadata": metadata,       # technical details
        "movie_info": movie_info    # optional
    }

