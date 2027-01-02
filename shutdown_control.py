# -*- coding: utf-8 -*-
# 单实例、仅本机可用的优雅退出控制（来源上游 asterazur/DouyinLiveRecorder@DLR_4.0.7_e002
# 3cdd0a2「Add instance-scoped authenticated local graceful shutdown control」与后续 CLI 收口）。
#
# 放在项目根而非 src/：main.py 的 --stop 早退必须在导入 src 包（触发 Node 运行时检查等副作用）
# 与读取配置/归档日志之前完成，根模块只依赖标准库与 i18n，保证退出命令轻量且无录制副作用。
#
# 协议：录制器在自己的 logs/ 下原子写入 runtime_control.<pid>.json（含 pid / instance_id /
# 随机 token / 回环端口）；外部客户端只连接 127.0.0.1 并提交一行 JSON，携带匹配的 token
# 才会被接受。本模块只请求有序退出，绝不杀进程；描述文件缺失、陈旧或不属于本安装目录时
# 直接失败，避免误控其它安装或其它 PID 的实例。
#
# 安全边界：
# - 监听套接字绑定 127.0.0.1，消息长度上限 4096 字节，单连接单请求，超时 2~3 秒；
# - token 比较使用 hmac.compare_digest，错误/畸形请求一律返回 rejected；
# - 临时描述文件由 mkstemp 创建（POSIX 下 0600），os.replace 原子发布；
# - 关闭时仅当描述文件 instance_id 与本实例一致才删除，不误删后来者的描述文件。

import argparse
import hmac
import json
import os
import secrets
import socket
import tempfile
import threading
from collections.abc import Callable
from typing import Any, cast

import i18n

PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 4096


# 控制描述文件路径：按安装目录 + 目标 PID 隔离，一个安装目录可并存多个实例描述。
def descriptor_path(application_directory: str, pid: int) -> str:
    return os.path.join(application_directory, "logs", "runtime_control.%d.json" % int(pid))


# 从连接逐字节读取到换行；超过上限仍未遇到换行按非法消息拒绝，防止无界缓冲。
def _receive_line(connection: socket.socket) -> dict[str, Any]:
    chunks = bytearray()
    while len(chunks) < MAX_MESSAGE_BYTES:
        part = connection.recv(1)
        if not part:
            break
        if part == b"\n":
            data: Any = json.loads(chunks.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(i18n.tr("退出控制消息必须是 JSON 对象"))
            return cast("dict[str, Any]", data)
        chunks.extend(part)
    raise ValueError(i18n.tr("退出控制消息无效或过长"))


# 发送一行紧凑 JSON（带换行分隔），与对端 _receive_line 的读取协议对称。
def _send_json(connection: socket.socket, data: dict[str, Any]) -> None:
    connection.sendall((json.dumps(data, separators=(",", ":")) + "\n").encode("utf-8"))


class ShutdownControlServer:
    # 进程内单实例控制服务：start() 发布描述文件并启动守护线程，close() 撤下描述文件并停监听。
    def __init__(self, application_directory: str, request_shutdown: Callable[[str], None]) -> None:
        self.pid = os.getpid()
        self.path = descriptor_path(application_directory, self.pid)
        self.instance_id = secrets.token_hex(16)
        self.token = secrets.token_hex(32)
        self.request_shutdown = request_shutdown
        self._closed = threading.Event()
        self._socket: socket.socket | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            listener.settimeout(0.5)
            self._socket = listener
            descriptor = {
                "protocol_version": PROTOCOL_VERSION,
                "pid": self.pid,
                "instance_id": self.instance_id,
                "port": listener.getsockname()[1],
                "token": self.token,
            }
            temporary: str | None = None
            try:
                fd, temporary = tempfile.mkstemp(
                    prefix=".runtime_control.", suffix=".tmp", dir=os.path.dirname(self.path)
                )
                with os.fdopen(fd, "w", encoding="utf-8") as output:
                    json.dump(descriptor, output)
                    output.write("\n")
                os.replace(temporary, self.path)
            finally:
                if temporary and os.path.exists(temporary):
                    os.unlink(temporary)
            self._thread = threading.Thread(target=self._serve, name="DLRShutdownControl", daemon=True)
            self._thread.start()
        except Exception:
            listener.close()
            self._socket = None
            raise

    def _serve(self) -> None:
        while not self._closed.is_set():
            listener = self._socket
            if listener is None:
                return
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with connection:
                connection.settimeout(2.0)
                try:
                    request = _receive_line(connection)
                    authenticated = (
                        request.get("protocol_version") == PROTOCOL_VERSION
                        and request.get("pid") == self.pid
                        and request.get("instance_id") == self.instance_id
                        and isinstance(request.get("token"), str)
                        and hmac.compare_digest(cast("str", request["token"]), self.token)
                    )
                    if not authenticated or request.get("command") != "shutdown":
                        _send_json(connection, {"status": "rejected"})
                        continue
                    self.request_shutdown("external_request")
                    _send_json(
                        connection,
                        {
                            "status": "accepted",
                            "pid": self.pid,
                            "instance_id": self.instance_id,
                        },
                    )
                except OSError, ValueError, TypeError, UnicodeError:
                    pass

    def close(self) -> None:
        self._closed.set()
        if self._socket is not None:
            self._socket.close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                state: Any = json.load(handle)
            if isinstance(state, dict) and state.get("instance_id") == self.instance_id:
                os.unlink(self.path)
        except OSError, ValueError, TypeError:
            pass


# 向同一安装目录下指定 PID 的录制器发送退出请求；成功返回 accepted 响应，失败抛异常。
def request_shutdown(application_directory: str, pid: int) -> dict[str, Any]:
    path = descriptor_path(application_directory, pid)
    with open(path, "r", encoding="utf-8") as handle:
        descriptor: Any = json.load(handle)
    if (
        not isinstance(descriptor, dict)
        or descriptor.get("protocol_version") != PROTOCOL_VERSION
        or type(descriptor.get("pid")) is not int
        or descriptor["pid"] != int(pid)
        or not isinstance(descriptor.get("instance_id"), str)
        or not isinstance(descriptor.get("token"), str)
        or type(descriptor.get("port")) is not int
        or not (1 <= descriptor["port"] <= 65535)
    ):
        raise ValueError(i18n.tr("无效的退出控制描述文件"))

    request = {
        "protocol_version": PROTOCOL_VERSION,
        "command": "shutdown",
        "pid": int(pid),
        "instance_id": descriptor["instance_id"],
        "token": descriptor["token"],
    }
    with socket.create_connection(("127.0.0.1", descriptor["port"]), timeout=3.0) as connection:
        connection.settimeout(3.0)
        _send_json(connection, request)
        response = _receive_line(connection)
    if (
        response.get("status") != "accepted"
        or response.get("pid") != int(pid)
        or response.get("instance_id") != descriptor["instance_id"]
    ):
        raise RuntimeError(i18n.tr("录制器拒绝了退出请求"))
    return response


# CLI 入口（python main.py --stop --pid N / douyin-recorder --stop --pid N）。
def shutdown_cli(arguments: list[str], application_directory: str) -> int:
    parser = argparse.ArgumentParser(description=i18n.tr("请求优雅退出本安装目录下指定 PID 的录制器实例"))
    parser.add_argument("--stop", action="store_true", required=True, help=i18n.tr("请求录制器优雅退出"))
    parser.add_argument("--pid", type=int, required=True, help=i18n.tr("要停止的录制器进程 PID"))
    options = parser.parse_args(arguments)
    if options.pid <= 0:
        parser.error(i18n.tr("--pid 必须为正整数"))
    try:
        request_shutdown(application_directory, options.pid)
    except (OSError, ValueError, RuntimeError) as error:
        print(i18n.tr("录制器优雅退出请求失败: {error}", error=error))
        return 1
    print(i18n.tr("已接受 PID {pid} 的录制器优雅退出请求", pid=options.pid))
    return 0
