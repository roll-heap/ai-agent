import json
from uuid import UUID, uuid4

from langchain_core.messages import BaseMessage, SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from loguru import logger
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import ConversationSummaryVersion
from learning_companion.infrastructure.persistence.repository import ConversationRepository
from learning_companion.infrastructure.persistence.repository.conversation_summary_repository import \
    ConversationSummaryRepository

SUMMARY_PROMPT_VERSION="v1"

class SummaryContent(BaseModel):
    """结构化会话摘要"""
    facts:list[str]=Field(default_factory=list)
    decisions:list[str]=Field(default_factory=list)
    task_context:list[str]=Field(default_factory=list)
    pending_items:list[str]=Field(default_factory=list)
    inferences:list[str]=Field(default_factory=list)

class ConversationSummaryService:
    """会话摘要管理服务"""
    def __init__(self, session: AsyncSession, checkpointer, chat_model, model_name:str):
        self.session=session
        self.checkpointer=checkpointer
        self.chat_model=chat_model
        self.model_name = model_name
        self.conversation_repository = ConversationRepository(session=session)
        self.summary_repository=ConversationSummaryRepository(session=session)


    @staticmethod
    def _checkpoint_id(checkpoint_tuple) -> str:
        return str(checkpoint_tuple.config["configurable"]["checkpoint_id"])

    @staticmethod
    def _message(checkpoint_tuple) -> list[BaseMessage]:
        """从checkpoint快照中提取完整消息"""
        channel_values = checkpoint_tuple.checkpoint.get("channel_values",{})
        messages = channel_values.get("messages",[])
        return list(messages)

    @staticmethod
    def _message_id(message:BaseMessage) -> str|None:
        return str(message.id) if message.id is not None else None

    @staticmethod
    def _message_content(message:BaseMessage) -> str:
        """
        生成稳定的消息内容表示，用于识别同ID消息是否被修改
        :param message:
        :return:
        """
        return json.dumps(
            message.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",",":")
        )

    def _classify_changes(self,old_messages:list[BaseMessage],new_messages:list[BaseMessage]) -> tuple[str, list[BaseMessage]]:
        """
        返回：
        - incremental：只有新增消息
        - full：存在更新、删除或无法可靠比较的情况
        :param old_messages:
        :param new_messages:
        :return:
        """
        old_map:dict[str, str] = {}
        new_map:dict[str, BaseMessage] = {}
        new_content_map:dict[str, str] ={}
        for message in old_messages:
            message_id = self._message_id(message)
            if message_id is None or message_id in old_map:
                return "full", new_messages
            old_map[message_id] = self._message_content(message)

        for message in new_messages:
            message_id = self._message_id(message)
            if message_id is None or message_id in new_map:
                return "full", new_messages
            new_map[message_id] = message
            new_content_map[message_id] = self._message_content(message)

        # 历史消息被删除，必须全量校准，不能只追加摘要
        if not set(old_map).issubset(new_map):
            return "full", new_messages
        # 同一个消息ID的内容发生变化，必须全量校准
        for message_id, old_content in old_map.items():
            if new_content_map[message_id] != old_content:
                return "full", new_messages

        old_ids = [self._message_id(message) for message in old_messages]
        new_ids = [self._message_id(message) for message in new_messages]
        if new_ids[:len(old_ids)] != old_ids:
            return "full", new_messages

        # 只有新增消息，才允许增量摘要
        added_messages = [message for message in new_messages if self._message_id(message) not in old_map]
        if not added_messages:
            return "unchanged", []
        return "incremental", added_messages

    async def _generate_summary(self, previous_summary: dict|None, messages:list[BaseMessage], summary_type:str) -> dict:
        if summary_type == "incremental":
            instruction = """
            你正在更新一份已有的会话摘要。

            要求：
            1. 保留已有摘要中仍然有效的信息。
            2. 结合新增消息补充、修正摘要。
            3. 不得把模型推断写成用户明确表达的事实。
            4. 用户明确确认的决策放入 decisions。
            5. 已经完成的事项应从 pending_items 中移除。
            6. 只输出符合指定 JSON 结构的内容。
            """
        else:
            instruction = """
            请根据完整会话历史重新生成摘要。

            要求：
            1. 只保留对后续会话有价值的信息。
            2. 区分用户明确表达的事实、用户确认的决策和模型推断。
            3. 不得把模型推断写成用户事实。
            4. 未完成事项放入 pending_items。
            5. 只输出符合指定 JSON 结构的内容。
            """
        payload = {
            "previous_summary":previous_summary,
            "messages":[message.model_dump(mode="json") for message in messages]
        }
        logger.info(f"开始进行摘要生成，payload：{payload}")
        response = await self.chat_model.ainvoke(
            [
                SystemMessage(
                    content=(
                        "你是一个严谨的会话摘要生成器。"
                        "必须输出 JSON 对象，字段为 "
                        "facts、decisions、task_context、"
                        "pending_items、inferences，且每个字段都是字符串数组。"
                    )
                ),
                HumanMessage(
                    content=instruction+"\n\n输入数据：\n"+json.dumps(payload, ensure_ascii=False, default=str)
                )
            ]
        )
        content = response.text.strip()
        # 兼容部分模型返回Markdown JSON 代码围栏的情况
        if content.startswith("```"):
            content = content.removeprefix("```json").removeprefix("```")
            content = content.removesuffix("```").strip()
        summary_result = SummaryContent.model_validate_json(content).model_dump()
        logger.info(f"摘要生成结束，summary_result：{summary_result}")
        return summary_result

    @staticmethod
    def _summary_pointer(summary) -> tuple | None:
        """记录摘要当前版本指针，用于并发冲突检测。"""
        if summary is None:
            return None
        return summary.id, summary.current_version, summary.current_version_id

    async def summarize(self, conversation_id:UUID, user_id:str) -> ConversationSummaryVersion|None:
        """
        为制定会话生成摘要。必须在已有数据库事务中调用
        :param conversation_id:
        :param user_id:
        :return:
        """
        logger.info(f"开始执行摘要:conversation_id:{conversation_id}, user_id:{user_id}")
        # ==================================================
        # 第一阶段：读取数据，不加行锁
        # ==================================================
        conversation = await self.conversation_repository.select_by_id_and_user_id(conversation_id, user_id)
        if conversation is None:
            raise ValueError("Conversation不存在或不属于当前用户")
        config:RunnableConfig = {
            "configurable":{
                "thread_id":str(conversation.thread_id)
            }
        }
        # 读取最新 Checkpoint，从对话开始一直到现在的记录，比如当前是第11轮，会读取从第1轮到第11轮的对话
        latest = await self.checkpointer.aget_tuple(config)
        if latest is None:
            return None
        latest_checkpoint_id = self._checkpoint_id(latest)
        latest_messages = self._message(latest)
        # 读取当前摘要及版本
        summary = await self.summary_repository.get_summary(conversation_id)
        current_version = None
        if summary is not None:
            current_version = await self.summary_repository.get_current_version(summary)
            if current_version is None:
                raise RuntimeError("摘要当前版本指针无效，不能继续生产摘要")

        # 保存生成摘要时的版本指针快照
        original_pointer = self._summary_pointer(summary)
        # ==================================================
        # 第二阶段：读取历史 Checkpoint，计算消息差异  假如current_version.covered_checkpoint_id=CP10,读取第1～10轮
        # ==================================================
        if current_version is not None:
            baseline_config:RunnableConfig={
                "configurable":{
                    "thread_id":str(conversation.thread_id),
                    "checkpoint_id":current_version.covered_checkpoint_id
                }
            }
            baseline = await self.checkpointer.aget_tuple(baseline_config)
            # 基准快照已不可读取，不能继续增量摘要: 历史快照不可用，全量校准
            if baseline is None:
                summary_type="full"
                messages_to_summarize = latest_messages
                logger.info(f"基准快照不可用，进行全量较准，conversation_id:{conversation_id},user_id={user_id}")
            else:
                old_messages = self._message(baseline)
                summary_type, messages_to_summarize = self._classify_changes(old_messages, latest_messages)
                logger.info(f"已读取基准快照，是否进行增量摘要，conversation_id:{conversation_id}, user_id:{user_id}, summary_type:{summary_type}, messages_to_summarize:{messages_to_summarize}")
                if summary_type == "unchanged":
                    return current_version
        else:
            # 第一次生成摘要，直接全量摘要
            logger.info(f"第一次生成摘要，直接全量摘要，conversation_id:{conversation_id}, user_id:{user_id}")
            summary_type = "full"
            messages_to_summarize = latest_messages

        # ==================================================
        # 第三阶段：调用模型生成摘要，不持有行锁
        # ==================================================
        previous_content = (current_version.summary_content if summary_type == "incremental" and current_version is not None else None)
        new_content = await self._generate_summary(previous_content, messages_to_summarize, summary_type)

        # ==================================================
        # 第四阶段：写入前加锁，检查并发冲突
        # ==================================================
        # 先锁定 Conversation 行。 同一会话的摘要写入通过该行串行化。
        locked_conversation = await self.conversation_repository.lock_conversation(
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if locked_conversation is None:
            raise ValueError("Conversation 不存在或不属于当前用户")
        # 再锁定摘要主记录。
        locked_summary = await self.summary_repository.lock_summary(conversation_id=conversation_id)
        # 重新读取锁定后的摘要指针
        latest_pointer = self._summary_pointer(locked_summary)
        # 与生成摘要时的指针比较
        if latest_pointer != original_pointer:
            raise ValueError("会话摘要已被其他请求更新，请重新生成摘要")

        # ==================================================
        # 第五阶段：创建摘要版本
        # ==================================================
        version_id = uuid4()
        if summary is None:
            # 首次生成摘要
            summary_id = uuid4()
            summary = await self.summary_repository.create_summary(summary_id, conversation_id, version_id)
            next_version = 1
        else:
            summary_id = summary.id
            next_version = summary.current_version + 1
        version = ConversationSummaryVersion(
            id = version_id,
            summary_id=summary_id,
            version=next_version,
            summary_content=new_content,
            summary_type=summary_type,
            covered_checkpoint_id=latest_checkpoint_id,
            covered_message_count=len(latest_messages),
            model_name=self.model_name,
            prompt_version=SUMMARY_PROMPT_VERSION,
        )
        await self.summary_repository.create_version(version=version)

        # ==================================================
        # 第六阶段：推进当前摘要版本指针
        # ==================================================
        await self.summary_repository.advance_current_version(summary, next_version, version_id)
        return version

