"""Seeded learner authentication with revocable, opaque sessions."""

from collections.abc import Callable, Mapping
from hashlib import pbkdf2_hmac, sha256
from secrets import compare_digest, token_bytes, token_urlsafe
from time import time

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from ..contracts.common import Contract
from ..db.database import OrchestratorDatabase

COOKIE = "tutoring_session"
SESSION_SECONDS = 8 * 60 * 60


class Credentials(Contract):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=160)


def derive(password: str, salt: bytes) -> bytes:
    return pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


class LearnerSessions:
    def __init__(
        self, database: OrchestratorDatabase, accounts: Mapping[str, str],
        *, clock: Callable[[], float] = time,
    ):
        if not accounts or any(not username or not password for username, password in accounts.items()):
            raise ValueError("Configure at least one seeded learner with a password")
        self.database = database
        self.clock = clock
        self.accounts = {}
        for username, password in accounts.items():
            salt = token_bytes(16)
            self.accounts[username] = (salt, derive(password, salt))
        salt = token_bytes(16)
        self.unknown_account = (salt, derive(token_urlsafe(24), salt))

    def sign_in(self, credentials: Credentials) -> str:
        record = self.accounts.get(credentials.username)
        salt, expected = record if record is not None else self.unknown_account
        matches = compare_digest(derive(credentials.password, salt), expected)
        if record is None or not matches:
            raise HTTPException(401, "Invalid learner sign-in")
        token = token_urlsafe(32)
        now = self.clock()
        with self.database.transaction(write=True) as db:
            db.execute("DELETE FROM learner_sessions WHERE expires_at <= ?", (now,))
            db.execute(
                "INSERT INTO learner_sessions (token_digest, learner_id, expires_at) VALUES (?, ?, ?)",
                (self.digest(token), credentials.username, now + SESSION_SECONDS),
            )
        return token

    @staticmethod
    def digest(token: str) -> str:
        return sha256(token.encode()).hexdigest()

    @staticmethod
    def check_origin(request: Request) -> None:
        origin = request.headers.get("origin")
        if origin is not None and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Cross-origin learner requests are not allowed")

    def token_from(self, request: Request) -> str:
        authorization = request.headers.get("authorization")
        if authorization is not None:
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer" or not token or " " in token:
                raise HTTPException(401, "Sign in to continue")
            return token
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            self.check_origin(request)
        token = request.cookies.get(COOKIE)
        if not token:
            raise HTTPException(401, "Sign in to continue")
        return token

    def require_learner(self, request: Request) -> str:
        token = self.token_from(request)
        with self.database.transaction() as db:
            row = db.execute(
                "SELECT learner_id FROM learner_sessions WHERE token_digest = ? AND expires_at > ?",
                (self.digest(token), self.clock()),
            ).fetchone()
        if row is None or row["learner_id"] not in self.accounts:
            raise HTTPException(401, "Sign in to continue")
        return row["learner_id"]

    def router(self) -> APIRouter:
        router = APIRouter(prefix="/auth")

        @router.post("/session", status_code=204)
        def sign_in(credentials: Credentials, request: Request) -> Response:
            self.check_origin(request)
            token = self.sign_in(credentials)
            response = Response(status_code=204, headers={"Cache-Control": "no-store"})
            response.set_cookie(
                COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
                secure=request.url.scheme == "https",
            )
            return response

        @router.delete("/session", status_code=204)
        def sign_out(request: Request) -> Response:
            token = self.token_from(request)
            with self.database.transaction(write=True) as db:
                db.execute("DELETE FROM learner_sessions WHERE token_digest = ?", (self.digest(token),))
            response = Response(status_code=204, headers={"Cache-Control": "no-store"})
            response.delete_cookie(
                COOKIE, httponly=True, samesite="strict", secure=request.url.scheme == "https",
            )
            return response

        return router
