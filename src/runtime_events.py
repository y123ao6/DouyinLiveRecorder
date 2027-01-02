# -*- coding: utf-8 -*-
# 运行时事件桥接（被动只读 JSONL 输出）。
#
# 来源：asterazur/DouyinLiveRecorder@DLR_4.0.7_e001 的 244ccd6（事件桥接）、c3ec67f（进程 ID）、
# cd7dceb（producer 版本）与 793f230（接口收口）；e002 的 0ddb6ff 将接口推进到 2.1，
# 为优雅退出补充 runtime_stopping / runtime_stopped 生命周期事件与退出原因。
# 外部 GUI / Web / 监控程序读取 logs/runtime_events.jsonl 即可获得录制器语义状态，
# 无需解析面向人的控制台输出。
#
# 约定：
# - 只观察现有录制流程，不改变录制行为；优雅退出控制通道由 src.shutdown_control 提供；
# - 写入尽力而为，目录创建/序列化/写文件任一失败都静默忽略，绝不向录制主链路抛异常；
# - 事件输出接口版本独立于录制器发行版本；url 字段由调用方按仓库安全红线经
#   utils.mask_credentials 脱敏后传入（配置地址可能含 user:pass@ 或签名 query）。

import json
import os
import threading
from datetime import datetime, timezone
from typing import Any

# 复用全仓统一的应用根目录（源码运行取主脚本目录、冻结运行取 exe 同级目录、
# console_script 入口按项目根定位），与 config/ logs/ downloads/ 保持同一口径。
from src.logger import script_path

# 2.0 在每条事件中带 producer 版本，并为 runtime_started / ffmpeg 录制事件补充进程 ID；
# 2.1 新增 runtime_stopping / runtime_stopped 与退出原因（signal_sigint / signal_sigterm /
# external_request 等）。消费者应忽略未知字段与未知事件名，需要特定字段时校验版本。
RUNTIME_EVENTS_VERSION = "2.1"

# 多房间线程并发追加同一 JSONL 文件：只保护单行写入，避免两条事件交叉成半行。
_event_lock = threading.Lock()


# 事件文件路径：与 streamget.log / PlayURL.log 同处 logs/，便于统一排查与权限策略。
def _runtime_event_file_path() -> str:
    return os.path.join(script_path, "logs", "runtime_events.jsonl")


# 写入一条运行时事件：固定元数据后置覆盖同名字段，防止调用方字段污染 timestamp/event/版本；
# 单行 UTF-8 JSON 追加。除固定字段外不校验 schema，便于后续扩展事件类型与附加字段。
def emit_runtime_event(event: str, **fields: Any) -> None:
    try:
        event_data = {
            **fields,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "runtime_events_version": RUNTIME_EVENTS_VERSION,
        }
        event_file = _runtime_event_file_path()
        os.makedirs(os.path.dirname(event_file), exist_ok=True)
        line = json.dumps(event_data, ensure_ascii=False, separators=(",", ":"))
        with _event_lock:
            with open(event_file, "a", encoding="utf-8") as file:
                file.write(line + "\n")
    except Exception:
        pass
