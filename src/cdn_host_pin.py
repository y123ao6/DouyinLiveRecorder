#!/usr/bin/env python3
# -*- encoding: utf-8 -*-
# 快手源站 CDN 节点探测与 /etc/hosts 固定。
#
# 适配来源：上游 totootao/DouyinLiveRecorder 提交 973e5c4（02109a2 → c237ca7 → 973e5c4
# 三步演进的最终形态；前两步的「URL 内嵌 IP + Host 头」方案已被 973e5c4 废弃）。本模块与
# main 解耦：只接收调用方构造好的 ffmpeg 输入命令做 1 秒实测探测，不 import main。
#
# 为什么需要：快手等平台的部分源站（如 tx-origin.pull.yximgs.com）同时有 A/AAAA 记录且
# IPv6 优先，无 IPv6 出口的机器上 ffmpeg 先连 IPv6 超时后不回退（返回码 146）；同时 CDN
# 按 DNS 地区调度，部分节点按客户端 TLS 指纹做风控，直接拒绝 ffmpeg 握手。把域名解析固定
# 到实测可用的 IPv4 节点（保留域名访问，SNI 与证书校验不变）可同时规避两类问题。
#
# 仅 POSIX（/etc/hosts 可写）时启用；Windows、走代理（由代理侧解析域名）、无写权限时原样
# 返回 URL。探测成功的节点写入 /etc/hosts 并缓存 10 分钟；全部失败则清掉本工具的条目、
# 恢复默认解析。写 /etc/hosts 是进程级副作用：正常退出时经 atexit 清理本进程写入的条目；
# 被强杀时条目残留（与上游一致，下轮探测会先删旧条目再写入）。

import atexit
import ipaddress
import os
import random
import socket
import struct
import subprocess
import threading
import time
from urllib.parse import urlsplit

from loguru import logger

import i18n

# 测试经 monkeypatch 替换 _HOSTS_PATH 到 tmp_path，绝不触碰真实系统文件
_HOSTS_PATH = "/etc/hosts"
_HOSTS_MARKER = "# direct-ipv4"
# 公共 DNS 用于补齐「本机解析器只给一个地区节点」的盲区，覆盖移动/联通/电信等不同线路的 A 记录
_PUBLIC_DNS_SERVERS = ("223.5.5.5", "119.29.29.29", "114.114.114.114")
_CACHE_TTL_SECONDS = 600.0
_DNS_TIMEOUT_SECONDS = 3.0
# 探测命令的 rw_timeout 由调用方压到 6s；这里再兜一层总超时，防节点黑洞拖死录制线程
_PROBE_TIMEOUT_SECONDS = 12.0
# 只拉 1 秒流并以 null muxer 丢弃输出：退出码 0 才代表 ffmpeg 真实拿到了媒体数据
_PROBE_TAIL = ("-t", "1", "-f", "null", "-")

# 所有对 /etc/hosts 的读改写都串行化（多房间线程并发探测不同源站域名时会互相踩写）；
# _probe_lock 串行化整个「选节点 → 写 hosts → 探测」窗口，防止两个线程让同一域名来回改指。
_hosts_lock = threading.Lock()
_probe_lock = threading.Lock()
# host -> (实测可用的 IPv4, 写入时刻 time.time())
_pin_cache: dict[str, tuple[str, float]] = {}


def _hosts_supported() -> bool:
    # 非 POSIX（Windows）没有 /etc/hosts；可写性不在这里检查（写失败时由调用侧降级）。
    return os.name == "posix"


def _is_ip_literal(host: str) -> bool:
    # urlsplit().hostname 已剥掉 IPv6 方括号，直接按 IP 解析即可同时覆盖 v4/v6 字面量
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _strip_host_pins(content: str, host: str) -> list[str]:
    # 只删本工具为该 host 写的标记行：按空白切词比对 host 整词（子串匹配会误删
    # x<host> 这类别的域名或管理员手写行）；非本工具标记的行（含手写的同名 hosts 行）都保留。
    kept: list[str] = []
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == host and _HOSTS_MARKER in line:
            continue
        kept.append(line)
    return kept


def _render_hosts_with_pin(content: str, host: str, ipv4: str) -> str:
    # 幂等：先剥旧标记行再追加，重复写入同一 (host, ip) 不会累积多行
    lines = _strip_host_pins(content, host)
    lines.append(f"{ipv4} {host} {_HOSTS_MARKER}")
    return "\n".join(lines) + "\n"


def _render_hosts_without_pin(content: str, host: str) -> str:
    lines = _strip_host_pins(content, host)
    return "\n".join(lines) + ("\n" if lines else "")


def _read_hosts_locked() -> str:
    # 调用方必须持有 _hosts_lock；读失败直接抛出，由调用侧决定是否降级（不能当空文件覆盖）
    with open(_HOSTS_PATH, "r", encoding="utf-8", errors="ignore") as fp:
        return fp.read()


def _write_hosts_locked(content: str) -> None:
    # 原地覆盖写而不是 tempfile + os.replace：容器里 /etc/hosts 是 runtime bind mount，
    # 换 inode 会 EBUSY/EXDEV；直接 open("w") 写同一 inode 才能生效
    with open(_HOSTS_PATH, "w", encoding="utf-8") as fp:
        fp.write(content)


def _set_hosts_pin(host: str, ipv4: str) -> None:
    with _hosts_lock:
        content = _read_hosts_locked()
        _write_hosts_locked(_render_hosts_with_pin(content, host, ipv4))


def _clear_hosts_pin(host: str) -> None:
    with _hosts_lock:
        content = _read_hosts_locked()
        new_content = _render_hosts_without_pin(content, host)
        if new_content != content:
            _write_hosts_locked(new_content)


def _hosts_has_pin(host: str, ipv4: str) -> bool:
    try:
        with _hosts_lock:
            content = _read_hosts_locked()
    except OSError:
        return False
    for line in content.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == ipv4 and parts[1] == host and _HOSTS_MARKER in line:
            return True
    return False


def _build_dns_a_query(host: str, txid: int) -> bytes:
    # 标准 DNS 查询报文：12 字节头（RD=1、QDCOUNT=1）+ QNAME 标签序列 + QTYPE=A / QCLASS=IN
    labels = b"".join(bytes([len(part)]) + part.encode("ascii") for part in host.split(".") if part)
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    return header + labels + b"\x00" + struct.pack(">HH", 1, 1)


def _skip_dns_name(data: bytes, idx: int) -> int | None:
    # 返回名字字段之后的偏移；压缩指针（0xC0）占 2 字节直接跳过，越界返回 None
    while idx < len(data):
        length = data[idx]
        if length & 0xC0 == 0xC0:
            return idx + 2 if idx + 2 <= len(data) else None
        if length == 0:
            return idx + 1
        idx += length + 1
    return None


def _parse_dns_a_response(data: bytes, txid: int) -> set[str]:
    # 校验事务号、QR=1、RCODE=0 后跳过 question 区，只收 answer 区 rtype=A 的 IPv4 地址；
    # 任何截断/畸形响应按「解析不出」返回空集（伪造或半包不能让调用方误用节点）
    if len(data) < 12:
        return set()
    resp_txid, flags, qdcount, ancount = struct.unpack(">HHHH", data[:8])
    if resp_txid != txid or not (flags & 0x8000) or (flags & 0x000F):
        return set()
    idx = 12
    for _ in range(qdcount):
        next_idx = _skip_dns_name(data, idx)
        if next_idx is None or next_idx + 4 > len(data):
            return set()
        idx = next_idx + 4
    ips: set[str] = set()
    for _ in range(ancount):
        next_idx = _skip_dns_name(data, idx)
        if next_idx is None or next_idx + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[next_idx : next_idx + 10])
        idx = next_idx + 10
        if idx + rdlen > len(data):
            break
        if rtype == 1 and rdlen == 4:
            ips.add(socket.inet_ntoa(data[idx : idx + 4]))
        idx += rdlen
    return ips


def _dns_query_a(host: str, server: str) -> set[str]:
    txid = random.randint(0, 65535)
    query = _build_dns_a_query(host, txid)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(_DNS_TIMEOUT_SECONDS)
        sock.sendto(query, (server, 53))
        data, peer = sock.recvfrom(4096)
    finally:
        sock.close()
    if peer[0] != server:
        return set()
    return _parse_dns_a_response(data, txid)


def _collect_ipv4_candidates(host: str) -> list[str]:
    candidates: set[str] = set()
    try:
        infos = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
        candidates |= {str(info[4][0]) for info in infos}
    except OSError, UnicodeError:
        # 本机解析器失败不阻断：公共 DNS 可能仍能给出候选，全空时调用方保持原 URL
        pass
    for server in _PUBLIC_DNS_SERVERS:
        try:
            candidates |= _dns_query_a(host, server)
        except OSError, ValueError, struct.error:
            pass
    return sorted(candidates)


def _probe_ok(probe_cmd: list[str]) -> bool:
    try:
        result = subprocess.run([*probe_cmd, *_PROBE_TAIL], capture_output=True, timeout=_PROBE_TIMEOUT_SECONDS)
    except OSError, subprocess.SubprocessError:
        # ffmpeg 不存在 / 超时 / 被杀都按「该节点不可用」处理，交给下一个候选
        return False
    return result.returncode == 0


def _cleanup_hosts_pins() -> None:
    # 正常退出（atexit）时清掉本进程写入的条目，避免其它程序长期被指向可能已失效的 CDN 节点；
    # 不取 _probe_lock：退出阶段别的线程可能持锁，取锁会挂住解释器收尾
    hosts = list(_pin_cache)
    _pin_cache.clear()
    for host in hosts:
        try:
            _clear_hosts_pin(host)
        except OSError:
            pass


atexit.register(_cleanup_hosts_pins)


def pin_available_cdn_host(url: str, probe_cmd: list[str]) -> str:
    # 对外唯一入口。probe_cmd 是调用方用 _build_ffmpeg_input_args 构造的输入命令（含 -i <url>，
    # 不含输出参数）；本函数追加 "-t 1 -f null -" 做实测探测。返回原 URL（固定写在 /etc/hosts，
    # 不改 URL 文本），不支持/失败/无候选时同样原样返回，调用方无需分支。
    if not _hosts_supported():
        return url
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return url
    if not host or _is_ip_literal(host):
        return url

    with _probe_lock:
        now = time.time()
        cached = _pin_cache.get(host)
        if cached is not None and now - cached[1] < _CACHE_TTL_SECONDS and _hosts_has_pin(host, cached[0]):
            return url
        try:
            candidates = _collect_ipv4_candidates(host)
            if not candidates:
                return url
            if cached is not None and cached[0] in candidates:
                # 缓存过期但旧节点仍在候选里：优先复测旧节点，避免每次过期都先试一圈坏节点
                candidates = [cached[0]] + [candidate for candidate in candidates if candidate != cached[0]]
            for candidate in candidates:
                try:
                    _set_hosts_pin(host, candidate)
                except OSError as e:
                    # 无写权限（非 root / 只读 fs / 容器受限）时直接放弃固定，不能每候选都撞一次
                    logger.warning(
                        i18n.tr(
                            "写入 /etc/hosts 失败（{err}），跳过快手 CDN 节点固定: {host}",
                            err=type(e).__name__,
                            host=host,
                        )
                    )
                    return url
                if _probe_ok(probe_cmd):
                    _pin_cache[host] = (candidate, now)
                    logger.info(
                        i18n.tr(
                            "快手直播源域名 {host} 已固定到可用 CDN 节点 {candidate}",
                            host=host,
                            candidate=candidate,
                        )
                    )
                    return url
                logger.warning(
                    i18n.tr(
                        "快手直播源域名 {host} 的节点 {candidate} 实测拉流不可用，尝试下一个",
                        host=host,
                        candidate=candidate,
                    )
                )
            _pin_cache.pop(host, None)
            try:
                _clear_hosts_pin(host)
            except OSError:
                pass
            logger.warning(i18n.tr("快手直播源域名 {host} 的候选节点均不可用，恢复默认 DNS 解析", host=host))
            return url
        except Exception as e:
            _pin_cache.pop(host, None)
            try:
                _clear_hosts_pin(host)
            except OSError:
                pass
            logger.warning(
                i18n.tr(
                    "快手直播源 CDN 节点探测异常（{type_name}: {e}），沿用原 URL: {host}",
                    type_name=type(e).__name__,
                    e=e,
                    host=host,
                )
            )
            return url
