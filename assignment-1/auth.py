from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt, datetime
from datetime import timezone
from models import LoginSchema
from fastapi import status

router = APIRouter(tags=["auth"])
security = HTTPBearer()

# Hardcoded users
users = {
    'CAB432': 
      {"password": "supersecret", 
       "admin": False},

    'admin': 
      {"password": "admin", 
       "admin": True}
}

# Token helpers
def generate_access_token(username: str, secret: str) -> str:
    role = "admin" if users.get(username, {}).get("admin") else "user"
    payload = {
        "username": username,
        "role": role,
        "exp": datetime.datetime.now(timezone.utc) + datetime.timedelta(minutes=30)
    }
    return jwt.encode(payload, secret, algorithm="HS256")

def decode_token(token: str, secret: str):
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

async def authenticate_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=403, detail="Invalid authentication scheme")

    from app import app
    decoded = decode_token(credentials.credentials, app.secret_key)
    user = users.get(decoded.get("username")) or {}
    if not user:
        raise HTTPException(status_code=401, detail="Invalid user")

    return {"username": decoded["username"], "admin": user["admin"]}

# Endpoint: POST /login
@router.post("/login")
async def login(credentials: LoginSchema):
    from app import app
    user = users.get(credentials.username)
    if not user or user["password"] != credentials.password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = generate_access_token(credentials.username, app.secret_key)
    return {"authToken": token}
