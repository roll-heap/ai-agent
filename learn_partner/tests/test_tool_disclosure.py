import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from learn_partner.tools.dispatch.tool_dispatcher import ToolDispatcher
from learn_partner.tools.execution.exceptions import (
    ToolNotDisclosedError,
    ToolVersionMismatchError,
)
from learn_partner.tools.search.tool_search import ToolExecutionSession, ToolSearch


def test_discovery_invalidates_previous_detail_disclosure():
    tool_id = uuid4()
    session = ToolExecutionSession()

    session.discover(tool_id, 1)
    session.disclose_detail(tool_id, 1)

    assert session.get_discovered_version(tool_id) == 1
    assert session.get_detailed_version(tool_id) == 1

    # 新一轮搜索可能发现了新版本；旧详情必须失效。
    session.discover(tool_id, 2)

    assert session.get_discovered_version(tool_id) == 2
    assert session.get_detailed_version(tool_id) is None


def test_dispatch_requires_detail_disclosure():
    async def scenario():
        tool_definition = SimpleNamespace(
            id=uuid4(),
            name="sample_tool",
            status="active",
            version=1,
            required_permissions=[],
        )
        catalog = SimpleNamespace(get_by_name=AsyncMock(return_value=tool_definition))
        executor = SimpleNamespace(execute=AsyncMock())
        dispatcher = ToolDispatcher(executor)
        session = ToolExecutionSession()
        session.discover(tool_definition.id, tool_definition.version)

        with pytest.raises(ToolNotDisclosedError):
            await dispatcher.dispatch(
                tool_name=tool_definition.name,
                arguments={},
                catalog=catalog,
                execution_session=session,
                context=object(),
            )

        executor.execute.assert_not_awaited()

    asyncio.run(scenario())


def test_dispatch_rejects_stale_detail_version():
    async def scenario():
        tool_definition = SimpleNamespace(
            id=uuid4(),
            name="sample_tool",
            status="active",
            version=2,
            required_permissions=[],
        )
        catalog = SimpleNamespace(get_by_name=AsyncMock(return_value=tool_definition))
        executor = SimpleNamespace(execute=AsyncMock())
        dispatcher = ToolDispatcher(executor)
        session = ToolExecutionSession()
        session.discover(tool_definition.id, 1)
        session.disclose_detail(tool_definition.id, 1)

        with pytest.raises(ToolVersionMismatchError):
            await dispatcher.dispatch(
                tool_name=tool_definition.name,
                arguments={},
                catalog=catalog,
                execution_session=session,
                context=object(),
            )

        executor.execute.assert_not_awaited()

    asyncio.run(scenario())


def test_dispatch_executes_after_detail_disclosure():
    async def scenario():
        tool_definition = SimpleNamespace(
            id=uuid4(),
            name="sample_tool",
            status="active",
            version=3,
            required_permissions=[],
        )
        expected_result = object()
        catalog = SimpleNamespace(get_by_name=AsyncMock(return_value=tool_definition))
        executor = SimpleNamespace(execute=AsyncMock(return_value=expected_result))
        dispatcher = ToolDispatcher(executor)
        session = ToolExecutionSession()
        session.discover(tool_definition.id, 3)
        session.disclose_detail(tool_definition.id, 3)
        context = object()

        result = await dispatcher.dispatch(
            tool_name=tool_definition.name,
            arguments={"value": "ok"},
            catalog=catalog,
            execution_session=session,
            context=context,
        )

        assert result is expected_result
        executor.execute.assert_awaited_once_with(
            tool=tool_definition,
            arguments={"value": "ok"},
            context=context,
        )

    asyncio.run(scenario())


def test_search_returns_only_first_stage_summary_fields():
    async def scenario():
        tool_definition = SimpleNamespace(
            id=uuid4(),
            name="create_learning_goal",
            category="learning_goal",
            summary="根据用户明确提供的信息创建学习目标。",
            description="完整工具说明不应出现在第一级搜索结果中。",
            keywords=["学习目标", "创建"],
            input_schema={"type": "object", "properties": {}},
            version=1,
        )
        catalog = SimpleNamespace(
            list_active=AsyncMock(return_value=[tool_definition])
        )
        session = ToolExecutionSession()

        results = await ToolSearch().search(
            query="创建学习目标",
            catalog=catalog,
            execution_session=session,
        )

        assert len(results) == 1
        assert set(results[0]) == {
            "id",
            "name",
            "category",
            "summary",
            "keywords",
        }
        assert results[0]["id"] == str(tool_definition.id)
        assert session.get_discovered_version(tool_definition.id) == 1
        assert session.get_detailed_version(tool_definition.id) is None

    asyncio.run(scenario())
