# -*- coding: utf-8 -*-
# CODE_REVIEW_2026-12-26 整改回归锁：覆盖 S-01 / M-02 / M-03 / M-10 / M-16 / M-18 / M-20 / M-22 / M-23 及
# L-04 / L-05 / L-06 的最小反向用例。所有用例离线、不依赖 DNS/外网；涉及平台的用例只桩掉 async_req 网络层。

import email.message
import importlib.util
import struct
import time
import urllib.request
from pathlib import Path
from typing import Any, cast

import pytest

from src import async_http, spider, sync_http, ui_icons, web_config
from src import danmaku_monitor as dm

ROOT = Path(__file__).resolve().parent.parent


def _load_script(module_name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(module_name, ROOT / "scripts" / filename)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    ("func_name", "url"),
    [
        ("get_bigo_stream_url", "https://bigo.tv.evil.com/share/123"),
        ("get_liveme_stream_url", "https://evil.example.com/share/1"),
        ("get_huajiao_stream_url", "https://evil.example.com/x/AAAA"),
        ("get_shopee_stream_url", "https://evil.example.com/share?session=1"),
        ("get_jd_stream_url", "https://evil.example.com/n/x"),
    ],
)
async def test_s01_untrusted_first_request_never_carries_cookie(
    monkeypatch: pytest.MonkeyPatch, func_name: str, url: str
) -> None:
    calls: list[dict[str, Any]] = []

    async def fake_req(*args: object, **kwargs: Any) -> str:
        calls.append(dict(cast_headers(kwargs.get("headers"))))
        return ""

    async def fake_js(*args: object, **kwargs: object) -> dict[str, str]:
        return {"lm_s_sign": "x", "tongdun_black_box": "x", "os": "ios"}

    def cast_headers(value: object) -> dict[str, str]:
        return dict(value) if isinstance(value, dict) else {}

    monkeypatch.setattr(spider, "async_req", fake_req)
    monkeypatch.setattr(spider.utils, "run_js_async", fake_js)
    _ = await getattr(spider, func_name)(url, cookies="SESSION=SECRET")
    assert calls, f"{func_name} 应至少发出一次首请求"
    assert "Cookie" not in calls[0], f"{func_name} 向非官方域首请求携带了 Cookie: {calls[0]}"


async def test_s01_official_platform_host_still_carries_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    async def fake_req(*args: object, **kwargs: Any) -> str:
        headers = kwargs.get("headers")
        calls.append(dict(headers) if isinstance(headers, dict) else {})
        return '{"data":{"nick_name":"n","alive":0}}'

    monkeypatch.setattr(spider, "async_req", fake_req)
    _ = await spider.get_bigo_stream_url("https://www.bigo.tv/en/123", cookies="SESSION=SECRET")
    assert calls and calls[0].get("Cookie") == "SESSION=SECRET"


async def test_s01_async_req_entry_rejects_internal_target_before_sending(monkeypatch: pytest.MonkeyPatch) -> None:
    acquired: list[str] = []

    async def record_acquire(*args: object, **kwargs: object) -> object:
        acquired.append("acquired")
        raise RuntimeError("internal target must be rejected before client acquisition")

    monkeypatch.setattr(async_http, "_acquire_client", record_acquire)
    assert await async_http.async_req("http://127.0.0.1:6379/") == ""
    # 不能只断言返回空串（异常被 async_req 外层 except 吞掉也会返回 ""），必须断言根本没进获取客户端分支
    assert acquired == [], "入口内网闸被拆除后仍会走到 _acquire_client"


def test_m03_sync_http_strips_credentials_on_cross_origin_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync_http, "_redirect_hop_rejection_reason", lambda _url: None)
    handler = cast(Any, sync_http._HopGuardRedirectHandler())
    request = urllib.request.Request(
        "https://a.example/x",
        headers={"Authorization": "Bearer SECRET", "X-Api-Key": "KEY", "User-Agent": "ua"},
    )
    response_headers = email.message.Message()
    redirected = handler.redirect_request(request, None, 302, "Found", response_headers, "https://b.example/y")
    assert redirected is not None
    header_names = {name.lower() for name in redirected.headers}
    assert "authorization" not in header_names
    assert "x-api-key" not in header_names
    assert "user-agent" in header_names
    # 同源跳转不剥头
    same_origin = handler.redirect_request(request, None, 302, "Found", response_headers, "https://a.example/z")
    assert same_origin is not None
    assert "Authorization" in same_origin.headers


def test_m10_web_port_rejects_out_of_range() -> None:
    web_config.validate_config_target("Web", "web_port", "65535")
    with pytest.raises(ValueError):
        web_config.validate_config_target("Web", "web_port", "999999")
    with pytest.raises(ValueError):
        web_config.validate_config_target("Web", "web_port", "0")


def test_m16_ico_without_payload_is_rejected() -> None:
    header = b"\x00\x00\x01\x00" + struct.pack("<H", 2)
    entries = struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, 0, 0) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, 0, 0)
    assert ui_icons.validate_icon_bytes(header + entries).code == "not_ico"
    # 三子句各自的负样本：仅造零长负载只覆盖第一子句，后两子句被删仍会绿
    for bytes_in_res, image_offset in ((32, 0), (32, 10000)):
        bad_entries = struct.pack("<BBBBHHII", 16, 16, 0, 0, 1, 32, bytes_in_res, image_offset) + struct.pack(
            "<BBBBHHII", 0, 0, 0, 0, 1, 32, 32, 38
        )
        payload = b"x" * 64
        assert ui_icons.validate_icon_bytes(header + bad_entries + payload).code == "not_ico", (
            f"bytes_in_res={bytes_in_res} image_offset={image_offset} 应被负载边界校验拒绝"
        )


def test_m18_ignore_files_cover_config_credentials_and_uploads() -> None:
    for name in (".gitignore", ".dockerignore"):
        patterns = {
            line.strip()
            for line in (ROOT / name).read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        }
        for pattern in ("config/*.ini", "config/icons/", "config/fonts/"):
            assert pattern in patterns, f"{name} 缺少排除模式 {pattern}"


def test_m20_danmaku_backoff_hard_cap_stops_appending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = str(tmp_path / "dm.jsonl")
    Path(path).write_bytes(b"x" * 25)
    monkeypatch.setattr(dm, "_ROTATE_BYTES", 10)
    monkeypatch.setattr(dm, "_ROTATE_HARD_CAP_MIN_BYTES", 1)
    monkeypatch.setattr(dm, "_rotate_backoff_until", {path: time.monotonic() + 300.0})
    monkeypatch.setattr(dm, "_rotate_hard_capped", set())
    files: dict[str, Any] = {}
    dm._append_sidecar_line(files, path, '{"x":1}')
    assert Path(path).stat().st_size == 25, "退避期超过 2x 轮转阈值后仍继续追加"


def test_m22_js_comment_stripper_keeps_string_literals() -> None:
    mod = _load_script("ca_review_probe", "check_annotations.py")
    first = mod.strip_js_comments('const u = "https://cdn.example/a"; render(); // comment')
    second = mod.strip_js_comments('const u = "https://cdn.example/a"; render2(); // comment')
    assert 'const u = "https://cdn.example/a"; render();' in first
    assert first != second, "URL 字符串含 // 时，改逻辑不得被误判为只改注释"


def test_m23_smoke_test_rejects_non_string_url_and_method() -> None:
    mod = _load_script("smoke_review_probe", "smoke_test.py")
    with pytest.raises(ValueError):
        mod._validate_check_item({"url": 123}, 0, "cfg.json")
    with pytest.raises(ValueError):
        mod._validate_check_item({"url": "/", "method": 123}, 0, "cfg.json")
    # 显式 null 按缺省处理，不误伤既有配置
    assert mod._validate_check_item({"url": None}, 0, "cfg.json") == {"url": None}


def test_l04_header_mask_does_not_stop_at_comma() -> None:
    from src import utils

    masked = utils.mask_credentials("Authorization: Bearer abc,defSECRET")
    assert "defSECRET" not in masked
    assert "***" in masked


def test_l04_proxy_rejects_malformed_ipv6_literals() -> None:
    from src.proxy import ProxyInfo

    for bad in ("[gg::zz]", "[::1", "::1]", "gg:gg"):
        with pytest.raises(ValueError):
            ProxyInfo(bad, "8080")


def test_l04_config_url_rejects_backslash_host_confusion() -> None:
    for bad in (r"https://example.com\@127.0.0.1/live", r"https://127.0.0.1\@example.com/live"):
        with pytest.raises(ValueError):
            web_config.validate_room_target(bad)


def test_l04_check_coverage_non_dict_summary_exits_2() -> None:
    mod = _load_script("coverage_l04_probe", "check_coverage.py")
    with pytest.raises(SystemExit) as excinfo:
        mod._percent({"summary": "not-a-dict"})
    assert excinfo.value.code == 2


def test_l05_build_exe_node_zip_rejects_outside_root_member(tmp_path: Path) -> None:
    import zipfile

    import build_exe

    archive = tmp_path / "node.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../evil.txt", "x")
    with pytest.raises(ValueError):
        build_exe._extract_node_zip(archive, tmp_path / "out", "node-v1-win-x64")


def test_l05_stop_recording_vbs_guards_dictionary_add_and_taskkill_rc() -> None:
    text = (ROOT / "StopRecording.vbs").read_bytes().decode("utf-16-le")
    assert "recorderList.Exists(pid)" in text
    assert "allFfmpeg.Exists(pid)" in text
    assert "ffmpegList.Exists(pid)" in text
    # 断言完整可执行语句，而不是只查变量名存在（删掉累加/告警分支仍会满足）
    assert "If rc <> 0 And rc <> 128 Then failedCount = failedCount + 1" in text
    assert "If failedCount > 0 Then" in text
    assert 'rc = objShell.Run("taskkill /f /t /im " & imageName, 0, True)' in text


def test_l06_precommit_excludes_pinned_javascript_and_retry_skips_final_sleep() -> None:
    import yaml

    pre = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = {hook["id"]: hook for repo in pre["repos"] for hook in repo.get("hooks", [])}
    for hook_id in ("trailing-whitespace", "end-of-file-fixer"):
        assert "src/javascript/" in str(hooks[hook_id].get("exclude", "")), (
            f"{hook_id} 须排除字节钉定的 src/javascript/（只数整文件出现次数会被注释凑够）"
        )
    action = yaml.safe_load((ROOT / ".github" / "actions" / "retry" / "action.yml").read_text(encoding="utf-8"))
    run_script = action["runs"]["steps"][0]["run"]
    lines = run_script.splitlines()
    if_idx = next(i for i, line in enumerate(lines) if 'if [ "$attempt" -lt "$RETRY_ATTEMPTS" ]; then' in line)
    else_idx = next(i for i in range(if_idx + 1, len(lines)) if lines[i].strip() == "else")
    assert any(line.strip() == 'sleep "$wait_seconds"' for line in lines[if_idx + 1 : else_idx]), (
        "sleep 必须位于非末次重试的 if 分支内"
    )
