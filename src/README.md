# Mergington High School Activities API

A simple FastAPI application for viewing extracurricular activities and managing student registrations.

## Features

- View activities and their current participants without signing in
- Require teacher sign-in to register or unregister students
- Keep teacher credentials out of the repository and store only a password hash in configuration

## Getting Started

1. From the repository root, install the dependencies:

   ```
   pip install -r requirements.txt
   ```

2. Configure teacher usernames with password hashes and a session signing key in the server environment. `TEACHER_CREDENTIALS` is a JSON object mapping usernames to PBKDF2-SHA256 password hashes. For local HTTP development, set `SESSION_COOKIE_SECURE=false`; use the secure default (`true`) when serving over HTTPS.

   Generate and export a password hash with:

   ```
   export TEACHER_USERNAME=teacher
   export TEACHER_CREDENTIALS="$(python -c 'import base64, getpass, hashlib, json, os, secrets; password=getpass.getpass(\"Teacher password: \").encode(); salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac(\"sha256\", password, salt, 600000); encode=lambda value: base64.urlsafe_b64encode(value).decode().rstrip(\"=\"); print(json.dumps({os.environ[\"TEACHER_USERNAME\"]: f\"pbkdf2_sha256$600000${encode(salt)}${encode(digest)}\"}))')"
   export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
   export SESSION_COOKIE_SECURE=false
   ```

   To configure additional teachers, add each username and its separately generated hash to the `TEACHER_CREDENTIALS` JSON object. Keep the hashes and signing key in deployment secrets or local environment configuration; do not commit them. Without these settings, activity viewing remains available but sign-in and registration changes are disabled.

3. From the `src` directory, start the application:

   ```
   uvicorn app:app --reload
   ```

4. Open http://localhost:8000.

## API Endpoints

| Method | Endpoint | Description |
| ------ | -------- | ----------- |
| GET | `/activities` | Get activities and their current participants |
| GET | `/auth/status` | Check whether the current browser has a teacher session |
| POST | `/auth/login` | Sign in with a configured teacher username and password |
| POST | `/auth/logout` | Sign out and clear the teacher session |
| POST | `/activities/{activity_name}/signup?email=student@mergington.edu` | Register a student (teacher session required) |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Unregister a student (teacher session required) |

## Data Model

Activities and participant lists are stored in memory and reset when the server restarts.
