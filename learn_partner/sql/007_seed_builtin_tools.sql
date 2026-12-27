-- 初始化 V1 内置工具定义；Schema 来源于 learning_tools.py / learning_model.py。
-- LangGraph 注入的 runtime 不属于业务参数。重复执行不覆盖现有定义。
INSERT INTO lc_tools (id,name,summary,description,category,keywords,input_schema,executor_type,executor_config,required_permissions,status,version,timeout_seconds)
VALUES
((gen_random_uuid(),'create_learning_goal','根据用户明确提供的信息创建学习目标。',$tool$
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
$tool$,'learning_goal',ARRAY['学习目标','创建','新增','添加','设定']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{"title":{"type":"string","description":"学习目标名称，必填，最多200个字符","minLength":1,"maxLength":200},"description":{"type":["string","null"],"description":"学习目标描述，可选"},"target_date":{"type":["string","null"],"format":"date","description":"计划完成日期，格式为 YYYY-MM-DD，可选"}},"required":["title"],"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','create_learning_goal'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'list_learning_goals','查询当前用户的学习目标列表。',$tool$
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
$tool$,'learning_goal',ARRAY['学习目标','查询','查看','列出','获取']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{},"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','list_learning_goals'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'update_learning_goal','修改当前用户指定学习目标的名称、描述、完成日期或状态。',$tool$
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
$tool$,'learning_goal',ARRAY['学习目标','修改','更新','编辑','调整']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{"goal_id":{"type":"string","format":"uuid","description":"需要修改的学习目标 UUID"},"title":{"type":["string","null"],"description":"新的学习目标名称，最多200个字符；不修改时不传","maxLength":200},"description":{"type":["string","null"],"description":"新的学习目标描述；不修改时不传，传空字符串可清空描述"},"target_date":{"type":["string","null"],"format":"date","description":"新的计划完成日期，格式 YYYY-MM-DD；不修改时不传"},"status":{"type":["string","null"],"enum":["active","completed","paused",null],"description":"目标状态：active=进行中，completed=已完成，paused=已暂停"}},"required":["goal_id"],"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','update_learning_goal'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'prepare_learning_plan','根据已确定的学习目标生成待确认的学习计划草案，不会正式创建计划。',$tool$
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
$tool$,'learning_plan',ARRAY['学习计划','制定','生成','规划','拆分']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{"goal_id":{"type":"string","format":"uuid","description":"该学习计划所属的学习目标 UUID"},"title":{"type":"string","description":"学习计划名称","minLength":1,"maxLength":200},"stages":{"type":"array","description":"学习计划阶段列表，必须按学习顺序排列，stage_order 从1开始连续递增","minItems":1,"maxItems":20,"items":{"type":"object","properties":{"stage_name":{"type":"string","description":"阶段名称","minLength":1,"maxLength":200},"learning_content":{"type":"string","description":"本阶段具体学习内容","minLength":1},"expected_outcome":{"type":"string","description":"本阶段预期达到的学习成果","minLength":1},"stage_order":{"type":"integer","description":"阶段顺序，从1开始连续递增","minimum":1}},"required":["stage_name","learning_content","expected_outcome","stage_order"],"additionalProperties":false}},"description":{"type":["string","null"],"description":"学习计划描述，可选"}},"required":["goal_id","title","stages"],"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','prepare_learning_plan'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'confirm_create_learning_plan','将用户明确确认的当前学习计划草案正式创建为学习计划。',$tool$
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
$tool$,'learning_plan',ARRAY['学习计划','确认','保存','正式创建']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{},"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','confirm_create_learning_plan'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'cancel_pending_learning_plan','取消当前待确认的学习计划草案，不影响已经创建的学习计划。',$tool$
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
$tool$,'learning_plan',ARRAY['待确认计划','取消','放弃','撤销']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{},"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','cancel_pending_learning_plan'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'create_user_memory','保存用户明确要求记住的信息，并创建长期记忆及首个版本。',$tool$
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
$tool$,'user_memory',ARRAY['用户记忆','保存','记住','记录','创建']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{"memory_type":{"type":"string","description":"记忆类型，例如 profile、preference、learning_style、decision","minLength":1,"maxLength":32},"memory_key":{"type":"string","description":"记忆业务键，同一用户同一类型必须唯一","minLength":1,"maxLength":128},"memory_content":{"type":"object","description":"记忆正文，必须是非空 JSON 对象","minProperties":1},"importance":{"type":"integer","description":"记忆重要程度，1:最低，5:最高","minimum":1,"maximum":5,"default":3}},"required":["memory_type","memory_key","memory_content"],"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','create_user_memory'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'get_user_memory','根据记忆标识查询当前用户的长期记忆及其当前有效版本。',$tool$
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
$tool$,'user_memory',ARRAY['用户记忆','查询','读取','查看','获取']::text[],jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') || '{"type":"object","properties":{"memory_type":{"type":"string","description":"记忆类型","minLength":1,"maxLength":32},"memory_key":{"type":"string","description":"记忆业务键","minLength":1,"maxLength":128}},"required":["memory_type","memory_key"],"additionalProperties":false}'::jsonb,'internal',jsonb_build_object('handler_key','get_user_memory'),'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'update_user_memory','更新当前用户指定的长期记忆，并创建新的记忆版本。', $tool$
工具职责：
更新当前用户已有的长期记忆。

调用约束：
1. 只能更新当前用户自己的记忆。
2. 只能更新 active 状态的记忆。
3. memory_content 必须提供完整的新版本正文。
4. importance 不传时保持原值。
5. expires_at 不传时保持原值，传 null 时清除有效期。
6. 不得覆盖历史版本。

执行行为：
创建新的记忆版本，更新当前版本指针，并写入 Outbox 事件。

返回结果：
返回记忆 ID、新版本号、记忆正文及有效期。
$tool$,
'user_memory',
ARRAY['用户记忆','更新记忆','修改记忆']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{
    "memory_id":{"type":"string","format":"uuid"},
    "memory_content":{"type":"object","minProperties":1},
    "importance":{"type":"integer","minimum":1,"maximum":5},
    "expires_at":{"type":["string","null"],"format":"date-time"}
  },
  "required":["memory_id","memory_content"],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','update_user_memory'),
'[]'::jsonb,'active',1,30),

((gen_random_uuid(),'list_user_memory_versions','查询指定长期记忆的历史版本列表。', $tool$
工具职责：
查询当前用户指定记忆的全部历史版本。

调用约束：
1. 只能查询当前用户自己的记忆。
2. 不得修改任何记忆数据。

执行行为：
按照版本号降序返回历史版本。

返回结果：
返回版本号、正文、来源、置信度、变更原因和创建时间。
$tool$,
'user_memory',
ARRAY['用户记忆','历史版本','版本记录']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{
    "memory_id":{"type":"string","format":"uuid"}
  },
  "required":["memory_id"],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','list_user_memory_versions'),
'[]'::jsonb,'active',1,30),

((gen_random_uuid(),'restore_user_memory_version','将指定历史版本恢复为新的当前有效版本。', $tool$
工具职责：
恢复当前用户指定记忆的历史版本。

调用约束：
1. 只能恢复当前用户自己的记忆。
2. 只能恢复 active 状态的记忆。
3. 目标版本必须存在。
4. 恢复操作必须追加新版本，不得覆盖历史版本。

执行行为：
复制目标历史版本内容，创建新的记忆版本并更新当前版本指针。

返回结果：
返回目标版本号和恢复后生成的新版本号。
$tool$,
'user_memory',
ARRAY['用户记忆','恢复版本','回滚记忆']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{
    "memory_id":{"type":"string","format":"uuid"},
    "target_version":{"type":"integer","minimum":1}
  },
  "required":["memory_id","target_version"],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','restore_user_memory_version'),
'[]'::jsonb,'active',1,30),

((gen_random_uuid(),'archive_user_memory','归档当前用户指定的长期记忆。', $tool$
工具职责：
归档当前用户指定的长期记忆。

调用约束：
1. 只能归档当前用户自己的记忆。
2. deleting 状态的记忆不允许归档。
3. 已归档记忆重复归档应保持幂等。

执行行为：
将记忆状态修改为 archived，不创建新版本，不产生向量删除事件。

返回结果：
返回记忆 ID 和最新状态。
$tool$,
'user_memory',
ARRAY['用户记忆','归档记忆']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{
    "memory_id":{"type":"string","format":"uuid"}
  },
  "required":["memory_id"],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','archive_user_memory'),
'[]'::jsonb,'active',1,30),

((gen_random_uuid(),'delete_user_memory','逻辑删除当前用户指定的长期记忆，并写入后续清理事件。', $tool$
工具职责：
逻辑删除当前用户指定的长期记忆。

调用约束：
1. 只能删除当前用户自己的记忆。
2. 重复删除应保持幂等。
3. 不得直接删除历史版本。
4. 不得声称向量数据库中的数据已经清理。

执行行为：
将记忆状态修改为 deleting，并写入 Outbox 删除事件。

返回结果：
返回记忆 ID 和删除状态。
$tool$,
'user_memory',
ARRAY['用户记忆','删除记忆']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{
    "memory_id":{"type":"string","format":"uuid"}
  },
  "required":["memory_id"],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','delete_user_memory'),
'[]'::jsonb,'active',1,30),
((gen_random_uuid(),'list_user_memories','查询当前用户全部有效的长期记忆。',$tool$
工具职责：
查询当前用户全部有效的长期记忆。

适用场景：
1. 用户明确要求查看、查询或列出自己保存的长期记忆时调用。
2. 当前任务需要了解用户已保存的长期记忆整体情况时调用。

调用约束：
1. 只能查询当前用户自己的记忆。
2. 只返回 active 状态且未过期的记忆。
3. 每条记忆只返回当前有效版本，不返回历史版本。
4. 不得查询或返回其他用户的记忆。
5. 不得为了回答普通问题而无条件查询全部记忆。

执行行为：
查询当前用户全部有效的长期记忆，
关联当前版本记录并返回记忆正文及相关元数据。

返回结果：
success=true 表示查询成功。
data 为记忆列表。
data 为空列表表示当前用户没有有效记忆。
success=false 表示查询执行失败。
$tool$,
'user_memory',
ARRAY['用户记忆','长期记忆','全部记忆','记忆列表','列出记忆']::text[],
jsonb_build_object('$schema','https://json-schema.org/draft/2020-12/schema') ||
'{
  "type":"object",
  "properties":{},
  "required":[],
  "additionalProperties":false
}'::jsonb,
'internal',
jsonb_build_object('handler_key','list_user_memories'),
'[]'::jsonb,'active',1,30)

ON CONFLICT (name) DO NOTHING;
