from typing import cast

from langchain_core.messages import ToolMessage
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command

from learning_companion.agent.context import ToolContext


def get_runtime_context(runtime: ToolRuntime) -> ToolContext:
    """获取可信运行时上下文"""
    return cast(ToolContext, runtime.context)


def build_state_command(runtime: ToolRuntime, state_update: dict, response: str,) -> Command:
    """
    更新 LangGraph State，并返回当前工具调用对应的 ToolMessage。
    ToolMessage 必须携带当前 tool_call_id。
    """
    return Command(
        update={
            **state_update,
            "messages": [
                ToolMessage(
                    content=response,
                    tool_call_id=runtime.tool_call_id,
                )
            ]
        }
    )


def is_explicit_plan_confirmation(user_message: str) -> bool:
    """
    严格校验用户当前消息是否为明确确认。
    不根据模型判断、历史消息或模糊表达推断用户已经授权。
    """
    confirmation_phrases = {
        "确认",
        "确认创建",
        "确认保存",
        "确认执行",
        "同意",
        "同意创建",
        "按这个方案创建",
        "就按这个计划创建",
    }
    return user_message.strip() in confirmation_phrases
