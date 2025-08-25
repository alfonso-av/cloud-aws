from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
import os
from auth import authenticate_token, users

router = APIRouter(tags=["pages"])

directory_path = os.path.join(os.path.dirname(__file__), 'public')

@router.get("/")
async def main_page(user=Depends(authenticate_token)):
    return FileResponse(os.path.join(directory_path, "index.html"))

@router.get("/admin")
async def admin_page(user=Depends(authenticate_token)):
    user_obj = users.get(user["username"])
    if not user_obj or not user_obj["admin"]:
        raise HTTPException(status_code=403, detail="Unauthorised user requested admin content.")
    return FileResponse(os.path.join(directory_path, "admin.html"))
