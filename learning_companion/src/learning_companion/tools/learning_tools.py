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

@log
@tool("create_learning_goal")
async def create_learning_goal(
        title: Annotated[str, Field(description="学习目标名称，必填，最多200个字符", min_length=1, max_length=200)],
        runtime: ToolRuntime,
        description: Annotated[str|None, Field(description="学习目标描述，可选")] = None,
        target_date:Annotated[date|None, Field(description="计划完成日期，格式为 YYYY-MM-DD，可选")] = None
) -> str:
    """
工具职责：
    为当前用户创建一个学习目标。

适用场景：
    用户明确要求创建、设定或添加学习目标时调用。

调用约束：
    1. 必须从用户表达中提取明确的目标名称。
    2. 用户没有提供目标名称时，先询问用户，不得自行编造。
    3. 用户只是咨询、讨论或请求推荐学习目标时，不得调用。
    4. 不得自行编造用户没有提供的完成日期。

执行行为：
    根据用户提供的信息创建学习目标，并关联当前用户身份。

返回结果：
    创建成功时返回学习目标信息。
    业务校验失败时返回错误信息。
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

@log
@tool("list_learning_goals")
async def list_learning_goals(runtime: ToolRuntime) -> str:
    """
    工具职责：
        查询当前用户的全部学习目标。

    适用场景：
        用户明确要求查看、查询或列出自己的学习目标时调用；
        需要确定学习目标 UUID 时，也可以调用。

    调用约束：
        1. 只能查询当前用户自己的学习目标。
        2. 不得为了回答普通学习建议而调用。
        3. 不得将其他用户的学习目标用于当前用户。

    执行行为：
        查询当前用户的学习目标列表，按照业务服务定义的规则返回结果。

    返回结果：
        success=true 表示查询成功。
        data 为学习目标列表。
        data 为空列表表示当前用户没有学习目标。
        success=false 表示查询执行失败。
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

@log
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
    工具职责：
        修改当前用户指定的学习目标。

    适用场景：
        用户明确要求修改、更新某个学习目标时调用。

    调用约束：
        1. 必须明确知道目标 UUID。
        2. 如果无法确定目标 UUID，先查询学习目标列表。
        3. 存在多个相同或相似目标且无法唯一确定时，必须询问用户。
        4. 只传递用户明确要求修改的字段，不得擅自修改其他字段。
        5. 不得自行编造目标名称、描述或完成日期。
        6. status 只能是 active、completed、paused。
        7. 只有用户明确表达状态变更意图时，才能修改 status。
        8. 不允许修改其他用户的学习目标。

    执行行为：
        根据 goal_id 和当前用户身份定位学习目标，
        仅更新传入的字段。

    返回结果：
        更新成功时返回更新后的学习目标信息。
        目标不存在或不属于当前用户时返回错误信息。
        执行异常时返回错误信息。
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


@log
@tool("prepare_learning_plan")
async def prepare_learning_plan(
        runtime: ToolRuntime,
        goal_id:Annotated[UUID, Field(description="该学习计划所属的学习目标 UUID")],
        title:Annotated[str, Field(description="学习计划名称", min_length=1, max_length=200)],
        stages:Annotated[list[LearningPlanStageInput], Field(description="学习计划阶段列表，必须按学习顺序排列，stage_order从1开始连续递增", min_length=1, max_length=20)],
        description: Annotated[str|None, Field(description="学习计划描述，可选")] = None
) -> Command:
    """
    工具职责：
        根据指定学习目标准备学习计划草案。

    适用场景：
        用户明确要求制定、生成或创建学习计划，
        且已经确定对应学习目标时调用。

    调用约束：
        1. 必须提供明确的学习目标 UUID。
        2. 不得为不存在或不属于当前用户的目标准备计划。
        3. 阶段必须按照学习顺序排列，stage_order 从 1 开始连续递增。
        4. 每个阶段必须包含阶段名称、学习内容、预期成果和阶段顺序。
        5. 不得将推测的学习时间、学习频率或完成日期描述为用户已确认的条件。

    执行行为：
        校验学习目标归属和计划数据。
        生成学习计划草案，并保存到当前 LangGraph State 的
        pending_learning_plan 中。
        不会创建数据库记录。

    返回结果：
        成功时返回完整草案，并等待用户确认。
        业务校验失败时返回错误信息。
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

@log
@tool("cancel_pending_learning_plan")
async def cancel_pending_learning_plan(runtime: ToolRuntime) -> Command:
    """
    工具职责：
        取消当前等待用户确认的学习计划草案。

    适用场景：
        用户明确要求取消或放弃当前待确认的学习计划草案时调用。

    调用约束：
        1. 不得因为用户查询其他信息而主动取消草案。
        2. 不得将取消草案理解为删除已经创建的学习计划。
        3. 当前没有待确认草案时，不需要重复执行取消操作。

    执行行为：
        将当前 LangGraph State 中的 pending_learning_plan 置为 None。
        不访问业务数据库，不删除已创建的学习计划。

    返回结果：
        返回取消结果；没有待确认草案时返回相应提示。
    """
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

@log
@tool("confirm_create_learning_plan")
async def confirm_create_learning_plan(runtime: ToolRuntime) -> Command|str:
    """
    工具职责：
        将当前待确认的学习计划草案正式创建为学习计划。

    适用场景：
        用户针对当前待确认的学习计划草案明确表示确认创建时调用。

    调用约束：
        1. 必须检查用户当前消息是否明确确认。
        2. 用户当前消息不是明确确认时，不得执行创建。
        3. 必须使用 LangGraph State 中保存的原始草案。
        4. 不接受模型重新传入或重新生成的计划内容。
        5. 当前没有待确认草案时不得创建。
        6. 不得根据历史消息或模糊表达推断用户已经确认。

    执行行为：
        从 State 读取待确认草案，调用业务服务正式创建学习计划。
        创建成功后清除 pending_learning_plan。
        正式创建前由业务服务再次校验学习目标归属和阶段数据。

    返回结果：
        创建成功时返回已创建的学习计划及阶段信息。
        确认条件不满足或草案不存在时返回错误信息。
        业务服务执行异常时由上层异常处理机制处理。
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

@log
@tool("create_user_memory")
async def create_user_memory(
        runtime: ToolRuntime,
        memory_type:Annotated[str, Field(description="记忆类型，例如 profile、preference、learning_style、decision", min_length=1, max_length=32)],
        memory_key:Annotated[str, Field(description="记忆业务键，同一用户同一类型必须唯一", min_length=1, max_length=128)],
        memory_content:Annotated[dict[str, Any], Field(description="记忆正文，必须是非空JSON对象")],
        importance:Annotated[int, Field(description="记忆重要程度，1:最低，5:最高", ge=1, le=5)] = 3
) -> str:
    """
    工具职责：
        保存当前用户明确要求记住的信息。

    适用场景：
        用户明确要求记住、保存或以后持续使用某项信息时调用。

    调用约束：
        1. 用户只是陈述个人信息、表达观点或进行普通讨论时，不得调用。
        2. 不得将模型推断、猜测或未经用户确认的信息保存为用户事实。
        3. 必须明确 memory_type、memory_key 和 memory_content。
        4. memory_content 必须是结构清晰的非空 JSON 对象。
        5. 不得自行编造记忆内容。
        6. 同一用户、同一记忆类型和同一业务键不得重复创建或覆盖已有记忆。
        7. importance 必须在 1 到 5 之间。

    执行行为：
        创建当前用户的长期记忆。
        记忆来源标记为 explicit，来源会话由运行时上下文提供。
        同时创建记忆的第一个版本，并写入对应的 Outbox 事件。

    返回结果：
        创建成功时返回记忆信息。
        创建失败时返回错误信息。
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

@log
@tool("get_user_memory")
async def get_user_memory(
        runtime:ToolRuntime,
        memory_type:Annotated[str, Field(description="记忆类型", min_length=1, max_length=32)],
        memory_key:Annotated[str, Field(description="记忆业务键", min_length=1, max_length=128)],
) -> str:
    """
    工具职责：
        查询当前用户指定业务键对应的有效长期记忆。

    适用场景：
        用户明确询问已保存的信息，
        或当前任务确实需要使用某项长期记忆时调用。

    调用约束：
        1. 必须明确 memory_type 和 memory_key。
        2. 只能查询当前用户自己的记忆。
        3. 不得为了普通问题无条件查询记忆。
        4. 查询不到时不得根据 memory_key 或历史对话自行编造记忆内容。

    执行行为：
        根据当前用户身份、记忆类型和业务键查询记忆。
        仅返回 active 且未过期的记忆及其当前版本。
        已归档、删除或过期的记忆不会作为有效记忆返回。

    返回结果：
        success=true、found=true 表示成功找到记忆。
        success=true、found=false 表示没有找到有效记忆。
        success=false 表示查询执行失败。
        未找到记忆时，data 字段可能不会出现在返回 JSON 中。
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
