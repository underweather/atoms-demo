from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, constr, root_validator, validator


class StrictModel(BaseModel):
    class Config:
        extra = "forbid"


AgentKey = Literal["mike", "emma", "bob", "alex"]


class ModelProfileRead(BaseModel):
    id: str
    name: str
    provider: str


class AgentModelSelection(BaseModel):
    agent_models: Dict[AgentKey, constr(min_length=1, max_length=64)]

    @validator("agent_models")
    def require_all_agents(cls, agent_models):
        required = {"mike", "emma", "bob", "alex"}
        if set(agent_models) != required:
            raise ValueError("必须为 Mike、Emma、Bob 和 Alex 分别选择模型")
        return agent_models

    class Config:
        extra = "forbid"


class AppTheme(StrictModel):
    primary_color: constr(regex=r"^#[0-9a-fA-F]{6}$") = "#7567e8"


class AppItem(StrictModel):
    title: constr(min_length=1, max_length=100)
    description: Optional[constr(max_length=400)] = None
    value: Optional[constr(max_length=80)] = None
    label: Optional[constr(max_length=80)] = None


class AppField(StrictModel):
    name: constr(regex=r"^[a-zA-Z][a-zA-Z0-9_]{0,39}$")
    label: constr(min_length=1, max_length=80)
    field_type: Literal["text", "email", "select"] = "text"
    placeholder: Optional[constr(max_length=120)] = None
    options: List[constr(min_length=1, max_length=80)] = Field(default_factory=list, max_items=12)

    @root_validator
    def select_has_options(cls, values):
        if values.get("field_type") == "select" and not values.get("options"):
            raise ValueError("下拉选择字段必须提供选项")
        return values


class AppTab(StrictModel):
    title: constr(min_length=1, max_length=80)
    content: constr(min_length=1, max_length=500)


class AppSection(StrictModel):
    kind: Literal["hero", "metrics", "cards", "table", "form", "tabs", "callout"]
    title: constr(min_length=1, max_length=120)
    description: Optional[constr(max_length=500)] = None
    items: List[AppItem] = Field(default_factory=list, max_items=12)
    columns: List[constr(min_length=1, max_length=80)] = Field(default_factory=list, max_items=8)
    rows: List[List[constr(max_length=160)]] = Field(default_factory=list, max_items=20)
    fields: List[AppField] = Field(default_factory=list, max_items=12)
    tabs: List[AppTab] = Field(default_factory=list, max_items=8)

    @root_validator
    def validate_component_data(cls, values):
        kind = values.get("kind")
        if kind in ("metrics", "cards") and not values.get("items"):
            raise ValueError("指标和卡片区块必须提供展示项")
        if kind == "table":
            columns = values.get("columns") or []
            rows = values.get("rows") or []
            if not columns:
                raise ValueError("表格区块必须提供列")
            if any(len(row) != len(columns) for row in rows):
                raise ValueError("表格每行的数据数量必须与列数一致")
        if kind == "form" and not values.get("fields"):
            raise ValueError("表单区块必须提供字段")
        if kind == "tabs" and not values.get("tabs"):
            raise ValueError("标签页区块必须提供标签")
        return values


class AppSpec(StrictModel):
    title: constr(min_length=1, max_length=120)
    description: constr(min_length=1, max_length=500)
    navigation: List[constr(min_length=1, max_length=60)] = Field(min_items=1, max_items=8)
    theme: AppTheme = Field(default_factory=AppTheme)
    sections: List[AppSection] = Field(min_items=1, max_items=10)

    @validator("sections")
    def require_useful_content(cls, sections):
        if not any(section.kind in ("hero", "cards", "metrics", "table", "form") for section in sections):
            raise ValueError("应用至少需要一个可展示内容或交互的区块")
        return sections


class GeneratedOutput(StrictModel):
    summary: constr(min_length=1, max_length=1000)
    app_spec: AppSpec
    vue_source: constr(min_length=40, max_length=50000)


class ActivityRead(BaseModel):
    id: str
    agent_key: str
    title: str
    detail: Optional[str] = None
    status: str
    sequence: int
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        orm_mode = True


class TaskRead(BaseModel):
    id: str
    project_id: str
    prompt: str
    status: str
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    agent_models: Dict[str, str] = Field(default_factory=dict)
    activities: List[ActivityRead] = Field(default_factory=list)

    class Config:
        orm_mode = True


class VersionRead(BaseModel):
    id: str
    project_id: str
    version_number: int
    summary: str
    app_spec: dict
    published_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        orm_mode = True


class GeneratedFileRead(BaseModel):
    id: str
    version_id: str
    path: str
    content: str
    created_at: datetime

    class Config:
        orm_mode = True


class PublicAppRead(BaseModel):
    project_id: str
    project_name: str
    version_id: str
    version_number: int
    app_spec: AppSpec
    preview_state: dict = Field(default_factory=dict)
