import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Any
from uuid import UUID

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from loguru import logger
from pydantic import Field

from learning_companion.infrastructure.logging_decorator import log
from learning_companion.services.learning.learning_service import LearningService
from learning_companion.services.memory.user_memory_service import UserMemoryService
from learning_companion.tools.model.learning_model import ToolResponse, LearningGoalData, LearningPlanStageInput, \
    LearningPlanData, LearningPlanStageData, UserMemoryData
from learning_companion.tools.utils.tool_utils import get_runtime_context, is_explicit_plan_confirmation, \
    build_state_command

LearningGoalStatus = Literal["active", "completed", "paused"]

@tool("create_learning_goal")
async def create_learning_goal(
        title: Annotated[str, Field(description="学习目标名称，必填，最多200个字符", min_length=1, max_length=200)],
        runtime: ToolRuntime,
        description: Annotated[str|None, Field(description="学习目标描述，可选")] = None,
        target_date:Annotated[date|None, Field(description="计划完成日期，格式为 YYYY-MM-DD，可选")] = None
) -> str:
    """
    为当前用户创建一个学习目标。只有用户明确要求创建、设定或添加学习目标时才调用。
    :param title:
    :param runtime:LangGraph 自动注入的运行时参数，不会进入模型看到的工具 Schema
    :param description:
    :param target_date:
    :return:
    """
    # 获取Graph注入的可信运行时上下文
    context = get_runtime_context(runtime=runtime)
    user_id = context["user_id"]
    session = context["session"]
    learning_service = LearningService(session=session)
    try:
        goal = await learning_service.create_learning_goal(
            user_id=user_id,
            title=title,
            description=description,
            target_date=target_date
        )
        return ToolResponse[LearningGoalData](
            success=True,
            data=LearningGoalData(
                id=goal.id,
                title=goal.title,
                description=goal.description,
                target_date=goal.target_date,
                status=goal.status
            )
        ).model_dump_json(exclude_none=True)
    except ValueError as e:
        # exclude_none序列化时是否排除None值到json中
        return ToolResponse[LearningGoalData](success=False, error=str(e)).model_dump_json(exclude_none=True)


@tool("list_learning_goals")
async def list_learning_goals(runtime: ToolRuntime) -> str:
    """
    查询当前用户的全部学习目标，当用户明确询问、查看或列出自己的学习目标时调用
    :param runtime:
    :return:
    """
    # runtime.context 是 LangGraph 运行时注入的上下文，身份来源仍然是 Chat API 的可信身份依赖
    context = get_runtime_context(runtime=runtime)
    user_id = context["user_id"]
    session = context["session"]
    learn_service = LearningService(session)
    try:
        goals = await learn_service.query_list_by_user_id(user_id=user_id)

        data = [LearningGoalData(
                    id=goal.id,
                    title=goal.title,
                    description=goal.description,
                    target_date=goal.target_date,
                    status=goal.status
                ) for goal in goals]
        return ToolResponse[list[LearningGoalData]](success=True, data=data, found=True).model_dump_json(exclude_none=True)
    except Exception as e:
        # exclude_none序列化时是否排除None值到json中
        return ToolResponse[list[LearningGoalData]](success=False, error=str(e), found=False).model_dump_json(exclude_none=True)

@tool("update_learning_goal")
async def update_learning_goal(
    runtime: ToolRuntime,
    goal_id: Annotated[UUID, Field(description="需要修改的学习目标 UUID"),],
    title: Annotated[str | None, Field(description="新的学习目标名称，最多200个字符；不修改时不传"),] = None,
    description: Annotated[str | None, Field(description="新的学习目标描述；不修改时不传，传空字符串可清空描述"),] = None,
    target_date: Annotated[date | None, Field(description="新的计划完成日期，格式 YYYY-MM-DD；不修改时不传"),] = None,
    status: Annotated[LearningGoalStatus | None, Field(description="目标状态：active=进行中，completed=已完成，paused=已暂停；不修改时不传"),] = None,
) -> str:
    """
    更新当前用户指定的学习目标。
    必须获得明确的目标 UUID 和用户希望修改的字段。
    不允许修改其他用户的学习目标。
    """
    logger.info(f"调用update_learning_goal，开始修改学习计划："
                f"goal_id={goal_id},title={title},description={description},target_date={target_date},status={status}")
    context = get_runtime_context(runtime=runtime)
    user_id = context["user_id"]
    session = context["session"]
    learning_service = LearningService(session=session)

    try:
        goal = await learning_service.update_learning_goal(
            goal_id=goal_id,
            user_id=user_id,
            title=title,
            description=description,
            target_date=target_date,
            status=status,
        )
        logger.info(f"调用update_learning_goal，修改学习计划：goal_id={goal_id},goal是否存在：{goal is not None}")

        if goal is not None:
            return ToolResponse[LearningGoalData](
                success=True,
                data=LearningGoalData(
                    id=goal.id,
                    title=goal.title,
                    description=goal.description,
                    target_date=goal.target_date,
                    status=goal.status,
                ),
            ).model_dump_json(exclude_none=True)
        else:
            logger.info("调用update_learning_goal，修改学习计划时未找到对应的学习计划")
            return ToolResponse[LearningGoalData](success=False, error="未找到对应的学习计划").model_dump_json(exclude_none=True)
    except ValueError as e:
        logger.exception("调用update_learning_goal，修改学习计划时报ValueError错")
        return ToolResponse[LearningGoalData](success=False, error=str(e),).model_dump_json(exclude_none=True)
    except Exception as ex:
        logger.exception("调用update_learning_goal，修改学习计划时报Exception错")
        return ToolResponse[LearningGoalData](success=False, error=f"更新学习目标时发生异常{str(ex)}",).model_dump_json(exclude_none=True)


@tool("prepare_learning_plan")
async def prepare_learning_plan(
        runtime: ToolRuntime,
        goal_id:Annotated[UUID, Field(description="该学习计划所属的学习目标 UUID")],
        title:Annotated[str, Field(description="学习计划名称", min_length=1, max_length=200)],
        stages:Annotated[list[LearningPlanStageInput], Field(description="学习计划阶段列表，必须按学习顺序排列，stage_order从1开始连续递增", min_length=1, max_length=20)],
        description: Annotated[str|None, Field(description="学习计划描述，可选")] = None
) -> Command:
    """
    根据用户的学习目标准备学习计划草案。只查询和校验数据，不写入数据库。草案保存到 LangGraph State，等待用户确认。
    :param runtime:
    :param goal_id:
    :param title:
    :param stages:
    :param description:
    :return:
    """
    logger.info(f"[prepare_learning_plan] 开始执行学习计划草案:goal_id={goal_id},title={title},stages={stages},description={description}")
    context = get_runtime_context(runtime=runtime)
    learning_service = LearningService(session=context["session"])
    stage_data = [stage.model_dump() for stage in stages]

    try:
        draft = await learning_service.prepare_learning_plan(
            goal_id=goal_id,
            user_id=context["user_id"],
            title=title,
            description=description,
            stages=stage_data
        )
    except ValueError as exec:
        logger.exception(f"[prepare_learning_plan] 执行学习计划草案异常:{str(exec)}")
        return build_state_command(
            runtime=runtime, state_update={},
            response=ToolResponse(success=False, error=str(exec)).model_dump_json(exclude_none=True)
        )

    draft_json = json.dumps(draft, ensure_ascii=False)
    logger.info(f"[prepare_learning_plan] 执行学习计划草案:{draft_json}")
    response = (
        "学习计划草案已生成，尚未写入数据库。\n"
        "请向用户展示以下草案，并等待用户明确确认。\n"
        "用户确认之前，不得调用正式创建逻辑。\n\n"
        f"{draft_json}"
    )
    return build_state_command(
        runtime=runtime,
        state_update={
            "pending_learning_plan": draft,
        },
        response=response,
    )

@tool(
    "cancel_pending_learning_plan",
    description="取消当前等待用户确认的学习计划草案，不会删除已经创建的学习计划。"
)
async def cancel_pending_learning_plan(runtime: ToolRuntime) -> Command:
    draft = runtime.state.get("pending_learning_plan")
    logger.info(f"执行取消学习计划的草案：草案内容：{json.dumps(draft, ensure_ascii=False)}")
    if draft is None:
        message = "当前没有待确认的学习计划，请先生成计划草案。"
    else:
        message = "已取消当前待确认的学习计划。"
    return Command(
        update={
            "pending_learning_plan":None,
            "messages":[
                ToolMessage(content=message, tool_call_id=runtime.tool_call_id)
            ]
        }
    )


@tool("confirm_create_learning_plan")
async def confirm_create_learning_plan(runtime: ToolRuntime) -> Command|str:
    """
    用户明确确认学习计划草案后，正式创建学习计划。
    不接受模型重新传入计划内容。
    始终使用 State 中保存的原始草案。
    """
    context = get_runtime_context(runtime)
    user_message = context.get("user_message", "")
    if not is_explicit_plan_confirmation(user_message):
        return ToolResponse(success=False, error="当前消息不是明确的计划创建确认，请等待用户明确确认。",).model_dump_json(exclude_none=True)
    # 从 LangGraph State 获取之前准备的草案
    pending_plan = runtime.state.get("pending_learning_plan")
    if not pending_plan:
        return ToolResponse(success=False, error="当前没有等待确认的学习计划草案，请先生成计划草案。",).model_dump_json(exclude_none=True)
    learning_service = LearningService(session=context["session"],)
    # 正式创建前，Service 会再次校验目标归属和阶段数据
    plan, stages = await learning_service.create_learning_plan(
        goal_id=UUID(pending_plan["goal_id"]),
        user_id=context["user_id"],
        title=pending_plan["title"],
        description=pending_plan.get("description"),
        stages=pending_plan["stages"],
    )
    result = LearningPlanData(
        id=plan.id,
        goal_id=plan.goal_id,
        title=plan.title,
        description=plan.description,
        stages=[LearningPlanStageData(
                stage_name=stage.stage_name,
                learning_content=stage.learning_content,
                expected_outcome=stage.expected_outcome,
                stage_order=stage.stage_order,
            ) for stage in stages]
    )
    response = ToolResponse[LearningPlanData](success=True, data=result,).model_dump_json(exclude_none=True)
    # 创建成功后清除待确认草案，防止重复确认创建
    return build_state_command(
        runtime=runtime,
        state_update={
            "pending_learning_plan": None,
        },
        response=response,
    )

@tool("create_user_memory")
async def create_user_memory(
        runtime: ToolRuntime,
        memory_type:Annotated[str, Field(description="记忆类型，例如 profile、preference、learning_style、decision", min_length=1, max_length=32)],
        memory_key:Annotated[str, Field(description="记忆业务键，同一用户同一类型必须唯一", min_length=1, max_length=128)],
        memory_content:Annotated[dict[str, Any], Field(description="记忆正文，必须是非空JSON对象")],
        importance:Annotated[int, Field(description="记忆重要程度，1:最低，5:最高", ge=1, le=5)] = 3
) -> str:
    """
    保存用户明确要求记住的信息
    只有用户明确要求记住、保存或以后持续使用某项信息时才能调用，不允许将模型推断或普通对话内容自动保存为用户事实
    """
    context = get_runtime_context(runtime)
    memory_service = UserMemoryService(session=context["session"])
    conversation_id = context["conversation_id"]
    user_id = context["user_id"]
    logger.info("创建记忆,user_id:{}, conversation_id:{}, memory_type:{}, memory_key:{}, importance:{}", user_id, conversation_id, memory_type, memory_key, importance)
    try:
        memory, version = await memory_service.create_memory(
            user_id=user_id,
            memory_type=memory_type,
            memory_key=memory_key,
            memory_content=memory_content,
            source_type="explicit",
            confidence=Decimal("1.0"),
            evidence=[],
            source_conversation_id=conversation_id,
            importance=importance
        )
        data = UserMemoryData(
            id=memory.id,
            memory_type=memory.memory_type,
            memory_key=memory.memory_key,
            memory_content=version.memory_content,
            version=version.version,
            importance=memory.importance,
            expires_at=memory.expires_at
        )
        return ToolResponse[UserMemoryData](success=True, data=data).model_dump_json(exclude_none=True)
    except Exception as e:
        logger.exception("创建记忆异常,user_id:{}, conversation_id:{}, memory_type:{}, memory_key:{}, importance:{}", user_id, conversation_id,memory_type, memory_key, importance)
        return ToolResponse[UserMemoryData](success=False, error="创建用户记忆时发生异常:" + str(e)).model_dump_json(exclude_none=True)

@tool("get_user_memory")
@log
async def get_user_memory(
        runtime:ToolRuntime,
        memory_type:Annotated[str, Field(description="记忆类型", min_length=1, max_length=32)],
        memory_key:Annotated[str, Field(description="记忆业务键", min_length=1, max_length=128)],
) -> str:
    """
    根据记忆类型和业务键查询当前用户的有效记忆。
    """
    context = get_runtime_context(runtime)
    user_id = context["user_id"]
    conversation_id = context["conversation_id"]
    logger.info("查询记忆,user_id:{}, conversation_id:{}, memory_type:{}, memory_key:{}", user_id,conversation_id, memory_type, memory_key)
    memory_service = UserMemoryService(session=context["session"])
    try:
        result = await memory_service.get_memory_by_business_key(user_id, memory_type, memory_key)
        if result is None:
            return ToolResponse[UserMemoryData](success=True, data=None, found=False).model_dump_json(exclude_none=True)
        memory, version = result
        data = UserMemoryData(
            id=memory.id,
            memory_type=memory.memory_type,
            memory_key=memory.memory_key,
            memory_content=version.memory_content,
            version=version.version,
            importance=memory.importance,
            expires_at=memory.expires_at,
        )
        return ToolResponse[UserMemoryData](success=True, data=data, found=True).model_dump_json(exclude_none=True)
    except Exception as e:
        logger.exception("查询记忆异常,user_id:{}, conversation_id:{}, memory_type:{}, memory_key:{}", user_id, conversation_id, memory_type, memory_key)
        return ToolResponse[UserMemoryData](success=False, error="查询记忆异常" + str(e), found=False).model_dump_json(exclude_none=True)
