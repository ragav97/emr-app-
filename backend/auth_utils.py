"""JWT + bcrypt auth + RBAC + GPS geofence utilities."""
import os
import jwt
import math
import hashlib
import hmac
import base64
import bcrypt
from datetime import datetime, timezone, timedelta
from starlette.requests import Request
from fastapi import HTTPException
from typing import List, Optional

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60 * 12  # 12h for hospital shifts
REFRESH_TOKEN_DAYS = 7
ESIGNATURE_TOKEN_MINUTES = 5    # Tight TTL for e-signatures

# Role hierarchy
ROLES = ["admin", "consultant", "senior_resident", "doctor", "nurse", "intern", "allied_health", "pharmacist" ]


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is missing.")
    return secret


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_MINUTES),
        "iat": datetime.now(timezone.utc),
        "type": "access",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_DAYS),
        "type": "refresh",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def create_esignature_token(user_id: str, resource_id: str) -> str:
    payload = {
        "sub": user_id,
        "resource_id": resource_id,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ESIGNATURE_TOKEN_MINUTES), # Fixed: Added Expiration
        "iat": datetime.now(timezone.utc),
        "type": "e_signature",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


def extract_token(request: Request) -> Optional[str]:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    return token


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    )
    c = 2 * math.asin(math.sqrt(a))
    return R * c


def is_within_geofence(lat: Optional[float], lng: Optional[float]) -> bool:
    if lat is None or lng is None:
        return False
    try:
        # Fixed: Updated fallbacks to approximate Erode, TN coordinates
        h_lat = float(os.environ.get("HOSPITAL_LAT", "11.3410"))
        h_lng = float(os.environ.get("HOSPITAL_LNG", "77.7172"))
        radius = float(os.environ.get("HOSPITAL_GEOFENCE_KM", "2.0"))
        return haversine_km(lat, lng, h_lat, h_lng) <= radius
    except Exception:
        return False