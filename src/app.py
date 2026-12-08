"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi import Depends, Request, Response
from pydantic import BaseModel
import base64
import binascii
import hashlib
import hmac
import json
import os
from pathlib import Path
import time

app = FastAPI(title="Mergington High School API",
              description="API for viewing and signing up for extracurricular activities")

SESSION_COOKIE_NAME = "teacher_session"
SESSION_LIFETIME_SECONDS = 8 * 60 * 60
PASSWORD_HASH_ITERATIONS = 600_000


class LoginRequest(BaseModel):
    username: str
    password: str


def _auth_config() -> tuple[dict[str, str], bytes, bool]:
    teacher_credentials = os.getenv("TEACHER_CREDENTIALS")
    session_secret = os.getenv("SESSION_SECRET")
    if not teacher_credentials or not session_secret:
        raise HTTPException(
            status_code=503,
            detail="Teacher authentication is not configured",
        )
    try:
        credentials = json.loads(teacher_credentials)
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=503,
            detail="TEACHER_CREDENTIALS must be a JSON object of password hashes",
        ) from error
    if not isinstance(credentials, dict) or not credentials or any(
        not isinstance(username, str)
        or not username
        or not isinstance(password_hash, str)
        or not password_hash
        for username, password_hash in credentials.items()
    ):
        raise HTTPException(
            status_code=503,
            detail="TEACHER_CREDENTIALS must be a non-empty JSON object of password hashes",
        )

    secret = session_secret.encode("utf-8")
    if len(secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="SESSION_SECRET must contain at least 32 bytes",
        )

    secure_cookie_setting = os.getenv("SESSION_COOKIE_SECURE", "true").lower()
    if secure_cookie_setting not in {"true", "false"}:
        raise HTTPException(
            status_code=503,
            detail="SESSION_COOKIE_SECURE must be true or false",
        )
    return credentials, secret, secure_cookie_setting == "true"


def _decode_urlsafe(value: str) -> bytes:
    padded_value = value + "=" * (-len(value) % 4)
    return base64.b64decode(padded_value, altchars=b"-_", validate=True)


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_text, digest_text = password_hash.split("$")
        iterations = int(iterations_text)
        salt = _decode_urlsafe(salt_text)
        expected_digest = _decode_urlsafe(digest_text)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid teacher password hash configuration") from error

    if (
        algorithm != "pbkdf2_sha256"
        or iterations < 100_000
        or len(salt) < 16
        or len(expected_digest) != 32
    ):
        raise ValueError("Invalid teacher password hash configuration")

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def _create_session(username: str, secret: bytes) -> str:
    payload = json.dumps(
        {"username": username, "expires": int(time.time()) + SESSION_LIFETIME_SECONDS},
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")
    signature = hmac.new(secret, payload, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{encoded_payload}.{encoded_signature}"


def _session_username(token: str | None, secret: bytes) -> str | None:
    if not token:
        return None
    try:
        encoded_payload, encoded_signature = token.split(".")
        payload = _decode_urlsafe(encoded_payload)
        signature = _decode_urlsafe(encoded_signature)
        session = json.loads(payload)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return None

    expected_signature = hmac.new(secret, payload, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected_signature):
        return None
    if not isinstance(session, dict):
        return None
    username = session.get("username")
    if (
        not isinstance(username, str)
        or type(session.get("expires")) is not int
        or session["expires"] <= int(time.time())
    ):
        return None
    return username


def require_teacher(request: Request) -> str:
    credentials, secret, _ = _auth_config()
    username = _session_username(
        request.cookies.get(SESSION_COOKIE_NAME), secret
    )
    if username not in credentials:
        raise HTTPException(status_code=401, detail="Teacher login required")
    return username


# Mount the static files directory
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=os.path.join(Path(__file__).parent,
          "static")), name="static")

# In-memory activity database
activities = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"]
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"]
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"]
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"]
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"]
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"]
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"]
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"]
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"]
    }
}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    return activities


@app.get("/auth/status")
def auth_status(request: Request):
    credentials, secret, _ = _auth_config()
    username = _session_username(request.cookies.get(SESSION_COOKIE_NAME), secret)
    return {
        "authenticated": username in credentials
    }


@app.post("/auth/login")
def login(credentials: LoginRequest, response: Response):
    teacher_credentials, secret, secure_cookie = _auth_config()
    password_hash = teacher_credentials.get(credentials.username)
    if password_hash is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    try:
        valid_password = _verify_password(credentials.password, password_hash)
    except ValueError as error:
        raise HTTPException(
            status_code=503,
            detail="Teacher password hash configuration is invalid",
        ) from error

    if not valid_password:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=_create_session(credentials.username, secret),
        max_age=SESSION_LIFETIME_SECONDS,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )
    return {"message": "Signed in"}


@app.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true",
        samesite="lax",
        path="/",
    )
    return {"message": "Signed out"}


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(
    activity_name: str, email: str, teacher: str = Depends(require_teacher)
):
    """Sign up a student for an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is not already signed up
    if email in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is already signed up"
        )

    # Add student
    activity["participants"].append(email)
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(
    activity_name: str, email: str, teacher: str = Depends(require_teacher)
):
    """Unregister a student from an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is signed up
    if email not in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity"
        )

    # Remove student
    activity["participants"].remove(email)
    return {"message": f"Unregistered {email} from {activity_name}"}
