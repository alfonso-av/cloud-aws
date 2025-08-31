from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import os

from auth import router as auth_router
from api import router as pages_router
from files import router as files_router
from jobs import router as jobs_router
from metadata import router as metadata_router


app = FastAPI()

# Secret key 
app.secret_key = 'e9aae26be08551392be664d620fb422350a30349899fc254a0f37bfa1b945e36ff20d25b12025e1067f9b69e8b8f2ef0f767f6fff6279e5755668bf4bae88588'

# Static files
directory_path = os.path.join(os.path.dirname(__file__), 'public')
os.makedirs(directory_path, exist_ok=True)
app.mount("/public", StaticFiles(directory=directory_path), name="public")

# Register routers
app.include_router(auth_router)
app.include_router(pages_router)
app.include_router(files_router)
app.include_router(jobs_router)
app.include_router(metadata_router)

# Run with: uvicorn app:app --host 0.0.0.0 --port 3000
