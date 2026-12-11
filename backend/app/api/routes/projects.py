import io
import json
import zipfile
from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models.project import (
    GeneratedFile,
    Message,
    Project,
    Task,
    TaskModelAssignment,
    Version,
)
from app.schemas.generation import (
    AgentModelSelection,
    GeneratedFileRead,
    ModelProfileRead,
    PublicAppRead,
    TaskRead,
    VersionRead,
)
from app.schemas.project import MessageCreate, ProjectCreate, ProjectRead
from pydantic import BaseModel, Field, constr
from app.services.llm import get_configured_models
from app.services.workflow import create_activities, run_task

router = APIRouter(tags=["projects"])


class TodoItem(BaseModel):
    id: constr(min_length=1, max_length=128)
    text: constr(strip_whitespace=True, min_length=1, max_length=500)
    completed: bool


class PreviewStateRead(BaseModel):
    todo_items: List[TodoItem] = Field(default_factory=list)


class PreviewStateUpdate(BaseModel):
    todo_items: List[TodoItem] = Field(default_factory=list, max_items=500)


def _not_found(resource):
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "NOT_FOUND", "message": resource + "不存在。"},
    )


def _ensure_project(db: Session, project_id: str):
    project = (
        db.query(Project)
        .options(joinedload(Project.messages))
        .filter(Project.id == project_id)
        .first()
    )
    if project is None:
        raise _not_found("项目")
    return project


def _validate_agent_models(agent_models):
    configured_ids = {profile["id"] for profile in get_configured_models()}
    if not configured_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "NO_MODELS_CONFIGURED",
                "message": "尚未配置可用模型，请先在 backend/.env 中配置一个模型档案并重启后端。",
            },
        )
    unavailable = sorted(set(agent_models.values()) - configured_ids)
    if unavailable:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "MODEL_PROFILE_UNAVAILABLE",
                "message": "所选模型未配置或已不可用，请刷新模型列表后重试。",
            },
        )
    return agent_models


def _queue_task(
    db: Session,
    project: Project,
    prompt: str,
    agent_models,
    background_tasks,
):
    _validate_agent_models(agent_models)
    active_task = (
        db.query(Task)
        .filter(Task.project_id == project.id, Task.status.in_(("queued", "running")))
        .first()
    )
    if active_task:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "TASK_ALREADY_RUNNING",
                "message": "当前项目已有构建任务正在执行，请等待完成后再提交。",
            },
        )

    task = Task(
        id=str(uuid4()),
        project_id=project.id,
        prompt=prompt,
        status="queued",
    )
    task.activities = create_activities(task.id)
    task.model_assignments = [
        TaskModelAssignment(
            id=str(uuid4()),
            agent_key=agent_key,
            profile_id=profile_id,
        )
        for agent_key, profile_id in agent_models.items()
    ]
    project.status = "building"
    db.add(task)
    db.commit()
    db.refresh(task)
    background_tasks.add_task(run_task, task.id)
    return task


@router.get("/models", response_model=List[ModelProfileRead])
def list_models():
    return get_configured_models()


@router.get("/projects", response_model=List[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.updated_at.desc()).all()


@router.post(
    "/projects",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)):
    project_name = payload.name
    if not project_name:
        project_name = payload.prompt.strip().splitlines()[0][:48].strip()
    if not project_name:
        project_name = "未命名项目"

    project = Project(
        id=str(uuid4()),
        name=project_name,
        project_type=payload.project_type,
        status="draft",
    )
    project.messages.append(
        Message(
            id=str(uuid4()),
            role="user",
            content=payload.prompt.strip(),
        )
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return _ensure_project(db, project_id)


@router.post(
    "/projects/{project_id}/build",
    response_model=TaskRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_initial_build(
    project_id: str,
    payload: AgentModelSelection,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    project = _ensure_project(db, project_id)
    first_prompt = next(
        (message.content for message in project.messages if message.role == "user"),
        None,
    )
    if not first_prompt:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INITIAL_PROMPT_MISSING",
                "message": "项目没有可用于构建的初始需求。",
            },
        )
    return _queue_task(
        db,
        project,
        first_prompt,
        payload.agent_models,
        background_tasks,
    )


@router.post(
    "/projects/{project_id}/messages",
    response_model=TaskRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def send_message(
    project_id: str,
    payload: MessageCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    project = _ensure_project(db, project_id)
    _validate_agent_models(payload.agent_models)
    if not project.app_spec and not any(
        message.role == "user" for message in project.messages
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INITIAL_PROMPT_MISSING",
                "message": "请先为项目提供初始需求。",
            },
        )
    project.messages.append(
        Message(id=str(uuid4()), role="user", content=payload.content)
    )
    db.flush()
    return _queue_task(
        db,
        project,
        payload.content,
        payload.agent_models,
        background_tasks,
    )


@router.get(
    "/projects/{project_id}/tasks",
    response_model=List[TaskRead],
)
def list_project_tasks(project_id: str, db: Session = Depends(get_db)):
    if db.query(Project.id).filter(Project.id == project_id).first() is None:
        raise _not_found("项目")
    return (
        db.query(Task)
        .options(joinedload(Task.activities))
        .filter(Task.project_id == project_id)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .limit(20)
        .all()
    )


@router.get("/tasks/{task_id}", response_model=TaskRead)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = (
        db.query(Task)
        .options(joinedload(Task.activities))
        .filter(Task.id == task_id)
        .first()
    )
    if task is None:
        raise _not_found("任务")
    return task


@router.post(
    "/tasks/{task_id}/retry",
    response_model=TaskRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_task(
    task_id: str,
    payload: AgentModelSelection,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    previous_task = db.query(Task).filter(Task.id == task_id).first()
    if previous_task is None:
        raise _not_found("任务")
    if previous_task.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "TASK_NOT_FAILED",
                "message": "只有失败的任务可以重试。",
            },
        )
    project = _ensure_project(db, previous_task.project_id)
    return _queue_task(
        db,
        project,
        previous_task.prompt,
        payload.agent_models,
        background_tasks,
    )


@router.get(
    "/projects/{project_id}/versions",
    response_model=List[VersionRead],
)
def list_versions(project_id: str, db: Session = Depends(get_db)):
    if db.query(Project.id).filter(Project.id == project_id).first() is None:
        raise _not_found("项目")
    return (
        db.query(Version)
        .filter(Version.project_id == project_id)
        .order_by(Version.version_number.desc())
        .all()
    )


@router.get(
    "/projects/{project_id}/files",
    response_model=List[GeneratedFileRead],
)
def list_generated_files(
    project_id: str,
    version_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if db.query(Project.id).filter(Project.id == project_id).first() is None:
        raise _not_found("项目")
    if version_id:
        version = (
            db.query(Version)
            .filter(
                Version.id == version_id,
                Version.project_id == project_id,
            )
            .first()
        )
    else:
        version = (
            db.query(Version)
            .filter(Version.project_id == project_id)
            .order_by(Version.version_number.desc())
            .first()
        )
    if version is None:
        return []
    return (
        db.query(GeneratedFile)
        .filter(GeneratedFile.version_id == version.id)
        .order_by(GeneratedFile.path)
        .all()
    )


@router.post("/projects/{project_id}/publish")
def publish_project(project_id: str, db: Session = Depends(get_db)):
    project = _ensure_project(db, project_id)
    version = (
        db.query(Version)
        .filter(Version.project_id == project_id)
        .order_by(Version.version_number.desc())
        .first()
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_NOT_READY",
                "message": "当前项目还没有可发布的已完成版本。",
            },
        )
    version.published_at = datetime.now(timezone.utc)
    project.published_version_id = version.id
    project.status = "published"
    db.commit()
    return {
        "status": "published",
        "version_id": version.id,
        "version_number": version.version_number,
        "url": "/p/" + project.id,
    }


def _preview_state(project: Project, version_id: str) -> dict:
    config = project.preview_config if isinstance(project.preview_config, dict) else {}
    states = config.get("preview_states") if isinstance(config.get("preview_states"), dict) else {}
    state = states.get(version_id)
    return state if isinstance(state, dict) else {}


def _resolve_preview_version(db: Session, project: Project, version_id: Optional[str]):
    if version_id:
        version = (
            db.query(Version)
            .filter(Version.id == version_id, Version.project_id == project.id)
            .first()
        )
    else:
        version = (
            db.query(Version)
            .filter(Version.project_id == project.id)
            .order_by(Version.version_number.desc())
            .first()
        )
    return version


@router.get("/projects/{project_id}/preview-state", response_model=PreviewStateRead)
def get_preview_state(
    project_id: str,
    version_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    project = _ensure_project(db, project_id)
    version = _resolve_preview_version(db, project, version_id)
    if version is None:
        return {"todo_items": []}
    state = _preview_state(project, version.id)
    return {"todo_items": state.get("todo_items", [])}


@router.put("/projects/{project_id}/preview-state", response_model=PreviewStateRead)
def update_preview_state(
    project_id: str,
    payload: PreviewStateUpdate,
    version_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    project = _ensure_project(db, project_id)
    version = _resolve_preview_version(db, project, version_id)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_NOT_READY",
                "message": "当前项目还没有可保存预览状态的版本。",
            },
        )
    config = dict(project.preview_config) if isinstance(project.preview_config, dict) else {}
    states = dict(config.get("preview_states")) if isinstance(config.get("preview_states"), dict) else {}
    states[version.id] = {"todo_items": [item.dict() for item in payload.todo_items]}
    config["preview_states"] = states
    project.preview_config = config
    db.commit()
    return {"todo_items": payload.todo_items}

@router.get("/public/projects/{project_id}", response_model=PublicAppRead)
def get_published_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None:
        raise _not_found("项目")
    if not project.published_version_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "PROJECT_NOT_PUBLISHED",
                "message": "该项目尚未发布。",
            },
        )
    version = (
        db.query(Version)
        .filter(
            Version.id == project.published_version_id,
            Version.project_id == project.id,
        )
        .first()
    )
    if version is None:
        raise _not_found("已发布版本")
    return {
        "project_id": project.id,
        "project_name": project.name,
        "version_id": version.id,
        "version_number": version.version_number,
        "app_spec": version.app_spec,
        "preview_state": _preview_state(project, version.id),
    }


@router.get("/projects/{project_id}/export")
def export_project(project_id: str, db: Session = Depends(get_db)):
    project = _ensure_project(db, project_id)
    version = (
        db.query(Version)
        .filter(Version.project_id == project_id)
        .order_by(Version.version_number.desc())
        .first()
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "VERSION_NOT_READY",
                "message": "当前项目还没有可导出的已完成版本。",
            },
        )
    files = (
        db.query(GeneratedFile)
        .filter(GeneratedFile.version_id == version.id)
        .order_by(GeneratedFile.path)
        .all()
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        output.writestr(
            "app-spec.json",
            json.dumps(version.app_spec, ensure_ascii=False, indent=2),
        )
        for generated_file in files:
            output.writestr(generated_file.path, generated_file.content)
    archive.seek(0)
    filename = "atoms-project-{}.zip".format(project.id[:8])
    return StreamingResponse(
        archive,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="{}"'.format(filename)},
    )


