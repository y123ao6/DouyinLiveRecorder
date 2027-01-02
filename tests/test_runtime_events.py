# tests/test_runtime_events.py - 运行时事件桥接与主链路事件钩子的离线回归锁。
#
# 覆盖：JSONL 固定字段/版本/UTF-8/并发追加/失败静默；direct_download_stream、
# check_subprocess、notify.clear_record_info、start_record 的事件触发与 URL 脱敏。
# 全部离线：不联网、不起真实 ffmpeg；产物一律 tmp_path，事件文件经 script_path 重定向。

import datetime
import json
import signal
import threading
import time as real_time
import types
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

import main
import src.runtime_events as runtime_events
from src import notify

_COOKIE_GLOBALS = (
    "dy_cookie",
    "tiktok_cookie",
    "ks_cookie",
    "hy_cookie",
    "douyu_cookie",
    "yy_cookie",
    "bili_cookie",
    "xhs_cookie",
    "bigo_cookie",
    "blued_cookie",
    "sooplive_cookie",
    "netease_cookie",
    "qiandurebo_cookie",
    "pandatv_cookie",
    "maoerfm_cookie",
    "winktv_cookie",
    "flextv_cookie",
    "look_cookie",
    "twitcasting_cookie",
    "baidu_cookie",
    "weibo_cookie",
    "kugou_cookie",
    "liveme_cookie",
    "shopee_cookie",
    "huajiao_cookie",
)


@pytest.fixture
def event_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # 覆盖 conftest 的会话级重定向，让每个用例独立读回自己的事件文件。
    monkeypatch.setattr(runtime_events, "script_path", str(tmp_path))
    return tmp_path


def _read_events(root: Path) -> list[dict[str, Any]]:
    path = root / "logs" / "runtime_events.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _install_httpx(monkeypatch: pytest.MonkeyPatch, status_code: int, chunks: list[bytes]) -> None:
    class _FakeResponse:
        def __init__(self) -> None:
            self.status_code = status_code

        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def iter_bytes(self, chunk_size: int) -> Iterator[bytes]:
            yield from chunks

    class _FakeClient:
        def __init__(self, **kwargs: Any) -> None:
            self._response = _FakeResponse()

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *exc: object) -> None:
            return None

        def stream(self, method: str, url: str, **kwargs: Any) -> _FakeResponse:
            return self._response

    shim = types.SimpleNamespace(**vars(main.httpx))
    shim.Client = _FakeClient
    monkeypatch.setattr(main, "httpx", shim)


def _prime_direct_download(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "record_state_lock": threading.Lock(),
        "recording": set(),
        "recording_time_list": {},
        "running_list": [],
        "monitor_url_set": set(),
        "recording_url_set": set(),
        "monitoring": 0,
        "url_comments": set(),
        "exit_recording": False,
        "recording_enabled": True,
        "disk_limited": False,
        "color_obj": MagicMock(),
    }.items():
        monkeypatch.setattr(main, name, value, raising=False)
    monkeypatch.setattr(main, "get_record_headers", lambda *a, **k: None)
    monkeypatch.setattr(main, "get_record_user_agent", lambda *a, **k: None)


def _make_popen(poll_results: list[int | None], rc: int, pid: int) -> type[Any]:
    class _FakePopen:
        def __class_getitem__(cls, item: Any) -> Any:
            return cls

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self._poll_results = list(poll_results)
            self.returncode = rc
            self.pid = pid

        def poll(self) -> int | None:
            if self._poll_results:
                return self._poll_results.pop(0)
            return rc

        def wait(self, timeout: float = 0) -> int:
            return rc

        def terminate(self) -> None:
            return None

        def kill(self) -> None:
            return None

        @property
        def stdin(self) -> None:
            return None

    return _FakePopen


def _prime_check_subprocess(monkeypatch: pytest.MonkeyPatch, popen_cls: type[Any]) -> None:
    sem = types.SimpleNamespace(acquire=lambda timeout=None: True, release=lambda: None)
    for name, value in {
        "recording_semaphore": sem,
        "exit_recording": False,
        "recording_enabled": True,
        "url_comments": set(),
        "disk_limited": False,
        "recording": set(),
        "recording_time_list": {},
        "running_list": [],
        "monitor_url_set": set(),
        "recording_url_set": set(),
        "monitoring": 0,
        "record_state_lock": threading.Lock(),
        "enable_danmaku": False,
        "enable_danmaku_monitor": False,
        "danmaku_platforms": [],
        "danmaku_split_time": 1800.0,
        "create_time_file": False,
        "converts_to_mp4": False,
        "delete_origin_file": False,
        "danmaku_burn": False,
        "max_record_seconds": 0,
        "color_obj": MagicMock(),
    }.items():
        monkeypatch.setattr(main, name, value, raising=False)
    time_shim = types.SimpleNamespace(**vars(real_time))
    time_shim.sleep = lambda seconds: None
    monkeypatch.setattr(main, "time", time_shim)
    subprocess_shim = types.SimpleNamespace(**vars(main.subprocess))
    subprocess_shim.Popen = popen_cls
    monkeypatch.setattr(main, "subprocess", subprocess_shim)
    monkeypatch.setattr(main, "register_ffmpeg_process", lambda proc: None)
    monkeypatch.setattr(main, "unregister_ffmpeg_process", lambda proc: None)
    monkeypatch.setattr(main, "_terminate_ffmpeg_process", lambda proc, timeout=30: True)
    monkeypatch.setattr(main, "record_success", lambda key=None: None)
    monkeypatch.setattr(main, "record_error", lambda key=None: None)
    monkeypatch.setattr(main, "clear_ffmpeg_reject", lambda *a, **k: None)
    monkeypatch.setattr(main, "mark_ffmpeg_reject", lambda *a, **k: None)


def _prime_start_record(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    port_info: dict[str, Any],
) -> None:
    for name, value in {
        "exit_recording": False,
        "recording_enabled": True,
        "disk_limited": False,
        "recording": set(),
        "recording_time_list": {},
        "record_state_lock": threading.Lock(),
        "need_update_line_list": [],
        "not_record_list": [],
        "error_window": [],
        "url_comments": set(),
        "running_list": [],
        "monitor_url_set": set(),
        "recording_url_set": set(),
        "monitoring": 0,
        "scheduler": None,
        "auto_update_anchor_name": False,
        "show_url": False,
        "live_status_push": False,
        "begin_show_push": False,
        "over_show_push": False,
        "over_push_message_text": "",
        "begin_push_message_text": "",
        "disable_record": False,
        "push_check_seconds": 0,
        "create_time_file": False,
        "converts_to_mp4": False,
        "delete_origin_file": False,
        "custom_script": "",
        "video_save_path": "",
        "folder_by_author": False,
        "folder_by_time": False,
        "folder_by_title": False,
        "filename_by_title": False,
        "default_path": str(tmp_path),
        "enable_https_recording": False,
        "loop_time": False,
        "delay_default": 10,
        "video_save_type": "TS",
        "split_video_by_time": False,
        "split_time": "600",
        "proxy_addr": "",
        "proxy_addr_bak": "",
        "enable_proxy_platform_list": [],
        "extra_enable_proxy_platform_list": [],
        "OVERSEAS_PLATFORM_HOST": [],
        "color_obj": MagicMock(),
        "create_var": {},
    }.items():
        monkeypatch.setattr(main, name, value, raising=False)
    for cookie in _COOKIE_GLOBALS:
        monkeypatch.setattr(main, cookie, "", raising=False)
    monkeypatch.setattr(main, "_resolve_platform_stream", lambda *a, **k: ("抖音直播", port_info, None, ""))
    monkeypatch.setattr(main, "select_source_url", lambda *a, **k: None)
    monkeypatch.setattr(main, "record_success", lambda key=None: None)
    monkeypatch.setattr(main, "record_error", lambda key=None: None)

    def _stop_on_sleep(seconds: float) -> None:
        monkeypatch.setattr(main, "exit_recording", True, raising=False)

    time_shim = types.SimpleNamespace(**vars(real_time))
    time_shim.sleep = _stop_on_sleep
    monkeypatch.setattr(main, "time", time_shim)


class TestEmitRuntimeEvent:
    def test_emit_writes_versioned_jsonl_with_compact_utf8(self, event_root: Path) -> None:
        runtime_events.emit_runtime_event("room_live", url="https://live.douyin.com/1", anchor="主播")
        path = event_root / "logs" / "runtime_events.jsonl"
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        assert len(lines) == 1
        payload = json.loads(lines[0])
        assert payload["event"] == "room_live"
        assert payload["runtime_events_version"] == "2.1"
        assert payload["url"] == "https://live.douyin.com/1"
        assert payload["anchor"] == "主播"
        assert "主播" in lines[0], "ensure_ascii=False 被改回转义形态"
        assert ": " not in lines[0], "JSON 分隔符应为紧凑形态"
        ts = datetime.datetime.fromisoformat(payload["timestamp"])
        assert ts.tzinfo is not None and ts.utcoffset() == datetime.timedelta(0)

    def test_fixed_fields_override_caller_fields(self, event_root: Path) -> None:
        runtime_events.emit_runtime_event("room_live", runtime_events_version="0", timestamp="t", custom=1)
        payload = _read_events(event_root)[0]
        assert payload["event"] == "room_live"
        assert payload["runtime_events_version"] == "2.1"
        assert payload["timestamp"] != "t"
        assert payload["custom"] == 1

    def test_concurrent_appends_keep_one_json_object_per_line(self, event_root: Path) -> None:
        errors: list[BaseException] = []

        def worker(index: int) -> None:
            try:
                for seq in range(25):
                    runtime_events.emit_runtime_event("probe", worker=index, seq=seq)
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert not any(thread.is_alive() for thread in threads), "事件写入线程未在超时内结束"
        assert errors == []
        payloads = _read_events(event_root)
        assert len(payloads) == 150
        assert {(p["worker"], p["seq"]) for p in payloads} == {(i, s) for i in range(6) for s in range(25)}
        assert all(p["event"] == "probe" and p["runtime_events_version"] == "2.1" for p in payloads)

    def test_emit_failures_are_silently_ignored(self, event_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (event_root / "logs").write_text("occupied", encoding="utf-8")
        runtime_events.emit_runtime_event("probe", value=1)
        assert (event_root / "logs").read_text(encoding="utf-8") == "occupied"
        other = event_root / "other"
        other.mkdir()
        monkeypatch.setattr(runtime_events, "script_path", str(other))
        runtime_events.emit_runtime_event("probe", bad=object())
        assert not (other / "logs" / "runtime_events.jsonl").exists()


class TestMonitoringStoppedHook:
    def test_clear_record_info_emits_only_when_commented(
        self, event_root: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        url = "https://www.huya.com/16028551"
        for name, value in {
            "record_state_lock": threading.Lock(),
            "recording": {"序号1 主播"},
            "recording_time_list": {"序号1 主播": []},
            "running_list": [url],
            "url_comments": set(),
            "color_obj": MagicMock(),
        }.items():
            monkeypatch.setattr(main, name, value, raising=False)
        notify.clear_record_info("序号1 主播", url)
        assert _read_events(event_root) == []
        assert main.running_list == [url]

        monkeypatch.setattr(main, "recording", {"序号2 主播"}, raising=False)
        monkeypatch.setattr(main, "recording_time_list", {"序号2 主播": []}, raising=False)
        monkeypatch.setattr(main, "url_comments", {url}, raising=False)
        notify.clear_record_info("序号2 主播", url)
        events = _read_events(event_root)
        assert len(events) == 1
        assert events[0]["event"] == "room_monitoring_stopped"
        assert events[0]["url"] == url
        assert events[0]["runtime_events_version"] == "2.1"
        assert main.running_list == []


class TestDirectDownloadEvents:
    def test_emits_started_and_completed(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_direct_download(monkeypatch)
        _install_httpx(monkeypatch, 200, [b"x" * 2048])
        out = tmp_path / "out.flv"
        live_url = "https://www.huajiao.com/1"
        assert main.direct_download_stream("http://cdn.example/live.flv", str(out), "主播", live_url, "花椒直播")
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        started, stopped = events
        assert started["backend"] == "direct_flv" and started["format"] == "FLV"
        assert started["url"] == live_url and started["output_path"] == str(out)
        assert stopped["reason"] == "completed"
        assert stopped["runtime_events_version"] == "2.1"

    def test_disabled_reason_and_url_masking(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_direct_download(monkeypatch)
        _install_httpx(monkeypatch, 200, [b"x"])
        raw_url = "https://user:pass@example.com/live?token=secret"
        monkeypatch.setattr(main, "url_comments", {raw_url}, raising=False)
        assert not main.direct_download_stream(
            "http://cdn.example/live.flv", str(tmp_path / "out.flv"), "主播", raw_url, "花椒直播"
        )
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        assert events[1]["reason"] == "disabled"
        assert "user:pass" not in events[0]["url"]
        assert "secret" not in events[0]["url"]
        assert "example.com" in events[0]["url"]

    def test_non_200_emits_no_recording_events(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_direct_download(monkeypatch)
        _install_httpx(monkeypatch, 403, [])
        assert not main.direct_download_stream(
            "http://cdn.example/live.flv", str(tmp_path / "out.flv"), "主播", "https://www.huajiao.com/1", "花椒直播"
        )
        assert _read_events(event_root) == []

    @pytest.mark.parametrize(
        ("disk_limited", "recording_enabled", "expected"),
        [(True, True, "disk_space_limit"), (False, False, "stopped")],
    )
    def test_stop_reason_mapping(
        self,
        event_root: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        disk_limited: bool,
        recording_enabled: bool,
        expected: str,
    ) -> None:
        _prime_direct_download(monkeypatch)
        _install_httpx(monkeypatch, 200, [b"x"])
        monkeypatch.setattr(main, "disk_limited", disk_limited, raising=False)
        monkeypatch.setattr(main, "recording_enabled", recording_enabled, raising=False)
        monkeypatch.setattr(main, "exit_recording", True, raising=False)
        assert not main.direct_download_stream(
            "http://cdn.example/live.flv", str(tmp_path / "out.flv"), "主播", "https://www.huajiao.com/1", "花椒直播"
        )
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        assert events[1]["reason"] == expected


class TestCheckSubprocessEvents:
    def test_emits_started_and_completed_with_pid(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_check_subprocess(monkeypatch, _make_popen([0], rc=0, pid=4242))
        out = tmp_path / "out.ts"
        out.write_bytes(b"x" * 2048)
        result = main.check_subprocess("主播", "https://www.huya.com/1", ["ffmpeg", "-i", "x", str(out)], "TS")
        assert result is False
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        started, stopped = events
        assert started["backend"] == "ffmpeg" and started["backend_pid"] == 4242
        assert started["output_path"] == str(out) and started["format"] == "TS"
        assert stopped["reason"] == "completed" and stopped["return_code"] == 0
        assert stopped["backend_pid"] == 4242

    def test_emits_disabled_reason_on_comment(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_check_subprocess(monkeypatch, _make_popen([None], rc=0, pid=4242))
        url = "https://www.huya.com/1"
        monkeypatch.setattr(main, "url_comments", {url}, raising=False)
        assert main.check_subprocess("主播", url, ["ffmpeg", "-i", "x", str(tmp_path / "out.ts")], "TS") is True
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        assert events[1]["reason"] == "disabled"

    def test_emits_backend_error_with_return_code(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_check_subprocess(monkeypatch, _make_popen([1], rc=1, pid=4242))
        assert not main.check_subprocess(
            "主播", "https://www.huya.com/1", ["ffmpeg", "-i", "x", str(tmp_path / "out.ts")], "TS"
        )
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        assert events[1]["reason"] == "backend_error" and events[1]["return_code"] == 1

    def test_zero_byte_output_is_backend_error(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _prime_check_subprocess(monkeypatch, _make_popen([0], rc=0, pid=4242))
        assert not main.check_subprocess(
            "主播", "https://www.huya.com/1", ["ffmpeg", "-i", "x", str(tmp_path / "out.ts")], "TS"
        )
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["recording_started", "recording_stopped"]
        assert events[1]["reason"] == "backend_error" and events[1]["return_code"] == 0


class TestStartRecordEvents:
    def test_live_emits_monitoring_started_and_room_live(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        url = "https://live.douyin.com/123"
        _prime_start_record(
            monkeypatch, tmp_path, {"is_live": True, "anchor_name": "主播", "title": "", "actual_quality": None}
        )
        main.start_record(("原画", url, "主播"), 1)
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["room_monitoring_started", "room_live"]
        assert events[0]["url"] == url and events[0]["quality"] == "原画"
        assert events[1]["platform"] == "抖音直播" and events[1]["anchor"] == "主播"

    def test_offline_emits_room_waiting_with_retry_and_next_check(
        self, event_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        url = "https://live.douyin.com/456"
        _prime_start_record(
            monkeypatch, tmp_path, {"is_live": False, "anchor_name": "主播", "title": "", "actual_quality": None}
        )
        main.start_record(("原画", url, "主播"), 2)
        events = _read_events(event_root)
        assert [e["event"] for e in events] == ["room_monitoring_started", "room_waiting"]
        waiting = events[1]
        assert waiting["url"] == url and waiting["anchor"] == "主播"
        assert isinstance(waiting["retry_after"], int) and waiting["retry_after"] > 0
        next_check = datetime.datetime.fromisoformat(waiting["next_check"])
        assert next_check.tzinfo is not None


class TestShutdownLifecycleEvents:
    def _reset_shutdown_state(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(main, "exit_recording", False, raising=False)
        monkeypatch.setattr(main, "_shutdown_requested", threading.Event(), raising=False)
        monkeypatch.setattr(main, "_shutdown_lock", threading.Lock(), raising=False)
        monkeypatch.setattr(main, "_shutdown_reason", None, raising=False)
        monkeypatch.setattr(main, "_runtime_stopping_emitted", False, raising=False)
        monkeypatch.setattr(main, "_runtime_stopped_emitted", False, raising=False)
        monkeypatch.setattr(main, "_shutdown_control_server", None, raising=False)

    def test_signal_reason_mapping(self) -> None:
        assert main._signal_shutdown_reason(signal.SIGINT) == "signal_sigint"
        assert main._signal_shutdown_reason(signal.SIGTERM) == "signal_sigterm"
        if hasattr(signal, "SIGBREAK"):
            assert main._signal_shutdown_reason(signal.SIGBREAK) == "signal_sigbreak"

    def test_request_graceful_shutdown_keeps_first_reason(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self._reset_shutdown_state(monkeypatch)
        main.request_graceful_shutdown("external_request")
        main.request_graceful_shutdown("signal_sigint")
        assert main._shutdown_requested.is_set()
        assert main.exit_recording is True
        assert main._shutdown_reason == "external_request"

    def test_lifecycle_events_versioned_and_deduplicated(
        self, event_root: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._reset_shutdown_state(monkeypatch)
        main._emit_runtime_stopping("external_request")
        main._emit_runtime_stopping("signal_sigint")
        main._emit_runtime_stopped("external_request")
        main._emit_runtime_stopped("signal_sigint")
        events = _read_events(event_root)
        assert [event["event"] for event in events] == ["runtime_stopping", "runtime_stopped"]
        stopping, stopped = events
        assert stopping["runtime_events_version"] == "2.1"
        assert stopping["reason"] == "external_request"
        assert stopping["runtime_pid"] == main.os.getpid()
        assert stopped["runtime_events_version"] == "2.1"
        assert stopped["reason"] == "external_request"
        assert stopped["status"] == "completed"

    def test_safe_exit_emits_stopping_then_stopped(self, event_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self._reset_shutdown_state(monkeypatch)
        monkeypatch.setattr(main, "color_obj", MagicMock(), raising=False)
        monkeypatch.setattr(main, "_shutdown_postprocess_executor", lambda: None, raising=False)
        monkeypatch.setattr(main, "cleanup_all_ffmpeg_processes", lambda: None, raising=False)
        import src.async_http as async_http

        monkeypatch.setattr(async_http, "close_all_clients_sync", lambda: None)
        with pytest.raises(SystemExit) as excinfo:
            main.safe_exit(signal.SIGINT, None)
        assert excinfo.value.code == 0
        events = _read_events(event_root)
        assert [event["event"] for event in events] == ["runtime_stopping", "runtime_stopped"]
        assert events[0]["reason"] == "signal_sigint"
        assert events[1]["reason"] == "signal_sigint"
        assert events[1]["status"] == "completed"
