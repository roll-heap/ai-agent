from typing import Generic, TypeVar, Any
from pydantic import Field, BaseModel
from uuid import UUID
from datetime import date, datetime

T = TypeVar("T")

class ToolResponse(BaseModel, Generic[T]):
    success:bool
    found:bool = True
    data: T | None = None
    error:str | None=None

class LearningGoalData(BaseModel):
    id:UUID
    title:str
    description: str | None = None
    target_date: date | None = None
    status:str


class LearningPlanStageInput(BaseModel):
    """学习计划阶段输入"""
    stage_name: str = Field(description="阶段名称", min_length=1, max_length=200,)
    learning_content: str = Field(description="本阶段具体学习内容", min_length=1,)
    expected_outcome: str = Field(description="本阶段预期达到的学习成果", min_length=1,)
    stage_order: int = Field(description="阶段顺序，从1开始连续递增", ge=1,)


class LearningPlanStageData(BaseModel):
    stage_name: str
    learning_content: str
    expected_outcome: str
    stage_order: int


class LearningPlanDraftData(BaseModel):
    goal_id: UUID
    goal_title: str
    title: str
    description: str | None = None
    stages: list[LearningPlanStageData]


class LearningPlanData(BaseModel):
    id: UUID
    goal_id: UUID
    title: str
    description: str | None = None
    stages: list[LearningPlanStageData]

class UserMemoryData(BaseModel):
    id:UUID
    memory_type:str
    memory_key:str
    memory_content:dict[str, Any]
    version:int
    importance:int
    expires_at:datetime|None=None
