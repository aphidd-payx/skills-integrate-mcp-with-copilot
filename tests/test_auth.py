import asyncio
import base64
import hashlib
import json
import os
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from src import app as app_module


def make_password_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    encode = lambda value: base64.urlsafe_b64encode(value).decode().rstrip("=")
    return f"pbkdf2_sha256$100000${encode(salt)}${encode(digest)}"


async def asgi_request(path, method="GET", body=b"", headers=()):
    parsed_url = urlsplit(path)
    request_headers = [(b"host", b"testserver"), *headers]
    if body:
        request_headers.append((b"content-type", b"application/json"))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": unquote(parsed_url.path),
        "raw_path": parsed_url.path.encode(),
        "query_string": parsed_url.query.encode(),
        "headers": request_headers,
        "server": ("testserver", 80),
        "client": ("testclient", 12345),
        "root_path": "",
    }
    messages = []
    request_sent = False

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    await app_module.app(scope, receive, send)
    response = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"")
        for message in messages
        if message["type"] == "http.response.body"
    )
    return response["status"], dict(response["headers"]), response_body


class TeacherAuthTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "TEACHER_CREDENTIALS": json.dumps(
                    {"teacher": make_password_hash("correct horse")}
                ),
                "SESSION_SECRET": "test-session-secret-with-at-least-32-bytes",
                "SESSION_COOKIE_SECURE": "false",
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def request(self, path, method="GET", body=None, headers=()):
        return asyncio.run(
            asgi_request(
                path,
                method=method,
                body=json.dumps(body).encode() if body is not None else b"",
                headers=headers,
            )
        )

    def test_activity_mutations_require_teacher_session(self):
        participants_before = list(app_module.activities["Chess Club"]["participants"])
        self.addCleanup(
            app_module.activities["Chess Club"].__setitem__,
            "participants",
            participants_before,
        )

        status, _, body = self.request("/activities")
        self.assertEqual(status, 200)
        self.assertIn(b"michael@mergington.edu", body)

        status, _, _ = self.request(
            "/activities/Chess%20Club/signup?email=new%40mergington.edu",
            method="POST",
        )
        self.assertEqual(status, 401)

        status, _, _ = self.request(
            "/activities/Chess%20Club/unregister?email=michael%40mergington.edu",
            method="DELETE",
        )
        self.assertEqual(status, 401)
        self.assertEqual(
            app_module.activities["Chess Club"]["participants"], participants_before
        )

    def test_teacher_login_allows_registration_and_unregistration(self):
        status, _, _ = self.request(
            "/auth/login",
            method="POST",
            body={"username": "teacher", "password": "wrong password"},
        )
        self.assertEqual(status, 401)

        status, headers, _ = self.request(
            "/auth/login",
            method="POST",
            body={"username": "teacher", "password": "correct horse"},
        )
        self.assertEqual(status, 200)
        cookie = headers[b"set-cookie"].decode()
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        cookie_header = (b"cookie", cookie.split(";", 1)[0].encode())

        email = "new@mergington.edu"
        participants = app_module.activities["Chess Club"]["participants"]
        self.addCleanup(
            app_module.activities["Chess Club"].__setitem__,
            "participants",
            [participant for participant in participants if participant != email],
        )
        status, _, _ = self.request(
            f"/activities/Chess%20Club/signup?email={email.replace('@', '%40')}",
            method="POST",
            headers=(cookie_header,),
        )
        self.assertEqual(status, 200)
        self.assertIn(email, participants)

        status, _, _ = self.request(
            f"/activities/Chess%20Club/unregister?email={email.replace('@', '%40')}",
            method="DELETE",
            headers=(cookie_header,),
        )
        self.assertEqual(status, 200)
        self.assertNotIn(email, participants)


if __name__ == "__main__":
    unittest.main()
