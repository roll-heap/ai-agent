import json
import inspect
import subprocess
from pathlib import Path
from importlib.metadata import version
from openviking_sdk import SyncHTTPClient

print("========== SDK 版本 ==========")
print(version("openviking-sdk"))

print("\n========== SDK 方法签名 ==========")
for name in (
    "add_resource",
    "create_session",
    "add_message",
    "search",
    "find",
    "get_task",
):
    method = getattr(SyncHTTPClient, name, None)
    print(f"{name}: {inspect.signature(method) if method else '不存在'}")

print("\n========== OpenViking 配置（脱敏） ==========")
config_path = Path.home() / ".openviking" / "ov.conf"
config = json.loads(config_path.read_text())

planner = config.get("query_planner") or {}
retrieval = config.get("retrieval") or {}

print("query_planner:", {
    key: planner.get(key)
    for key in ("provider", "model", "api_base")
})
print("retrieval:", {
    key: retrieval.get(key)
    for key in ("enable_intent", "recall_intent_timeout_s")
})

print("\n========== Ollama 模型 ==========")
subprocess.run(["ollama", "list"], check=False)


config = json.loads(
    (Path.home() / ".openviking" / "ov.conf").read_text()
)


print("========== 解析器配置 ==========")
print(json.dumps(config.get("parsers", {}), ensure_ascii=False, indent=2))

print("\n========== Retrieval 配置 ==========")
print(json.dumps(config.get("retrieval", {}), ensure_ascii=False, indent=2))