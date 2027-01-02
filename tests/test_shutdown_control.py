# -*- coding: utf-8 -*-
# 本地优雅退出控制（来源上游 DLR_4.0.7_e002 3cdd0a2 及后续 CLI 收口）的离线回归锁：
# 覆盖单实例握手、错误 token 拒绝、跨安装目录隔离、陈旧描述文件、CLI 退出码与参数校验。
# 全部离线：只监听 127.0.0.1 临时端口并读写 tmp_path 下的描述文件，不启动录制器进程。

import ast
import json
import os
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from shutdown_control import (
    ShutdownControlServer,
    descriptor_path,
    request_shutdown,
    shutdown_cli,
)

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def control_server(tmp_path: Path) -> Iterator[tuple[ShutdownControlServer, list[str], threading.Event]]:
    reasons: list[str] = []
    received = threading.Event()

    def _on_stop(reason: str) -> None:
        reasons.append(reason)
        received.set()

    server = ShutdownControlServer(str(tmp_path), _on_stop)
    server.start()
    try:
        yield server, reasons, received
    finally:
        server.close()


def test_shutdown_one_instance(
    tmp_path: Path, control_server: tuple[ShutdownControlServer, list[str], threading.Event]
) -> None:
    _server, reasons, received = control_server
    reply = request_shutdown(str(tmp_path), os.getpid())
    assert reply["status"] == "accepted"
    assert reply["pid"] == os.getpid()
    assert received.wait(2)
    assert reasons == ["external_request"]


def test_cli_stop(tmp_path: Path, control_server: tuple[ShutdownControlServer, list[str], threading.Event]) -> None:
    _server, _reasons, received = control_server
    result = shutdown_cli(["--stop", "--pid", str(os.getpid())], str(tmp_path))
    assert result == 0
    assert received.wait(2)


def test_wrong_token_is_rejected(
    tmp_path: Path, control_server: tuple[ShutdownControlServer, list[str], threading.Event]
) -> None:
    _server, _reasons, received = control_server
    location = descriptor_path(str(tmp_path), os.getpid())
    state = json.loads(Path(location).read_text(encoding="utf-8"))
    state["token"] = "0" * 64 if state["token"] != "0" * 64 else "1" * 64
    Path(location).write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(RuntimeError):
        request_shutdown(str(tmp_path), os.getpid())
    assert not received.is_set()


def test_wrong_installation_cannot_address_recorder(
    tmp_path: Path, control_server: tuple[ShutdownControlServer, list[str], threading.Event]
) -> None:
    _server, _reasons, received = control_server
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(FileNotFoundError):
        request_shutdown(str(other), os.getpid())
    assert not received.is_set()


def test_stale_descriptor_cannot_be_used_after_close(tmp_path: Path) -> None:
    server = ShutdownControlServer(str(tmp_path), lambda _reason: None)
    server.start()
    location = descriptor_path(str(tmp_path), os.getpid())
    assert Path(location).is_file()
    server.close()
    assert not Path(location).exists()
    with pytest.raises(FileNotFoundError):
        request_shutdown(str(tmp_path), os.getpid())


def test_invalid_descriptor_is_rejected(tmp_path: Path) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    location = Path(descriptor_path(str(tmp_path), os.getpid()))
    location.write_text(json.dumps({"protocol_version": 1, "pid": os.getpid(), "port": "bad"}), encoding="utf-8")
    with pytest.raises(ValueError):
        request_shutdown(str(tmp_path), os.getpid())


def test_cli_rejects_non_positive_pid(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        shutdown_cli(["--stop", "--pid", "0"], str(tmp_path))
    assert excinfo.value.code == 2


def test_cli_reports_missing_descriptor(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    result = shutdown_cli(["--stop", "--pid", "999999"], str(tmp_path))
    assert result == 1
    assert "999999" in capsys.readouterr().out


def test_main_handles_stop_cli_and_shutdown_lifecycle_events() -> None:
    source = (ROOT / "main.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert "shutdown_control" in names
    assert "ShutdownControlServer" in names
    assert '"--stop" in sys.argv[1:]' in source
    assert "runtime_stopping" in source
    assert "runtime_stopped" in source
