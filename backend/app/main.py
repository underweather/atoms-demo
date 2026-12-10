import hashlib
import hmac
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.routes import health, projects
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    Activity,
    GeneratedFile,
    Message,
    Project,
    Task,
    TaskModelAssignment,
    Version,
)

logger = logging.getLogger(__name__)
ADMIN_SESSION_COOKIE = "atoms_admin_session"
ADMIN_SESSION_TTL_SECONDS = 12 * 60 * 60

app = FastAPI(
    title="Atoms Demo API",
    description="免登录的 AI 应用构建 Demo 后端基础 API。",
    version="0.1.0",
)

origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.include_router(projects.router, prefix="/api/v1")


class AdminLoginRequest(BaseModel):
    password: str


def _admin_auth_required() -> bool:
    return os.getenv("ADMIN_AUTH_REQUIRED", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def _session_signature(expires_at: str) -> str:
    secret = os.getenv("ADMIN_SESSION_SECRET", "")
    return hmac.new(
        secret.encode("utf-8"),
        expires_at.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def _valid_admin_session(token: str) -> bool:
    try:
        expires_at, signature = token.split(".", 1)
        expires = int(expires_at)
    except (AttributeError, ValueError):
        return False
    return expires > int(time.time()) and hmac.compare_digest(
        signature,
        _session_signature(expires_at),
    )


@app.middleware("http")
async def protect_admin_routes(request: Request, call_next):
    if not _admin_auth_required() or request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path
    is_login = path == "/api/v1/auth/login" and request.method == "POST"
    is_public_read = request.method == "GET" and (
        path == "/api/v1/health"
        or path.startswith("/api/v1/public/projects/")
    )
    is_public_frontend = request.method == "GET" and (
        path in ("/", "/login", "/favicon.svg", "/icons.svg")
        or path.startswith("/p/")
        or path.startswith("/assets/")
    )
    if is_login or is_public_read or is_public_frontend:
        return await call_next(request)

    if not _valid_admin_session(
        request.cookies.get(ADMIN_SESSION_COOKIE, "")
    ):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "请先登录站长账号。"},
        )
    return await call_next(request)


@app.post("/api/v1/auth/login")
def admin_login(payload: AdminLoginRequest, response: Response):
    if not _admin_auth_required():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="站长登录未启用。",
        )
    expected_password = os.getenv("ADMIN_PASSWORD", "")
    session_secret = os.getenv("ADMIN_SESSION_SECRET", "")
    if not expected_password or not session_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="站长登录配置不完整。",
        )
    if not hmac.compare_digest(
        payload.password.encode("utf-8"),
        expected_password.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="站长密码不正确。",
        )

    expires_at = str(int(time.time()) + ADMIN_SESSION_TTL_SECONDS)
    secure_cookie = os.getenv("APP_ENV", "").lower() == "production"
    response.set_cookie(
        key=ADMIN_SESSION_COOKIE,
        value=expires_at + "." + _session_signature(expires_at),
        max_age=ADMIN_SESSION_TTL_SECONDS,
        httponly=True,
        secure=secure_cookie,
        samesite="lax",
        path="/",
    )
    return {"authenticated": True}


@app.post("/api/v1/auth/logout")
def admin_logout(response: Response):
    response.delete_cookie(
        key=ADMIN_SESSION_COOKIE,
        path="/",
        secure=os.getenv("APP_ENV", "").lower() == "production",
        httponly=True,
        samesite="lax",
    )
    return {"authenticated": False}


@app.on_event("startup")
def create_tables():
    if _admin_auth_required():
        if len(os.getenv("ADMIN_PASSWORD", "")) < 24:
            raise RuntimeError(
                "ADMIN_PASSWORD must contain at least 24 characters when admin auth is enabled."
            )
        if len(os.getenv("ADMIN_SESSION_SECRET", "")) < 32:
            raise RuntimeError(
                "ADMIN_SESSION_SECRET must contain at least 32 characters when admin auth is enabled."
            )
    Base.metadata.create_all(bind=engine)
    recover_interrupted_tasks()


def recover_interrupted_tasks():
    db = SessionLocal()
    try:
        tasks = (
            db.query(Task)
            .filter(Task.status.in_(("queued", "running")))
            .all()
        )
        if not tasks:
            return
        now = datetime.now(timezone.utc)
        for task in tasks:
            message = "服务在构建完成前重启，本次任务已中断；可以重试。"
            task.status = "failed"
            task.error_message = message
            task.completed_at = now
            for activity in task.activities:
                if activity.status in ("queued", "running"):
                    activity.status = "failed"
                    activity.detail = "服务重启导致此步骤中断，未能完成。"
                    activity.completed_at = now
            project = db.query(Project).filter(Project.id == task.project_id).first()
            if project:
                project.status = (
                    "published"
                    if project.published_version_id
                    else "ready" if project.app_spec else "failed"
                )
                project.messages.append(
                    Message(
                        id=str(uuid4()),
                        role="system",
                        content=message,
                    )
                )
        db.commit()
        logger.warning("Marked %s interrupted build task(s) as failed", len(tasks))
    finally:
        db.close()


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if (
            response.status_code == 404
            and not path.startswith("api/")
            and "." not in path.rsplit("/", 1)[-1]
        ):
            return await super().get_response("index.html", scope)
        return response


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount(
        "/",
        SPAStaticFiles(directory=str(frontend_dist), html=True),
        name="frontend",
    )
