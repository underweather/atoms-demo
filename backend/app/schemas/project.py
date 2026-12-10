from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, constr, validator


class ProjectCreate(BaseModel):
    name: Optional[constr(strip_whitespace=True, min_length=1, max_length=120)] = None
    project_type: Literal[
        "website", "saas", "dashboard", "internal_tool", "other"
    ] = "website"
    prompt: constr(strip_whitespace=True, min_length=10, max_length=3000)


class MessageRead(BaseModel):
    id: str
    role: str
    agent_key: Optional[str] = None
    content: str
    created_at: datetime

    class Config:
        orm_mode = True


class ProjectRead(BaseModel):
    id: str
    name: str
    project_type: str
    status: str
    preview_config: Optional[dict] = None
    app_spec: Optional[dict] = None
    published_version_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[MessageRead] = []

    class Config:
        orm_mode = True


class MessageCreate(BaseModel):
    content: constr(strip_whitespace=True, min_length=1, max_length=3000)
    agent_models: Dict[
        Literal["mike", "emma", "bob", "alex"],
        constr(min_length=1, max_length=64),
    ]

    @validator("agent_models")
    def require_all_agents(cls, agent_models):
        if set(agent_models) != {"mike", "emma", "bob", "alex"}:
            raise ValueError("必须为 Mike、Emma、Bob 和 Alex 分别选择模型")
        return agent_models
