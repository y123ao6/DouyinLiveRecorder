# -*- coding: utf-8 -*-
# src/cdn_host_pin.py 的回归锁：上游 totootao 973e5c4（快手源站 CDN 节点探测 + /etc/hosts 固定）
# 的适配验证。全部用 tmp_path 下的假 hosts 文件与替身 socket/subprocess，绝不写真实 /etc/hosts、
# 不发真实 DNS 查询、不启动真实 ffmpeg；main 侧接线单独验证「仅快手 + 直连」才触发探测。
#
# 变异验证锚点：
#   - 去掉「先写 hosts 再探测」顺序（先探测后写）→ test_pins_then_probes_then_keeps_first_working 红；
#   - 全部候选失败后不清 hosts/缓存 → test_all_candidates_fail_restores_hosts 红；
#   - 去掉缓存 TTL 判定 → test_cache_hit_skips_reprobe 红；
#   - main 接线去掉 platform == "快手直播" 或 proxy_address 门控 → test_pin_helper_only_for_kuaishou_direct 红；
#   - DNS 响应不校事务号/QR/RCODE → test_parse_dns_a_response_rejects_invalid_responses 红。

import ast
import struct
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

import src.cdn_host_pin as cdn_host_pin

_REPO_ROOT = Path(__file__).resolve().parent.parent
_KUAISHOU_URL = "https://tx-origin.pull.yximgs.com/live/abc.flv?k=1"
_KUAISHOU_HOST = "tx-origin.pull.yximgs.com"


def _write_fake_hosts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, initial: str = "127.0.0.1 localhost\n") -> Path:
    hosts_file = tmp_path / "hosts"
    hosts_file.write_text(initial, encoding="utf-8")
    monkeypatch.setattr(cdn_host_pin, "_HOSTS_PATH", str(hosts_file))
    monkeypatch.setattr(cdn_host_pin, "_hosts_supported", lambda: True)
    monkeypatch.setattr(cdn_host_pin, "_pin_cache", {})
    return hosts_file


def _dns_response(
    txid: int,
    question_host: str,
    answers: list[tuple[int, bytes]],
    flags: int = 0x8180,
    ancount: int | None = None,
) -> bytes:
    # answers 每项 = (rtype, rdata)；name 统一用指向 question 起始处（偏移 12）的压缩指针 0xC00C
    qname = b"".join(bytes([len(part)]) + part.encode("ascii") for part in question_host.split(".") if part) + b"\x00"
    header = struct.pack(">HHHHHH", txid, flags, 1, ancount if ancount is not None else len(answers), 0, 0)
    body = qname + struct.pack(">HH", 1, 1)
    for rtype, rdata in answers:
        body += b"\xc0\x0c" + struct.pack(">HHIH", rtype, 1, 60, len(rdata)) + rdata
    return header + body


def _a_answer(ip: str) -> tuple[int, bytes]:
    return 1, bytes(int(part) for part in ip.split("."))


class _FakeUdpSocket:
    # 记录发送内容并按给定响应/对端回包，用于 _dns_query_a 的替身
    def __init__(self, responder: Any, peer: tuple[str, int]) -> None:
        self._responder = responder
        self._peer = peer
        self.sent: list[tuple[bytes, tuple[str, int]]] = []
        self.closed = False

    def settimeout(self, _timeout: float) -> None:
        pass

    def sendto(self, data: bytes, addr: tuple[str, int]) -> None:
        self.sent.append((data, addr))

    def recvfrom(self, _size: int) -> tuple[bytes, tuple[str, int]]:
        data = self._responder(self.sent[-1][0])
        return data, self._peer

    def close(self) -> None:
        self.closed = True


def test_non_posix_returns_url_without_touching_hosts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path)
    monkeypatch.setattr(cdn_host_pin, "_hosts_supported", lambda: False)

    def _must_not_collect(_host: str) -> list[str]:
        raise AssertionError("非 POSIX 平台不得进入节点收集")

    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", _must_not_collect)
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL]) == _KUAISHOU_URL
    assert hosts_file.read_text(encoding="utf-8") == "127.0.0.1 localhost\n"


@pytest.mark.parametrize(
    "url",
    ["http://1.2.3.4/live.flv", "http://[2001:db8::1]/live.flv", "http://[::bad]/live.flv"],
)
def test_ip_literals_and_invalid_urls_are_returned_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str
) -> None:
    _write_fake_hosts(monkeypatch, tmp_path)

    def _must_not_collect(_host: str) -> list[str]:
        raise AssertionError("IP 字面量/非法 URL 不得进入节点收集")

    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", _must_not_collect)
    assert cdn_host_pin.pin_available_cdn_host(url, ["ffmpeg", "-i", url]) == url


def test_pins_then_probes_then_keeps_first_working(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1", "10.0.0.2"])
    probe_hosts: list[str] = []
    probe_cmds: list[list[str]] = []

    def _probe(cmd: list[str]) -> bool:
        probe_cmds.append(cmd)
        # 探测时 hosts 必须已经写入当前候选（先写后探）；第一个候选判坏、第二个判好
        probe_hosts.append(hosts_file.read_text(encoding="utf-8"))
        return "10.0.0.2" in hosts_file.read_text(encoding="utf-8")

    monkeypatch.setattr(cdn_host_pin, "_probe_ok", _probe)
    probe_cmd = ["ffmpeg", "-i", _KUAISHOU_URL]
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, probe_cmd) == _KUAISHOU_URL

    assert probe_cmds == [probe_cmd, probe_cmd], "探测命令必须原样转交（尾参由 _probe_ok 自己追加）"
    assert f"10.0.0.1 {_KUAISHOU_HOST} # direct-ipv4" in probe_hosts[0]
    assert f"10.0.0.2 {_KUAISHOU_HOST} # direct-ipv4" in probe_hosts[1]
    assert f"10.0.0.1 {_KUAISHOU_HOST}" not in probe_hosts[1], "换候选时旧标记行必须被剥掉"
    hosts_text = hosts_file.read_text(encoding="utf-8")
    assert hosts_text.count("# direct-ipv4") == 1
    assert f"10.0.0.2 {_KUAISHOU_HOST} # direct-ipv4" in hosts_text
    assert "127.0.0.1 localhost" in hosts_text, "原有 hosts 内容必须保留"
    assert cdn_host_pin._pin_cache[_KUAISHOU_HOST][0] == "10.0.0.2"


def test_cache_hit_skips_reprobe_and_missing_pin_reprobes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path)
    collect_calls: list[str] = []

    def _collect(host: str) -> list[str]:
        collect_calls.append(host)
        return ["10.0.0.9"]

    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", _collect)
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: True)
    probe_cmd = ["ffmpeg", "-i", _KUAISHOU_URL]
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, probe_cmd)
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, probe_cmd)
    assert len(collect_calls) == 1, "TTL 内且 hosts 条目仍在时必须直接走缓存"

    # 外部把 hosts 覆盖回原样（容器重建 / 管理员重置）：缓存不能掩盖固定已失效，必须重探
    hosts_file.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, probe_cmd)
    assert len(collect_calls) == 2
    assert f"10.0.0.9 {_KUAISHOU_HOST} # direct-ipv4" in hosts_file.read_text(encoding="utf-8")


def test_expired_cache_retries_previous_node_first(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path)
    monkeypatch.setattr(cdn_host_pin, "_pin_cache", {_KUAISHOU_HOST: ("10.0.0.2", 0.0)})
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1", "10.0.0.2"])
    pinned_during_probe: list[str] = []

    def _probe(_cmd: list[str]) -> bool:
        pinned_during_probe.append(hosts_file.read_text(encoding="utf-8"))
        return True

    monkeypatch.setattr(cdn_host_pin, "_probe_ok", _probe)
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL])
    assert len(pinned_during_probe) == 1
    assert "10.0.0.2" in pinned_during_probe[0], "缓存过期后应先复测上次可用节点，而不是从最小 IP 重来"


def test_all_candidates_fail_restores_hosts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    original = "127.0.0.1 localhost\n# keep me\n"
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path, initial=original)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1", "10.0.0.2"])
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: False)
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL])
    assert hosts_file.read_text(encoding="utf-8") == original
    assert _KUAISHOU_HOST not in cdn_host_pin._pin_cache


def test_no_candidates_leaves_hosts_untouched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    original = "127.0.0.1 localhost\n"
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path, initial=original)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: [])
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: pytest.fail("无候选时不得探测"))
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL]) == _KUAISHOU_URL
    assert hosts_file.read_text(encoding="utf-8") == original


def test_hosts_write_failure_degrades_without_probing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    original = "127.0.0.1 localhost\n"
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path, initial=original)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1"])

    def _deny(_host: str, _ipv4: str) -> None:
        raise PermissionError("read-only /etc/hosts")

    monkeypatch.setattr(cdn_host_pin, "_set_hosts_pin", _deny)
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: pytest.fail("写 hosts 失败后不得探测"))
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL]) == _KUAISHOU_URL
    assert hosts_file.read_text(encoding="utf-8") == original


def test_missing_hosts_file_degrades_without_probing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cdn_host_pin, "_HOSTS_PATH", str(tmp_path / "no-such-hosts"))
    monkeypatch.setattr(cdn_host_pin, "_hosts_supported", lambda: True)
    monkeypatch.setattr(cdn_host_pin, "_pin_cache", {})
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1"])
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: pytest.fail("/etc/hosts 不可读时不得探测"))
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL]) == _KUAISHOU_URL


def test_unexpected_exception_restores_hosts_and_returns_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    original = "127.0.0.1 localhost\n"
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path, initial=original)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1"])

    def _boom(_cmd: list[str]) -> bool:
        raise RuntimeError("boom")

    monkeypatch.setattr(cdn_host_pin, "_probe_ok", _boom)
    assert cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL]) == _KUAISHOU_URL
    assert hosts_file.read_text(encoding="utf-8") == original, "探测抛异常时也必须清掉本工具写入的 hosts 条目"


def test_cleanup_on_exit_removes_pins_and_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    original = "127.0.0.1 localhost\n"
    hosts_file = _write_fake_hosts(monkeypatch, tmp_path, initial=original)
    monkeypatch.setattr(cdn_host_pin, "_collect_ipv4_candidates", lambda _host: ["10.0.0.1"])
    monkeypatch.setattr(cdn_host_pin, "_probe_ok", lambda _cmd: True)
    cdn_host_pin.pin_available_cdn_host(_KUAISHOU_URL, ["ffmpeg", "-i", _KUAISHOU_URL])
    assert cdn_host_pin._pin_cache
    cdn_host_pin._cleanup_hosts_pins()
    assert hosts_file.read_text(encoding="utf-8") == original
    assert cdn_host_pin._pin_cache == {}


def test_hosts_helpers_only_touch_own_marker_lines() -> None:
    base = "127.0.0.1 localhost\n9.9.9.9 tx-origin.pull.yximgs.com\n8.8.8.8 x-tx-origin.pull.yximgs.com # direct-ipv4\n"
    with_pin = cdn_host_pin._render_hosts_with_pin(base, _KUAISHOU_HOST, "10.0.0.1")
    assert "10.0.0.1 tx-origin.pull.yximgs.com # direct-ipv4" in with_pin
    assert "9.9.9.9 tx-origin.pull.yximgs.com" in with_pin, "管理员手写的同名 hosts 行不得被删"
    assert "8.8.8.8 x-tx-origin.pull.yximgs.com # direct-ipv4" in with_pin, "按整词匹配，不得误删相似域名标记"
    # 幂等：再写一次不得出现两行标记
    again = cdn_host_pin._render_hosts_with_pin(with_pin, _KUAISHOU_HOST, "10.0.0.2")
    assert again.count("# direct-ipv4") == 2  # 本 host 一行 + 相似域名那一行
    assert "10.0.0.1 tx-origin.pull.yximgs.com" not in again
    restored = cdn_host_pin._render_hosts_without_pin(again, _KUAISHOU_HOST)
    assert "10.0.0.2 tx-origin.pull.yximgs.com" not in restored
    assert "9.9.9.9 tx-origin.pull.yximgs.com" in restored
    assert "8.8.8.8 x-tx-origin.pull.yximgs.com # direct-ipv4" in restored


def test_build_dns_a_query_encodes_header_and_qname() -> None:
    query = cdn_host_pin._build_dns_a_query("a.b.example", 0x1234)
    txid, flags, qdcount, ancount, nscount, arcount = struct.unpack(">HHHHHH", query[:12])
    assert (txid, flags, qdcount, ancount, nscount, arcount) == (0x1234, 0x0100, 1, 0, 0, 0)
    assert query[12:] == b"\x01a\x01b\x07example\x00\x00\x01\x00\x01"


def test_parse_dns_a_response_collects_only_a_records() -> None:
    txid = 0x4321
    data = _dns_response(
        txid,
        _KUAISHOU_HOST,
        [
            (5, b"\xc0\x0c"),  # CNAME 指向同一名字，必须跳过（rdlen=2 的数据不能当 IP 读）
            _a_answer("10.1.2.3"),
            _a_answer("10.1.2.4"),
        ],
    )
    assert cdn_host_pin._parse_dns_a_response(data, txid) == {"10.1.2.3", "10.1.2.4"}


def test_parse_dns_a_response_rejects_invalid_responses() -> None:
    txid = 0x1111
    valid = _dns_response(txid, _KUAISHOU_HOST, [_a_answer("10.1.2.3")])
    assert cdn_host_pin._parse_dns_a_response(b"short", txid) == set()
    assert cdn_host_pin._parse_dns_a_response(valid, txid + 1) == set(), "事务号不匹配必须丢包"
    not_response = _dns_response(txid, _KUAISHOU_HOST, [_a_answer("10.1.2.3")], flags=0x0100)
    assert cdn_host_pin._parse_dns_a_response(not_response, txid) == set(), "QR=0 的查询报文不是响应"
    rcode_error = _dns_response(txid, _KUAISHOU_HOST, [], flags=0x8183)
    assert cdn_host_pin._parse_dns_a_response(rcode_error, txid) == set(), "RCODE!=0 必须按失败处理"
    truncated = valid[:-2]
    assert cdn_host_pin._parse_dns_a_response(truncated, txid) == set(), "截断响应不得解析出节点"
    truncated_question = valid[:14]
    assert cdn_host_pin._parse_dns_a_response(truncated_question, txid) == set()


def test_dns_query_a_uses_udp_and_validates_peer(monkeypatch: pytest.MonkeyPatch) -> None:
    txid_seen: list[int] = []

    def _responder(query: bytes) -> bytes:
        txid = struct.unpack(">H", query[:2])[0]
        txid_seen.append(txid)
        return _dns_response(txid, _KUAISHOU_HOST, [_a_answer("10.7.7.7")])

    fake_sock = _FakeUdpSocket(_responder, ("223.5.5.5", 53))
    shim = SimpleNamespace(
        socket=lambda *_a, **_k: fake_sock,
        AF_INET=2,
        SOCK_DGRAM=2,
        inet_ntoa=lambda raw: ".".join(str(b) for b in raw),
    )
    monkeypatch.setattr(cdn_host_pin, "socket", shim)
    assert cdn_host_pin._dns_query_a(_KUAISHOU_HOST, "223.5.5.5") == {"10.7.7.7"}
    assert fake_sock.closed is True
    assert fake_sock.sent[0][1] == ("223.5.5.5", 53)
    assert txid_seen == [struct.unpack(">H", fake_sock.sent[0][0][:2])[0]]

    bad_peer_sock = _FakeUdpSocket(_responder, ("8.8.8.8", 53))
    shim.socket = lambda *_a, **_k: bad_peer_sock
    assert cdn_host_pin._dns_query_a(_KUAISHOU_HOST, "223.5.5.5") == set(), "非目标服务器回包必须丢弃"


def test_collect_candidates_merges_system_and_public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    infos = [(2, 1, 6, "", ("10.0.0.1", 0)), (2, 1, 6, "", ("10.0.0.2", 0))]
    socket_shim = SimpleNamespace(getaddrinfo=lambda *_a, **_k: infos, AF_INET=2, SOCK_STREAM=1)
    monkeypatch.setattr(cdn_host_pin, "socket", socket_shim)

    def _query(_host: str, server: str) -> set[str]:
        if server == "119.29.29.29":
            raise OSError("udp blocked")
        if server == "114.114.114.114":
            raise struct.error("bad packet")
        return {"10.0.0.3", "10.0.0.2"}

    monkeypatch.setattr(cdn_host_pin, "_dns_query_a", _query)
    assert cdn_host_pin._collect_ipv4_candidates(_KUAISHOU_HOST) == ["10.0.0.1", "10.0.0.2", "10.0.0.3"]

    def _failing_getaddrinfo(*_a: Any, **_k: Any) -> list[Any]:
        raise OSError("no resolver")

    socket_shim.getaddrinfo = _failing_getaddrinfo
    monkeypatch.setattr(cdn_host_pin, "socket", socket_shim)
    revoked: list[str] = []

    def _query_public_dns(host: str, server: str) -> set[str]:
        revoked.append(server)
        return {"10.9.9.9"}

    monkeypatch.setattr(cdn_host_pin, "_dns_query_a", _query_public_dns)
    assert cdn_host_pin._collect_ipv4_candidates(_KUAISHOU_HOST) == ["10.9.9.9"]
    assert len(revoked) == 3


def test_probe_ok_appends_null_output_tail_and_handles_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def _run(cmd: list[str], **kwargs: Any) -> Any:
        calls.append({"cmd": cmd, "kwargs": kwargs})
        return SimpleNamespace(returncode=0)

    shim = SimpleNamespace(run=_run, SubprocessError=subprocess.SubprocessError)
    monkeypatch.setattr(cdn_host_pin, "subprocess", shim)
    probe_cmd = ["ffmpeg", "-i", _KUAISHOU_URL]
    assert cdn_host_pin._probe_ok(probe_cmd) is True
    assert calls[0]["cmd"] == [*probe_cmd, "-t", "1", "-f", "null", "-"]
    assert calls[0]["kwargs"]["timeout"] == cdn_host_pin._PROBE_TIMEOUT_SECONDS
    assert calls[0]["kwargs"]["capture_output"] is True
    assert probe_cmd == ["ffmpeg", "-i", _KUAISHOU_URL], "不得原地改写调用方传入的命令列表"

    shim.run = lambda *_a, **_k: SimpleNamespace(returncode=1)
    assert cdn_host_pin._probe_ok(probe_cmd) is False

    def _timeout(cmd: list[str], **_k: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd, 1)

    shim.run = _timeout
    assert cdn_host_pin._probe_ok(probe_cmd) is False

    def _missing(*_a: Any, **_k: Any) -> Any:
        raise FileNotFoundError("ffmpeg")

    shim.run = _missing
    assert cdn_host_pin._probe_ok(probe_cmd) is False


@pytest.fixture(scope="module")
def main_mod() -> ModuleType:
    old_argv = sys.argv[:]
    sys.argv = [str(_REPO_ROOT / "main.py")]
    try:
        import main

        return main
    finally:
        sys.argv = old_argv


def test_pin_helper_only_for_kuaishou_direct(monkeypatch: pytest.MonkeyPatch, main_mod: ModuleType) -> None:
    main_any: Any = main_mod
    calls: list[tuple[str, list[str]]] = []

    def _fake_pin(url: str, cmd: list[str]) -> str:
        calls.append((url, cmd))
        return "REWRITTEN"

    monkeypatch.setattr(main_any, "pin_available_cdn_host", _fake_pin)
    tuning = {
        "rw_timeout": "15000000",
        "analyzeduration": "20000000",
        "probesize": "10000000",
        "bufsize": "8000k",
        "max_muxing_queue_size": "1024",
    }
    headers = {"Referer": "https://live.kuaishou.com/"}

    assert (
        main_any._pin_kuaishou_cdn_host("抖音直播", _KUAISHOU_URL, "UA", tuning, headers, True, None) == _KUAISHOU_URL
    )
    assert (
        main_any._pin_kuaishou_cdn_host("快手直播", _KUAISHOU_URL, "UA", tuning, headers, True, "http://127.0.0.1:8888")
        == _KUAISHOU_URL
    )
    assert calls == [], "非快手平台或走代理时不得触发 /etc/hosts 节点探测"

    result = main_any._pin_kuaishou_cdn_host("快手直播", _KUAISHOU_URL, "UA", tuning, headers, False, None)
    assert result == "REWRITTEN", "探测函数的返回值必须透传给调用方"
    assert len(calls) == 1
    url_arg, probe_cmd = calls[0]
    assert url_arg == _KUAISHOU_URL
    assert probe_cmd[probe_cmd.index("-i") + 1] == _KUAISHOU_URL, "探测命令必须以原 URL 作为输入"
    assert probe_cmd[probe_cmd.index("-rw_timeout") + 1] == "6000000", "探测 rw_timeout 必须压到 6s"
    assert probe_cmd[probe_cmd.index("-bufsize") + 1] == "8000k", "其余网络参数沿用录制档"
    headers_idx = probe_cmd.index("-headers")
    assert "Referer:https://live.kuaishou.com/" in probe_cmd[headers_idx + 1]
    assert "-tls_verify" in probe_cmd and probe_cmd[probe_cmd.index("-tls_verify") + 1] == "0"
    assert "-t" not in probe_cmd, "1 秒 null 输出尾参由 cdn_host_pin 追加，调用方不重复拼"


def test_start_record_calls_kuaishou_pin_helper() -> None:
    # 接线锁：_pin_kuaishou_cdn_host 本身测通了，若 start_record 里的调用被误删则整条链路静默失效
    tree = ast.parse((_REPO_ROOT / "main.py").read_text(encoding="utf-8"))
    start_record = next(
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "start_record"
    )
    called = {
        node.func.id
        for node in ast.walk(start_record)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "_pin_kuaishou_cdn_host" in called


def test_dockerfile_prefers_ipv4_in_gai_conf() -> None:
    # 对应上游 Dockerfile 修复 e7ed462：gai.conf 的 IPv4 优先必须留在运行阶段镜像里
    dockerfile = (_REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "precedence ::ffff:0:0/96 100" in dockerfile
    assert "/etc/gai.conf" in dockerfile
