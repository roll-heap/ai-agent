import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from learn_partner.agent.graph import build_tutor_graph
from learn_partner.api.dependencies import (
    get_conversation_service,
    get_conversation_summary_service,
)
from learn_partner.api.routes.chat import chat_route
from learn_partner.tools.handlers.learning_plan_handlers import is_explicit_plan_confirmation


@pytest.mark.parametrize("case", ["interrupted", "partial", "invalid"])
async def test_interrupted_tool_call_is_closed_only_in_model_input(case):
    received = []

    def respond(messages):
        received.extend(messages)
        return AIMessage(content="收到")

    def search_tools(query: str) -> str:
        """历史调用不得重新执行。"""
        pytest.fail("重放了历史工具调用")

    model = SimpleNamespace(bind_tools=lambda *args, **kwargs: RunnableLambda(respond))
    graph = build_tutor_graph(model, InMemorySaver(), [search_tools])
    config = {"configurable": {"thread_id": str(uuid4())}}
    draft = {"title": "学习计划"}
    calls = [{"id": "missing", "name": "search_tools", "args": {"query": "计划"}}]
    if case == "partial":
        calls.insert(0, {"id": "done", "name": "search_tools", "args": {"query": "目标"}})
    history = [AIMessage(content="", tool_calls=calls)]
    if case == "invalid":
        history = [AIMessage(content="", invalid_tool_calls=[
            {"id": "missing", "name": "search_tools", "args": "{", "error": "invalid JSON"}
        ])]
    if case == "partial":
        history.append(ToolMessage(content="已返回", tool_call_id="done"))
    await graph.aupdate_state(
        config, {"messages": history, "pending_learning_plan": draft}, as_node="agent"
    )
    user_message = HumanMessage(content="确认创建学习计划")
    result = await graph.ainvoke({"messages": [user_message]}, config=config)

    assert received[1:-2] == history
    assert received[-1] == user_message
    interrupted = received[-2]
    assert isinstance(interrupted, ToolMessage)
    assert interrupted.tool_call_id == "missing"
    assert interrupted.status == "error"
    assert json.loads(interrupted.content)["success"] is False
    assert result["pending_learning_plan"] == draft
    assert (await graph.aget_state(config)).values["messages"][:-1] == [*history, user_message]


@pytest.mark.parametrize(("message", "expected"), [
    ("确认创建学习计划", True),
    ("确认创建", True),
    ("不确认创建学习计划", False),
    ("确认创建学习计划吗？", False),
])
def test_plan_confirmation_requires_explicit_message(message, expected):
    assert is_explicit_plan_confirmation(message) is expected


async def test_chat_handles_model_gateway_failure():
    def gateway(request):
        return httpx.Response(502, text="private gateway details")

    transaction_errors = []

    @asynccontextmanager
    async def transaction():
        try:
            yield
        except HTTPException as exc:
            transaction_errors.append(exc.status_code)
            raise

    @asynccontextmanager
    async def session_factory():
        yield SimpleNamespace(begin=transaction)

    app = FastAPI()
    app.include_router(chat_route, prefix="/api")
    app.state.session_factory = session_factory
    conversation = SimpleNamespace(id=uuid4(), thread_id=uuid4(), status="active")
    service = SimpleNamespace(get_conversation=AsyncMock(return_value=conversation))
    app.dependency_overrides[get_conversation_service] = lambda: service
    app.dependency_overrides[get_conversation_summary_service] = lambda: None

    async with httpx.AsyncClient(transport=httpx.MockTransport(gateway)) as upstream:
        model = ChatOpenAI(
            model="test", api_key="test", use_responses_api=True, max_retries=0,
            http_async_client=upstream,
        )
        app.state.tutor_graph = build_tutor_graph(model, InMemorySaver(), [])
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/api/chat", json={
                "conversation_id": str(conversation.id), "user_id": "1001",
                "message": "确认创建学习计划",
            })

    assert response.status_code == 502
    assert transaction_errors == [502]
    assert response.json()["detail"]
    assert "private gateway details" not in response.text
