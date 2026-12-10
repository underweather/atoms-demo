from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True)
    name = Column(String(120), nullable=False)
    project_type = Column(String(32), nullable=False, default="website")
    status = Column(String(24), nullable=False, default="draft")
    preview_config = Column(JSON, nullable=True)
    app_spec = Column(JSON, nullable=True)
    published_version_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    messages = relationship(
        "Message",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )
    tasks = relationship(
        "Task",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="Task.created_at",
    )
    versions = relationship(
        "Version",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="Version.version_number",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False)
    role = Column(String(16), nullable=False)
    agent_key = Column(String(32), nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project", back_populates="messages")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    prompt = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="queued")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project", back_populates="tasks")
    activities = relationship(
        "Activity",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Activity.sequence",
    )
    model_assignments = relationship(
        "TaskModelAssignment",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskModelAssignment.agent_key",
    )

    @property
    def agent_models(self):
        return {
            assignment.agent_key: assignment.profile_id
            for assignment in self.model_assignments
        }


class Activity(Base):
    __tablename__ = "activities"

    id = Column(String(36), primary_key=True)
    task_id = Column(String(36), ForeignKey("tasks.id"), nullable=False, index=True)
    agent_key = Column(String(32), nullable=False)
    title = Column(String(120), nullable=False)
    detail = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default="queued")
    sequence = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("Task", back_populates="activities")


class TaskModelAssignment(Base):
    __tablename__ = "task_model_assignments"
    __table_args__ = (
        UniqueConstraint("task_id", "agent_key", name="uq_task_agent_model"),
    )

    id = Column(String(36), primary_key=True)
    task_id = Column(String(36), ForeignKey("tasks.id"), nullable=False, index=True)
    agent_key = Column(String(32), nullable=False)
    profile_id = Column(String(64), nullable=False)

    task = relationship("Task", back_populates="model_assignments")


class Version(Base):
    __tablename__ = "versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_project_version"),
    )

    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    summary = Column(Text, nullable=False)
    app_spec = Column(JSON, nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    project = relationship("Project", back_populates="versions")
    files = relationship(
        "GeneratedFile",
        back_populates="version",
        cascade="all, delete-orphan",
        order_by="GeneratedFile.path",
    )


class GeneratedFile(Base):
    __tablename__ = "generated_files"

    id = Column(String(36), primary_key=True)
    project_id = Column(String(36), ForeignKey("projects.id"), nullable=False, index=True)
    version_id = Column(String(36), ForeignKey("versions.id"), nullable=False, index=True)
    path = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)

    version = relationship("Version", back_populates="files")
