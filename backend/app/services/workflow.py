import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session, joinedload

from app.db.session import SessionLocal
from app.models.project import Activity, GeneratedFile, Message, Project, Task, Version
from app.services.llm import (
    LLMConfigurationError,
    LLMProviderError,
    complete_generation,
    complete_text,
)

logger = logging.getLogger(__name__)


WORKFLOW_STEPS = (
    ("mike", "分析需求", "提炼目标用户、核心问题与成功标准。"),
    ("emma", "梳理产品范围", "根据需求明确页面、功能和关键交互。"),
    ("bob", "规划应用结构", "规划信息架构、数据呈现和安全预览结构。"),
    ("alex", "生成应用与源码", "调用模型生成应用规格和可查看的 Vue 源码。"),
)


def create_activities(task_id):
    return [
        Activity(
            id=str(uuid4()),
            task_id=task_id,
            agent_key=agent_key,
            title=title,
            detail=description,
            status="queued",
            sequence=index,
        )
        for index, (agent_key, title, description) in enumerate(WORKFLOW_STEPS, 1)
    ]


def _run_agent(
    agent_key,
    profile_id,
    prompt,
    project_type,
    brief,
    product_scope,
    architecture,
    current_spec,
):
    existing = (
        json.dumps(current_spec, ensure_ascii=False)
        if current_spec
        else "无（首次生成）"
    )
    if agent_key == "mike":
        return complete_text(
            "你是 Mike，产品团队负责人。用中文输出精炼需求简报，包含目标用户、问题和成功标准；不要臆造用户未提及的事实。",
            "应用类型：{0}\n用户需求：{1}\n现有应用规格：{2}".format(
                project_type, prompt, existing
            ),
            profile_id,
        )
    if agent_key == "emma":
        return complete_text(
            "你是 Emma，产品经理。依据需求和负责人简报，列出适合首版的页面、功能和交互，简洁具体。",
            "用户需求：{0}\n需求简报：{1}\n现有应用规格：{2}".format(
                prompt, brief, existing
            ),
            profile_id,
        )
    if agent_key == "bob":
        return complete_text(
            "你是 Bob，应用架构师。给出演示应用的信息架构、界面区块和安全交互建议；不设计真实外部服务。",
            "用户需求：{0}\n产品范围：{1}\n现有应用规格：{2}".format(
                prompt, product_scope, existing
            ),
            profile_id,
        )
    return complete_generation(
        prompt,
        project_type,
        brief,
        product_scope,
        architecture,
        current_spec,
        profile_id,
    )


def _record_failure(db: Session, task_id: str, error_message: str, active_id=None):
    db.rollback()
    task = (
        db.query(Task)
        .options(joinedload(Task.activities), joinedload(Task.project))
        .filter(Task.id == task_id)
        .first()
    )
    if task is None:
        logger.error("Could not persist failure for missing task %s", task_id)
        return
    now = datetime.now(timezone.utc)
    task.status = "failed"
    task.error_message = error_message
    task.completed_at = now
    for activity in task.activities:
        if activity.id == active_id:
            activity.status = "failed"
            activity.detail = error_message
            activity.completed_at = now
        elif activity.status == "queued":
            activity.status = "failed"
            activity.detail = "因前序步骤失败，未执行。"
            activity.completed_at = now
    if task.project:
        task.project.status = (
            "published"
            if task.project.published_version_id
            else "ready" if task.project.app_spec else "failed"
        )
        task.project.messages.append(
            Message(
                id=str(uuid4()),
                role="system",
                content="本次构建失败：" + error_message,
            )
        )
    db.commit()


def run_task(task_id: str):
    db = SessionLocal()
    active_activity_id = None
    try:
        task = (
            db.query(Task)
            .options(
                joinedload(Task.activities),
                joinedload(Task.project),
                joinedload(Task.model_assignments),
            )
            .filter(Task.id == task_id)
            .first()
        )
        if task is None:
            logger.error("Cannot run missing task %s", task_id)
            return
        project = task.project
        if project is None:
            _record_failure(db, task_id, "找不到所属项目。")
            return

        task.status = "running"
        task.started_at = datetime.now(timezone.utc)
        task.error_message = None
        project.status = "building"
        db.commit()

        outputs = {}
        generation = None
        for activity in task.activities:
            profile_id = task.agent_models.get(activity.agent_key)
            if not profile_id:
                raise LLMConfigurationError(
                    "未为 {} 配置模型，请重新选择模型后重试。".format(
                        activity.agent_key
                    )
                )
            active_activity_id = activity.id
            activity.status = "running"
            activity.detail = WORKFLOW_STEPS[activity.sequence - 1][2]
            db.commit()

            result = _run_agent(
                activity.agent_key,
                profile_id,
                task.prompt,
                project.project_type,
                outputs.get("mike", ""),
                outputs.get("emma", ""),
                outputs.get("bob", ""),
                project.app_spec,
            )
            if activity.agent_key == "alex":
                generation = result
                result_text = result.summary
            else:
                result_text = result
                outputs[activity.agent_key] = result
            activity.status = "completed"
            activity.detail = result_text[:5000]
            activity.completed_at = datetime.now(timezone.utc)
            project.messages.append(
                Message(
                    id=str(uuid4()),
                    role="agent",
                    agent_key=activity.agent_key,
                    content=result_text[:5000],
                )
            )
            db.commit()

        if generation is None:
            raise LLMProviderError("生成流程未返回有效应用结果。")

        previous = (
            db.query(Version)
            .filter(Version.project_id == project.id)
            .order_by(Version.version_number.desc())
            .first()
        )
        version = Version(
            id=str(uuid4()),
            project_id=project.id,
            version_number=(previous.version_number + 1) if previous else 1,
            summary=generation.summary,
            app_spec=generation.app_spec.dict(),
        )
        db.add(version)
        db.flush()
        db.add(
            GeneratedFile(
                id=str(uuid4()),
                project_id=project.id,
                version_id=version.id,
                path="src/App.vue",
                content=generation.vue_source,
            )
        )
        project.app_spec = generation.app_spec.dict()
        project.preview_config = {"theme": generation.app_spec.theme.dict()}
        project.status = "published" if project.published_version_id else "ready"
        task.status = "completed"
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
    except LLMConfigurationError as error:
        logger.info("Task %s cannot run: %s", task_id, error)
        _record_failure(db, task_id, str(error), active_activity_id)
    except LLMProviderError as error:
        logger.warning("Task %s failed: %s", task_id, error)
        _record_failure(db, task_id, str(error), active_activity_id)
    except Exception:
        logger.exception("Unexpected error while running task %s", task_id)
        _record_failure(
            db,
            task_id,
            "构建过程中发生意外错误，请查看后端日志后重试。",
            active_activity_id,
        )
    finally:
        db.close()
