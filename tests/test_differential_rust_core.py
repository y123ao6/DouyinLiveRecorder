# -*- coding: utf-8 -*-
# PyO3 扩展差分测试(规格 docs/rust-acceleration/spec-phase1-url-matching.md §5):
# 同一语料依次喂纯 Python 实现(_dlr_core_mod 置 None)与 Rust 实现(标志为扩展模块),
# 断言逐例一致,锁死双实现漂移。扩展缺失时整文件 skip(规格 §5;登记原因「扩展未编译」,
# 与平台条件性跳过同口径,不违反 pytest 0 警告)。
#
# 语义基准 = 各函数 Python 原体 + 本文件语料;语料含既有回归用例的输入形态、urlsplit
# 3.14 实测角例(2026-11-29 取证:IPvFuture/IPv4 入括号/zone/端口/NFKC)、clean_name 的
# Unicode 重语义样本(ZWJ/旗帜/皮肤色调/保留名/60 码点边界)。
import itertools
import struct
import types
from typing import Any

import pytest

_dlr_core_module: Any = None
try:
    from src import _dlr_core as _dlr_core_module_impl

    _dlr_core_module = _dlr_core_module_impl
    _HAVE_EXT = True
except ImportError:
    _HAVE_EXT = False

pytestmark = pytest.mark.skipif(not _HAVE_EXT, reason="Rust 扩展未编译(降级形态,差分跳过)")


def _call_py(module: Any, func_name: str, *args: Any) -> Any:
    # 基准侧:monkeypatch 派发头标志为 None,函数走纯 Python 原体
    orig = module._dlr_core_mod
    module._dlr_core_mod = None
    try:
        return getattr(module, func_name)(*args)
    finally:
        module._dlr_core_mod = orig


def _call_rust(module: Any, func_name: str, *args: Any) -> Any:
    # 加速侧:标志为扩展模块(与本仓启用形态一致),派发头委托 Rust
    module._dlr_core_mod = _dlr_core_module
    return getattr(module, func_name)(*args)


def _call_matcher_py(matcher_factory: Any, url: str, *args: Any) -> Any:
    # 闭包形态的差分:工厂与闭包**都必须**在标志置 None 的调用窗口内执行——
    # 工厂出窗口返回、闭包出窗口调用,都会走 Rust 路径,退化为 rust-vs-rust 假差分
    # (2026-11-29 变异验证两次实锤的缺陷形态:①只 patch 工厂;②闭包出窗口调用。勿回退)。
    import main

    orig = main._dlr_core_mod
    main._dlr_core_mod = None
    try:
        return matcher_factory(*args)(url)
    finally:
        main._dlr_core_mod = orig


# ---- 共享 URL 语料:host_in_platform_list / host_matches_labels / stream_path_suffix /
# ---- is_recordable_url 四函数共用;含 urlsplit 3.14 实测角例与 SSRF 攻击形态
_URL_CORPUS = [
    # 常规流地址与配置行形态
    "https://live.douyin.com/123456",
    "https://www.huya.com/12345",
    "http://cdn.example.com/live.m3u8",
    "http://cdn.example.com/live.flv?token=abc#frag",
    "rtmp://pull.example.com/live/stream",
    "rtmps://pull.example.com/x",
    "HTTP://A.COM/x",
    "//x",
    "//host/path?query#frag",
    # 前导空白剥离(lstrip C0+space)、尾随空格保留、\t\r\n 全串移除(3.14 实测)
    "  https://a.com/x  ",
    "http://h:\t/x",
    "http://h/x\ty",
    # 端口:空端口 / 前导零 / 0 / 65535 / 越界 / 非数字(3.14 实测)
    "http://host:/",
    "http://h:0080/",
    "http://h:0/",
    "http://h:65535/",
    "http://h:65536/",
    "http://h:999999/",
    "http://h:abc/",
    # userinfo 与多 @(3.14 实测:取最后一个 @ 之后)
    "http://user@h/",
    "http://user:pw@h:99/",
    "http://user@pw@h:99/",
    # IPv6 括号:合法 / zone / IPvFuture / IPv4 入括号 / 非法字面量 / 括号失配(3.14 实测)
    "http://[::1]:8080/x",
    "http://[fe80::1%25eth0]/",
    "http://[fe80::1%eth0]/",
    "http://[::ffff:1.2.3.4]/",
    "http://[v1.x]/",
    "http://[vA.def]/",
    "http://[gg::1]/",
    "http://[1.2.3.4]/",
    "http://[a",
    "http://a]/",
    "http://a[b]/",
    # NFKC 注入形态(\u2100 展开为 a/c,3.14 实测构造期 ValueError)
    "http://exa\u2100mple/",
    # 无 scheme / 非法 scheme 首字符(3.14 实测:1http 整体为 path)
    "live.douyin.com/123",
    "1http://a/",
    "ht tp://a/",
    # 安全防线:file / concat / '-' 前缀 / 裸空白 / 控制字符
    "file:///etc/passwd",
    "file://C:/x",
    "concat:1-2",
    "-i foo",
    "http://h/ x",
    "http://h/\x01",
    "http://h/\x7f",
    # 安全防线:路径携带平台名(准入子串误判形态,SSRF 注释里的攻击面)
    "https://attacker.com/x/douyin.com",
    "https://evilweibo.com/",
    "https://evil3.cn/",
    "https://www.3.cn/",
    # 大小写与全角
    "https://LIVE.DouYin.COM/123",
    "https://h/（x）",
]

_PROXY_ENTRIES_CORPUS = [
    # 对齐 config 默认值形态:不含点号的标签、独立域名、带点号条目、过短条目、空白/斜杠/点包裹
    ["tiktok", "twitch", "shopee", "chzzk", "youtu"],
    ["www.youtube.com", "live.shopee.co", "shp.ee"],
    ["a", "", "  ", "ab"],
    [" https://tiktok.com/ ", ".douyin.", "/youtube/"],
    ["TikTok", "YouTube"],
    None,
    [],
    # 白名单命中但无解析器的形态(历史上 xhslink.com 等)
    ["xhslink.com", "wap.tlclw.com"],
]

_HOST_LABELS_CORPUS = [
    # 每项是一组片段列表,测试里 *labels 展开传入 _match_host(*fragments);
    # 平台分派表片段形态 + 标签边界攻击面(main.py 注释里的 SSRF 用例)
    ["douyin.com", "v.douyin.com"],
    ["live.shopee.co", "shp.ee"],
    ["www.youtube.com", "youtu.be"],
    ["tb.cn", "tbzb.taobao.com", "huodong.m.taobao.com"],
    ["3.cn", "m.jd.com"],
    ["weibo.com"],
    ["3.cn"],
    ["a"],
    ["https://probe.example/", "  .example.  "],
]


@pytest.mark.parametrize("url", _URL_CORPUS)
@pytest.mark.parametrize("entries", _PROXY_ENTRIES_CORPUS)
def test_differential_host_in_platform_list(url: str, entries: list[str] | None) -> None:
    import main

    assert _call_py(main, "_host_in_platform_list", url, entries) == _call_rust(
        main, "_host_in_platform_list", url, entries
    )


@pytest.mark.parametrize("url", _URL_CORPUS)
@pytest.mark.parametrize("labels", _HOST_LABELS_CORPUS)
def test_differential_host_matches_labels(url: str, labels: list[str]) -> None:
    import main

    # 工厂与闭包都在窗口内:见 _call_matcher_py 注释(假差分缺陷形态)
    py_result = _call_matcher_py(main._match_host, url, *labels)
    rust_result = main._match_host(*labels)(url)
    assert py_result == rust_result, f"matcher 分歧: labels={labels!r} url={url!r}"


@pytest.mark.parametrize("url", _URL_CORPUS)
def test_differential_stream_path_suffix(url: str) -> None:
    import main

    assert _call_py(main, "_stream_path_suffix", url) == _call_rust(main, "_stream_path_suffix", url)


@pytest.mark.parametrize("url", _URL_CORPUS)
def test_differential_is_recordable_url(url: str) -> None:
    from src import stream_select as ss

    assert _call_py(ss, "_is_recordable_url", url) == _call_rust(ss, "_is_recordable_url", url)


# contains_url 语料:配置行「画质字段 vs 网址」判别,含 _URL_PATTERN 边界形态
_CONTAINS_URL_CORPUS = [
    "https://live.douyin.com/123456",
    "www.huya.com/12345",
    "http://a.b.c",
    "原画,https://live.douyin.com/1,主播名",
    "蓝光8M",
    "主播名",
    "a.b",
    "https://",
    "ftp://a.b",
    "xhttps://a.b",
    "https://a.b/c/d/e?x=1#f",
    "",
    "  https://a.b  ",
]


@pytest.mark.parametrize("string", _CONTAINS_URL_CORPUS)
def test_differential_contains_url(string: str) -> None:
    from src import stream_select as ss

    assert _call_py(ss, "contains_url", string) == _call_rust(ss, "contains_url", string)


# clean_name 语料:Unicode 重语义样本为主(规格 §4.2:ZWJ/旗帜/皮肤色调/变体选择子),
# 外加保留名、全角、控制字符、60 码点边界(中文/混合/恰好 60/恰好 61)
_CLEAN_NAME_CORPUS = [
    "主播小美",
    "CON",
    "CON.txt",
    "PRN",
    "COM1",
    "LPT9",
    "a&b",
    "（全角）括号",
    "auxiliary",  # 保留名前缀但非整段,不得误改名
    "con",  # 小写保留名:upper 后命中
    "blank\u3000space",  # 全角空格 isspace 形态
    "ctrl\x01char",
    "del\x7fchar",
    # emoji 家族(规格 §4.2 高发差异点:ZWJ 组合 / 旗帜 / 皮肤色调 / 变体选择子)
    "主播\u2764\ufe0f🔥",
    "家庭\U0001f468\u200d\U0001f469\u200d\U0001f467\u200d\U0001f466",
    "旗帜\U0001f1e9\U0001f1f0",
    "肤色\U0001f44d\U0001f3fb",
    "文本\u00a0不断行空格",
    # 截断边界:60 码点整 / 61 触发截断 / 中文长名
    "a" * 60,
    "a" * 61,
    "名" * 60,
    "名" * 61,
    "混a合" * 15 + "尾",
    "",
    "   ",
    "&&&",
    "...",
]


@pytest.mark.parametrize("text", _CLEAN_NAME_CORPUS)
def test_differential_clean_name(text: str) -> None:
    from src import stream_select as ss

    # 双侧都经生产派发头(main.rstr / main.clean_emoji 以相同实参传给 Rust)
    assert _call_py(ss, "clean_name", text) == _call_rust(ss, "clean_name", text)


# get_quality_code:全档位 + 蓝光细粒度 + 未知回退
_QUALITY_CORPUS = [
    "原画",
    "蓝光",
    "蓝光30M",
    "蓝光20M",
    "蓝光8M",
    "蓝光4M",
    "超清",
    "高清",
    "标清",
    "流畅",
    "蓝光4m",  # 大小写敏感:不在表内回退 OD
    "蓝光2M",
    "",
    "OD",
]


@pytest.mark.parametrize("qn", _QUALITY_CORPUS)
def test_differential_get_quality_code(qn: str) -> None:
    from src import stream_select as ss

    assert _call_py(ss, "get_quality_code", qn) == _call_rust(ss, "get_quality_code", qn)


# 分派表差分:全部平台解析器 matcher(生产闭包)在同一 URL 上双实现结果逐一一致——
# 闭包经派发头读 main._dlr_core_mod,monkeypatch 该标志即切换其内层实现(静态锁
# test_every_platform_host_matches_without_scheme 的差分版,覆盖 _match_host 全量标签)
def test_differential_platform_matchers_consistency(monkeypatch: pytest.MonkeyPatch) -> None:
    import main

    matchers = [m for m, _ in main._PLATFORM_RESOLVERS]
    for m in matchers:
        for url in _URL_CORPUS:
            monkeypatch.setattr(main, "_dlr_core_mod", None)
            py_result = m(url)
            monkeypatch.setattr(main, "_dlr_core_mod", _dlr_core_module)
            rust_result = m(url)
            assert py_result == rust_result, f"matcher 分歧: {url!r}"


def test_differential_core_version_matches_project() -> None:
    import tomllib
    from pathlib import Path

    from src import _dlr_core

    # crate 版本跟随主仓 pyproject version(规格 §2 注):错位说明发版清单漏同步
    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    version = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    assert _dlr_core.core_version() == version


# ---- SSRF 同域判定族差分(_registrable_domain / _is_same_probe_scope) ----
# 两函数决定「派生跳是否沿用原请求头(含 Cookie)」,判错即凭据外泄面,故逐例双实现比对。
# 语料含:公共后缀表逐条、退位边界、IPv4 字面量形态、标签数 1~5、urlsplit 异常面
# (非法括号主机名必须**原样抛 ValueError**,静默降级成 False 会让调用方少剥一次 Cookie)。

_REGISTRABLE_CORPUS = [
    # 常规与退位边界
    "a.b.example.com",
    "a.b.c.example.com",
    "a.b.c.d.example.com",
    "example.com",
    "a.b",
    "a",
    "",
    ".",
    "..",
    "...",
    "a..b.c",
    ".a.b.c",
    "a.b.c.",
    # 公共后缀表命中(末两段是公共后缀 → 退前三段;三段时返回 "")
    "a.example.co.kr",
    "a.b.example.co.kr",
    "example.co.kr",
    "co.kr",
    "a.example.co.uk",
    "a.b.example.co.uk",
    "a.example.com.cn",
    "a.b.example.com.cn",
    "y.com.cn",
    "a.b.co.jp",
    "b.co.jp",
    "a.b.com.au",
    "b.com.au",
    # 大小写:注册域不做小写化(调用方先 lower 过 host)
    "A.B.EXAMPLE.COM",
    "a.b.CO.KR",
    # IPv4 字面量形态(命中 _IPV4_HOST_PATTERN → 返回 "")
    "1.2.3.4",
    "12.34.56.78",
    "123.456.789.0",
    "999.999.999.999",
    "0.0.0.0",
    "255.255.255.255",
    "1.2.3",
    "1.2.3.4.5",
    "0000.1.2.3",
    "1234.2.3.4",
    "1.2.3.4.",
    ".1.2.3.4",
    "1.2.3.4a",
    "a1.2.3.4",
    "1.2.3.4:80",
    "1.2.3.4/24",
    "1.2.3.4 ",
    " 1.2.3.4",
    "1.2.3.4\n",
    # 非 ASCII 主机名:派发头的 isascii 闸使其回退原体,两侧必然一致(锁住回退路径本身)
    "１２.３.４.５",
    "١.٢.٣.٤",
    "éxample.com",
    "日本.co.jp",
]

# urlsplit 异常面:非法括号主机名在 Python 原体里抛 ValueError 且**不捕获**,
# 一路冒到 _probe_hls_segment 的 except Exception(按「列表可达」处理)。
# 扩展侧必须原样抛出同样的 ValueError —— 降级成 False 会让调用方少剥一次 Cookie。
_SAME_SCOPE_CORPUS = [
    # 同 host / 同注册域 / 跨注册域
    ("https://a.example.com/x.m3u8", "https://b.example.com/y.ts"),
    ("https://a.example.com/x", "https://a.example.com/y"),
    ("https://a.example.co.kr/x", "https://b.example.co.kr/y"),
    ("https://a.example.co.kr/x", "https://evil.co.kr/y"),
    ("https://example.com/a", "https://evil.com/b"),
    ("https://a.b.c.example.com/x", "https://d.e.example.com/y"),
    ("https://a.com/x", "https://A.COM/y"),
    ("https://a.com/x", "https://a.com:8080/y"),
    ("https://a.com/x", "//a.com/y"),
    ("https://user:pw@a.com/x", "https://a.com/y"),
    ("https://a.example.com./x", "https://b.example.com./y"),
    ("https://1.2.3.4/x", "https://5.6.7.8/y"),
    ("https://1.2.3.4/x", "https://1.2.3.4/y"),
    # 空 / 无 host
    ("", "https://a.com/x"),
    ("https://a.com/x", ""),
    ("", ""),
    ("file:///etc/passwd", "https://a.com/x"),
    ("https://a.com/x", "file:///etc/passwd"),
    ("a.example.com/x", "https://a.com/y"),
    # 前导/尾随空白与被 urlsplit 移除的 \t\r\n
    ("  https://a.com/x  ", "https://a.com/y"),
    ("https://a.com/x\t", "https://a.com/y"),
    ("https://a.com/x\n", "https://a.com/y"),
    # 端口边界
    ("https://a.com:/x", "https://a.com/y"),
    ("https://a.com:99999/x", "https://a.com/y"),
    ("https://a.com:0/x", "https://a.com/y"),
    # 合法括号主机名
    ("http://[::1]/x", "http://[::1]/y"),
    ("http://[::ffff:127.0.0.1]/x", "http://[::ffff:127.0.0.1]/y"),
    ("http://[1:2:3:4:5:6:7:8]/x", "http://[1:2:3:4:5:6:7:8]/y"),
    ("http://[fe80::1%25eth0]/x", "http://[fe80::1%25eth0]/y"),
    ("http://[v1.a]/x", "https://a.com/y"),
    ("http://[0:0:0:0:0:ffff:1.2.3.4]/x", "https://a.com/y"),
    ("http://[::1]:/x", "https://a.com/y"),
    # 非法括号主机名:必须抛 ValueError(消息逐字对齐 CPython)
    ("http://[gg::1]/x", "https://a.com/y"),
    ("https://a.com/x", "http://[gg::1]/y"),
    ("http://[1.2.3.4]/x", "https://a.com/y"),
    ("http://[::1/x", "https://a.com/y"),
    ("http://::1]/x", "https://a.com/y"),
    ("http://[fe80::1%]/x", "https://a.com/y"),
    ("http://[v]/x", "https://a.com/y"),
    ("http://[vX.y]/x", "https://a.com/y"),
    ("http://[1:2:3:4:5:6:7:8:9]/x", "https://a.com/y"),
    ("http://[::1::2]/x", "https://a.com/y"),
    ("http://[:::1]/x", "https://a.com/y"),
    ("http://[::ffff:1.2.3.4.5]/x", "https://a.com/y"),
    ("http://[1.2.3.4.5]/x", "https://a.com/y"),
    ("http://[ ]/x", "https://a.com/y"),
    ("http://[::1]x/y", "https://a.com/y"),
    ("http://a[::1]/x", "https://a.com/y"),
    # NFKC 注入防线(非 ASCII → 派发头回退原体,两侧一致)
    ("http://exam\u2100ple.com/x", "https://a.com/y"),
    ("http://a\u2100b/c", "https://a.com/y"),
]


@pytest.mark.parametrize("host", _REGISTRABLE_CORPUS)
def test_differential_registrable_domain(host: str) -> None:
    from src import stream_select as ss

    assert _call_py(ss, "_registrable_domain", host) == _call_rust(ss, "_registrable_domain", host)


@pytest.mark.parametrize("pair", _SAME_SCOPE_CORPUS)
def test_differential_is_same_probe_scope(pair: tuple[str, str]) -> None:
    from src import stream_select as ss

    base_url, derived_url = pair

    # 异常面按「类型 + 消息」双实现比对:只比返回值会把「静默降级成 False」误判成一致
    def _capture(mod_flag: Any) -> tuple[str, str]:
        orig = ss._dlr_core_mod
        ss._dlr_core_mod = mod_flag
        try:
            return ("ok", repr(ss._is_same_probe_scope(base_url, derived_url)))
        except Exception as exc:  # noqa: BLE001 —— 差分要同时比对异常类型与消息
            return (type(exc).__name__, str(exc))
        finally:
            ss._dlr_core_mod = orig

    assert _capture(None) == _capture(_dlr_core_module), f"分歧: {pair!r}"


# 公共后缀表两侧集合必须相等:改任一侧而漏同步另一侧时本条转红
def test_differential_two_level_suffix_table_parity() -> None:
    from src import _dlr_core
    from src import stream_select as ss

    for suffix in ss._TWO_LEVEL_PUBLIC_SUFFIXES:
        host = f"a.b.{suffix}"
        assert _call_py(ss, "_registrable_domain", host) == _call_rust(ss, "_registrable_domain", host)
    # 反向:扩展侧对全部 134 条都应判为公共后缀(用四段形态让退位结果可观测)
    for suffix in ss._TWO_LEVEL_PUBLIC_SUFFIXES:
        host = f"a.b.{suffix}"
        assert _dlr_core.registrable_domain(host) == f"b.{suffix}"


# ---- P1: 虎牙 Tars 高层解码差分(_dlr_core.decode_hy_push) ----
# 语义基准 = src/platforms/huya.py::decode_message 的 Python 原体路径(_dlr_core_mod 置 None)。
# 双侧都经生产 HuyaDanmaku.decode_message 驱动(不在测试里重写解码规则),比较 emit 的语义元组;
# 畸形帧另断言扩展侧直接调用抛 ValueError(Python 原体残留的 IndexError/struct.error 属已登记遗留,
# 平台侧 except Exception 对两者一视同仁)。语料覆盖官方编码帧、tag>=15 扩展 tag、嵌套
# LIST/MAP/STRUCT/SIMPLE_LIST、未知 uri/非推送帧、截断前缀、负长度/越界/未知 type。


def _tars_int_field(value: int, tag: int) -> bytes:
    # 用生产编码器造字段字节,不在测试里手写 Tars 长度/头编码(避免把解码器的假设复制进语料)
    from src.platforms._tars import TarsOutputStream

    out = TarsOutputStream()
    out.write_int(value, tag)
    return out.to_bytes()


def _tars_string_field(value: str, tag: int) -> bytes:
    # 生产编码器自动选 STRING1/STRING4(>255 字节走 STRING4),语料借此覆盖两种长度域
    from src.platforms._tars import TarsOutputStream

    out = TarsOutputStream()
    out.write_string(value, tag)
    return out.to_bytes()


def _tars_bytes_field(value: bytes, tag: int) -> bytes:
    # write_bytes 落 SIMPLE_LIST(元素类型头 + 自描述整数长度),覆盖官方字节数组形态
    from src.platforms._tars import TarsOutputStream

    out = TarsOutputStream()
    out.write_bytes(value, tag)
    return out.to_bytes()


def _tars_struct(tag: int, body: bytes) -> bytes:
    # STRUCT_BEGIN 头 = (tag<<4)|10,STRUCT_END = 11(见 src/platforms/_tars.py 常量)
    return bytes([(tag << 4) | 10]) + body + bytes([11])


def _hy_chat_msg(
    nick: str,
    content: str,
    font_color: int,
    *,
    bullet_extra: bytes = b"",
    nick_raw: bytes | None = None,
    content_raw: bytes | None = None,
) -> bytes:
    # HYMessage 平铺字段:tag0 userInfo 结构体(nick 在 tag2) + tag3 内容 + tag6 bulletFormat(颜色 tag0)
    # nick_raw/content_raw 允许注入非法 UTF-8 字节,用来差分 bytes.decode(errors="ignore") 语义
    nick_field = (
        bytes([(2 << 4) | 6, len(nick_raw)]) + nick_raw if nick_raw is not None else _tars_string_field(nick, 2)
    )
    content_field = (
        bytes([(3 << 4) | 6, len(content_raw)]) + content_raw
        if content_raw is not None
        else _tars_string_field(content, 3)
    )
    sender = _tars_struct(0, nick_field)
    bullet = _tars_struct(6, _tars_int_field(font_color, 0) + bullet_extra)
    return sender + content_field + bullet


def _hy_push_message(uri: int, msg: bytes) -> bytes:
    # HYPushMessage:tag1 uri + tag2 msg(字节串);uri=1400 弹幕 / 8006 在线人数
    return _tars_int_field(uri, 1) + _tars_bytes_field(msg, 2)


def _hy_ws_cmd(cmd_type: int, push_data: bytes) -> bytes:
    # 外层 WSCmd:tag0 cmdType + tag1 推送载荷;decode_message 只处理 cmdType==7
    return _tars_int_field(cmd_type, 0) + _tars_bytes_field(push_data, 1)


def _hy_chat_frame(nick: str, content: str, font_color: int, **kwargs: Any) -> bytes:
    # 三层完整帧:WSCmd(cmdType=7) -> HYPushMessage(uri=1400) -> HYMessage
    return _hy_ws_cmd(7, _hy_push_message(1400, _hy_chat_msg(nick, content, font_color, **kwargs)))


# 官方编码的弹幕推送(与 tests/test_huya_tars_simple_list.py 同一帧,含 LIST 的变体同源):
# 该帧的长度域是官方 tars_dart 的「自描述整数域」布局,独立于本仓编码器,防「两边一起错」
_OFFICIAL_CHAT_PUSH = bytes.fromhex(
    "00071d00002d0c1105782d0000250a013039260ce6b58be8af95e794a8e688b70b3609e4bda0e5a5bde591806a0200ffffff0b"
)
_OFFICIAL_CHAT_PUSH_WITH_LIST = bytes.fromhex(
    "00071d0000320c1105782d00002a0a013039260ce6b58be8af95e794a8e688b70b3609e4bda0e5a5bde591806a020000ff0069000100010b"
)

# 嵌套容器/扩展 tag 语料:bulletFormat 内追加(按 tag 升序)MAP(4) / LIST(5) / 嵌套 STRUCT(7) /
# SIMPLE_LIST(8) / 扩展 tag(16, tag==15 由下一字节替换)。解析器读完 fontColor 后由
# finish_struct 逐字段跳过它们,用于证明 _skip/_goto 的递归与 tag>=15 语义两侧一致。
_HY_NESTED_EXTRA = (
    bytes([(4 << 4) | 8])
    + _tars_int_field(1, 0)
    + _tars_int_field(7, 0)
    + _tars_string_field("v", 1)
    + bytes([(5 << 4) | 9])
    + _tars_int_field(2, 0)
    + bytes([0x00, 0x01, 0x00, 0x02])
    + _tars_struct(7, bytes([0x00, 0x09]))
    + _tars_bytes_field(b"xyz", 8)
    + bytes([0xF6, 16, 3])
    + b"abc"
)

# 有效帧语料:覆盖官方帧、颜色边界(0/负/超 0xFFFFFF 的格式化)、空字段、非法 UTF-8、
# 嵌套容器与扩展 tag、在线人数、未知 uri、非推送 cmdType、空帧/单字节(缺省读返回 0)
_HY_VALID_FRAMES: list[tuple[str, bytes]] = [
    ("official-chat", _OFFICIAL_CHAT_PUSH),
    ("official-chat-with-list", _OFFICIAL_CHAT_PUSH_WITH_LIST),
    ("chat-basic", _hy_chat_frame("主播", "弹幕内容", 0xFFFFFF)),
    ("chat-zero-color", _hy_chat_frame("a", "b", 0)),
    ("chat-negative-color", _hy_chat_frame("a", "b", -1)),
    ("chat-overflow-color", _hy_chat_frame("a", "b", 0x1234567)),
    ("chat-empty-fields", _hy_chat_frame("", "", 0)),
    ("chat-invalid-utf8", _hy_chat_frame("", "", 0, nick_raw=b"\xff\xfeabc", content_raw=b"ab\xe4\xb8")),
    ("chat-nested-containers-ext-tag", _hy_chat_frame("嵌套", "容器", 0x00FF00, bullet_extra=_HY_NESTED_EXTRA)),
    ("online", _hy_ws_cmd(7, _hy_push_message(8006, _tars_int_field(12345, 0)))),
    ("online-empty-msg", _hy_ws_cmd(7, _hy_push_message(8006, b""))),
    ("unknown-uri", _hy_ws_cmd(7, _hy_push_message(999, b""))),
    ("non-push-cmd", _hy_ws_cmd(1, b"")),
    ("zero-cmd", _hy_ws_cmd(0, b"")),
    ("empty-frame", b""),
    ("one-byte", b"\x00"),
]

# 畸形帧:扩展侧直接调用必须抛 ValueError(不能挂死、不能越界、不能静默成功)。
# 每项对应 CR-03 已记录的真实故障形态:负长度死循环、截断帧 struct.error/IndexError、
# 伪造超大容器 size 空转、未知 type;扩展侧统一收口为 ValueError,平台侧仍只丢包。
_HY_MALFORMED_FRAMES: list[tuple[str, bytes]] = [
    # tag0 STRING1 截断:Python 原体走 _skip 时抛 IndexError,扩展侧 ValueError
    ("tag0-string1-truncated", b"\x06"),
    # 未知 type 14:Python ValueError("Unknown tars type"),扩展侧同语义
    ("tag0-unknown-type", b"\x0e"),
    # tag1 STRING4 负长度:Python _need 拒成 ValueError
    ("tag1-string4-negative", b"\x00\x07" + bytes([(1 << 4) | 7]) + struct.pack(">i", -1) + b"abc"),
    # tag1 STRING4 超大长度:不得按它分配/空转
    ("tag1-string4-huge", b"\x00\x07" + bytes([(1 << 4) | 7]) + struct.pack(">i", 2**31 - 1) + b"abc"),
    # tag1 STRING1 声明 5 字节实到 2 字节:越界拒成 ValueError
    ("tag1-string1-truncated", b"\x00\x07" + bytes([(1 << 4) | 6, 5]) + b"hi"),
    # bulletFormat 内 LIST 伪造 size=1e7:必须立刻拒绝而不是按伪造 size 空转
    (
        "bullet-list-huge-size",
        _hy_chat_frame("a", "b", 0, bullet_extra=bytes([(4 << 4) | 9]) + _tars_int_field(10**7, 0)),
    ),
    # bulletFormat 内未知 type:跳过路径的 Unknown tars type 出口
    (
        "bullet-unknown-type",
        _hy_chat_frame("a", "b", 0, bullet_extra=bytes([(4 << 4) | 14])),
    ),
    # bulletFormat 内 tag==15 扩展 tag 字节缺失:Python 原体 IndexError,扩展侧 ValueError
    (
        "bullet-ext-tag-truncated",
        _hy_ws_cmd(
            7,
            _hy_push_message(
                1400,
                _tars_struct(0, _tars_string_field("a", 2))
                + _tars_string_field("b", 3)
                + bytes([(6 << 4) | 10])
                + _tars_int_field(0, 0)
                + bytes([0xF0]),
            ),
        ),
    ),
]


def _decode_hy_mode(mod_flag: Any, frame: bytes) -> list[tuple[Any, ...]]:
    # 经生产 HuyaDanmaku.decode_message 驱动(异常由平台侧吞掉并记 debug,与线上一致),
    # 用 monkeypatch 语义的临时置旗切换双实现,返回可比较的语义元组列表
    from src.platforms import huya

    emitted: list[tuple[Any, ...]] = []

    def _collect(msg: Any) -> None:
        emitted.append((msg.type.value, msg.user_name, msg.message, msg.data, msg.color))

    orig = huya._dlr_core_mod
    huya._dlr_core_mod = mod_flag
    try:
        client = huya.HuyaDanmaku(on_message=_collect, on_close=lambda reason: None, on_ready=None)
        client.decode_message(frame)
    finally:
        huya._dlr_core_mod = orig
    return emitted


@pytest.mark.parametrize(("name", "frame"), _HY_VALID_FRAMES, ids=[n for n, _ in _HY_VALID_FRAMES])
def test_differential_huya_tars_decode(name: str, frame: bytes) -> None:
    assert _decode_hy_mode(None, frame) == _decode_hy_mode(_dlr_core_module, frame), f"虎牙帧解码分歧: {name}"


# 正向语义钉定:防止两侧同时退化成「都不 emit」的假绿
@pytest.mark.parametrize(
    ("frame", "expected"),
    [
        (
            _OFFICIAL_CHAT_PUSH,
            [("chat", "测试用户", "你好呀", None, "#FFFFFF")],
        ),
        (
            _OFFICIAL_CHAT_PUSH_WITH_LIST,
            [("chat", "测试用户", "你好呀", None, "#00FF00")],
        ),
        (
            _hy_ws_cmd(7, _hy_push_message(8006, _tars_int_field(42, 0))),
            [("online", "", "", 42, "#FFFFFF")],
        ),
    ],
)
def test_huya_rust_decode_semantics_pinned(frame: bytes, expected: list[tuple[Any, ...]]) -> None:
    assert _decode_hy_mode(_dlr_core_module, frame) == expected


# 截断前缀:任意前缀在双实现下 emit 结果一致且不抛异常(平台侧吞异常语义)
@pytest.mark.parametrize(("name", "frame"), _HY_VALID_FRAMES, ids=[n for n, _ in _HY_VALID_FRAMES])
def test_differential_huya_tars_truncated_prefixes(name: str, frame: bytes) -> None:
    for cut in range(len(frame) + 1):
        prefix = frame[:cut]
        assert _decode_hy_mode(None, prefix) == _decode_hy_mode(_dlr_core_module, prefix), (
            f"截断前缀分歧: {name} cut={cut}"
        )


@pytest.mark.parametrize(("name", "frame"), _HY_MALFORMED_FRAMES, ids=[n for n, _ in _HY_MALFORMED_FRAMES])
def test_huya_rust_malformed_frames_raise_value_error(name: str, frame: bytes) -> None:
    with pytest.raises(ValueError):
        _dlr_core_module.decode_hy_push(frame)
    # 平台侧契约(C5):扩展侧 ValueError 被 decode_message 吸收,不冲出弹幕线程
    assert _decode_hy_mode(_dlr_core_module, frame) == []


# ---- P2: SSRF IP 字面量纯算术子集差分(_dlr_core.ipv4_from_aton) ----
# 语义基准 = stream_select._ipv4_from_aton / web_config._ipv4_from_aton 的 Python 原体路径。
# 两份原体已收敛为同一严格 ASCII 口径(可行性报告 P2),这里同时锁:
# ① 扩展 vs 两侧 Python 原体 ② 两模块互相对齐 ③ 直接调扩展导出。

# 单段语料分类:空/十进制/前导零八进制/0x 十六进制/越界边界/空前缀/双前缀/符号/下划线/
# 空白/非 ASCII 数字/非法字符。后六类锁「收敛后的严格口径」(与 Rust 逐输入一致,不再走
# Python int() 的宽容语义),前几类覆盖 inet_aton 的正常 8/10/16 进制与越界拒绝。
_ATON_PART_CORPUS = [
    # 空段与 0/十进制/边界
    "",
    "0",
    "1",
    "7",
    "8",
    "9",
    "10",
    # 前导零八进制形态(0177=127,08/0178 非法)
    "00",
    "01",
    "07",
    "010",
    "0777",
    "08",
    # 十进制越界与 2^32 边界
    "255",
    "256",
    "999",
    "1000",
    "65535",
    "65536",
    "16777215",
    "16777216",
    "2130706433",
    "4294967295",
    "4294967296",
    # 0x 十六进制形态(大小写、越界、空前缀、双前缀)
    "0x0",
    "0x1",
    "0x7f",
    "0xff",
    "0x100",
    "0X10",
    "0x7f000001",
    "0xffffffff",
    "0x100000000",
    "0x",
    "0X",
    "0x0x1",
    "0x_1",
    # 严格口径拒绝项:符号/下划线/空白/0o/0b/字母/非 ASCII 数字
    "+1",
    "-1",
    "-0",
    "1_0",
    "1__0",
    " 1",
    "1 ",
    "\t1",
    "0o10",
    "0b10",
    "1a",
    "g",
    "１２",
    "١٢",
    "１",
]

# 完整主机语料:单段全集 + 2/3/4 段笛卡尔积(覆盖「非末段须 <=255、末段独占剩余字节」的
# 各段组合)+ 段数越界(5 段)+ 真实 SSRF 缩写形态 + 公网/内网标准点分形态
_ATON_HOST_CORPUS = [
    *_ATON_PART_CORPUS,
    *(".".join(parts) for parts in itertools.product(["1", "0", "255", "256", "0x7f", "0177", "-1"], repeat=2)),
    *(".".join(parts) for parts in itertools.product(["1", "2", "255", "256"], repeat=3)),
    *(".".join(parts) for parts in itertools.product(["1", "2", "3", "4"], repeat=4)),
    "1.2.3.4.5",
    "127.1",
    "127.0.1",
    "0177.0.0.1",
    "0x7f.0.0.1",
    "0x7f000001",
    "2130706433",
    "example.com",
    "1.2.3.4 ",
    " 1.2.3.4",
    "127.0.0.1",
    "10.0.0.5",
    "100.64.0.1",
    "169.254.169.254",
]


def _norm_aton(value: Any) -> Any:
    # IPv4Address 与扩展返回的 u32 归一到同一种可比较形态(int);None 保留 None
    return None if value is None else int(value)


@pytest.mark.parametrize("host", _ATON_HOST_CORPUS)
def test_differential_ipv4_from_aton(host: str) -> None:
    # 五路等式:stream_select 扩展开/关、web_config 扩展开/关、直接调扩展导出必须全部一致
    import main  # noqa: F401  先完整初始化 main，打破 stream_select<->main 的循环导入
    from src import stream_select as ss
    from src import web_config as wc

    ss_py = _norm_aton(_call_py(ss, "_ipv4_from_aton", host))
    ss_rust = _norm_aton(_call_rust(ss, "_ipv4_from_aton", host))
    wc_py = _norm_aton(_call_py(wc, "_ipv4_from_aton", host))
    wc_rust = _norm_aton(_call_rust(wc, "_ipv4_from_aton", host))
    direct = _dlr_core_module.ipv4_from_aton(host)
    assert ss_py == ss_rust == wc_py == wc_rust == direct, f"aton 分歧: {host!r}"


@pytest.mark.parametrize(
    "host",
    ["2130706433", "0177.0.0.1", "127.1", "0x7f.0.0.1", "1.2.3", "1.2.3.4", "example.com", "999.1.1.1", "-1"],
)
def test_differential_ip_literal_end_to_end(host: str) -> None:
    # 端到端:两模块的字面量入口(web_config._parse_ip_literal / stream_select._literal_address)
    # 在扩展开/关两形态下结论一致
    import main  # noqa: F401  先完整初始化 main，打破 stream_select<->main 的循环导入
    from src import stream_select as ss
    from src import web_config as wc

    def _capture(flag: Any) -> tuple[Any, Any]:
        orig_ss, orig_wc = ss._dlr_core_mod, wc._dlr_core_mod
        ss._dlr_core_mod = flag
        wc._dlr_core_mod = flag
        try:
            return (wc._parse_ip_literal(host), ss._literal_address(host))
        finally:
            ss._dlr_core_mod = orig_ss
            wc._dlr_core_mod = orig_wc

    assert _capture(None) == _capture(_dlr_core_module)


# ---- P3: X-Bogus 字节运算差分(_dlr_core.rc4_encrypt / xbogus_base64) ----
# 语义基准 = src/platforms/_xbogus.py::_rc4_encrypt / _encode_base64 的 Python 原体路径。
# 随机源用模块命名空间替身钉定(不触碰 stdlib random 模块本体,遵循测试卫生 R1)。

# key 边界:0/1/127/254(生产 random2 上界)/255/256(取低 8 位回绕)/-1(负数 mod 256)
_RC4_KEYS = [0, 1, 127, 254, 255, 256, -1]
# data 边界:空/单字节/经典明文/全 256 字节值/跨块长度 33/64
_RC4_DATA_CORPUS = [b"", b"\x00", b"Plaintext", bytes(range(256)), b"\xff" * 33, bytes(range(64))]


@pytest.mark.parametrize("key", _RC4_KEYS)
@pytest.mark.parametrize("data", _RC4_DATA_CORPUS)
def test_differential_rc4_encrypt(key: int, data: bytes) -> None:
    # _rc4_encrypt 是原地修改 bytearray:双实现各自在副本上跑,比最终字节串
    from src.platforms import _xbogus as xb

    def _run(flag: Any) -> bytes:
        orig = xb._dlr_core_mod
        xb._dlr_core_mod = flag
        try:
            buf = bytearray(data)
            xb._rc4_encrypt(key, buf)
            return bytes(buf)
        finally:
            xb._dlr_core_mod = orig

    assert _run(None) == _run(_dlr_core_module)


# base64 语料:空输入与余 0/1/2 字节(尾部 '=' 规则的历史 IndexError 面)+ 非 ASCII 字节
_BASE64_CORPUS = [
    b"",
    b"\x00",
    b"a",
    b"ab",
    b"abc",
    b"abcd",
    b"abcde",
    b"\xff",
    b"\xff\xff",
    b"\xff\xff\xff",
    bytes(range(16)),
    "中文".encode(),
    b"\x80\x81\x82\x83\x84",
]


@pytest.mark.parametrize("data", _BASE64_CORPUS)
def test_differential_xbogus_base64(data: bytes) -> None:
    # 同时断言直接调扩展导出与经派发头的 Rust 结果一致(防派发头传错参)
    from src.platforms import _xbogus as xb

    orig = xb._dlr_core_mod
    try:
        xb._dlr_core_mod = None
        py_out = xb._encode_base64(data)
        xb._dlr_core_mod = _dlr_core_module
        rust_out = xb._encode_base64(data)
    finally:
        xb._dlr_core_mod = orig
    assert py_out == rust_out
    assert _dlr_core_module.xbogus_base64(data) == py_out


def _rand_cycle(values: list[int]) -> types.SimpleNamespace:
    # 循环取值替身:每次调用顺序固定,保证扩展开/关两形态消费同一串随机数
    state = {"i": 0}

    def _randint(a: int, b: int) -> int:
        value = values[state["i"] % len(values)]
        state["i"] += 1
        return value

    return types.SimpleNamespace(randint=_randint)


# ms_stub 语料:合法 32 位 hex(全 0/全 f/混合大小写/重复串)+ 长度不足/非 hex/空串(应抛 ValueError)
_XBOGUS_STUB_CORPUS = [
    "0" * 32,
    "f" * 32,
    "0123456789abcdef0123456789abcdef",
    "DEADBEEF" * 4,
    "a" * 31,
    "zz" * 16,
    "",
]


@pytest.mark.parametrize("ms_stub", _XBOGUS_STUB_CORPUS)
def test_differential_generate_xbogus(ms_stub: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # 双实现结果按「(状态, 值)」比较:合法输入比签名字符串,非法输入比异常类型与消息
    from src.platforms import _xbogus as xb

    orig_mod = xb._dlr_core_mod

    def _run(flag: Any) -> tuple[str, Any]:
        xb._dlr_core_mod = flag
        monkeypatch.setattr(xb, "random", _rand_cycle([0, 1, 255, 254, 123, 45]))
        try:
            return ("ok", xb.generate_xbogus(ms_stub, 1))
        except Exception as exc:  # noqa: BLE001 —— 差分要同时比对异常类型与消息
            return (type(exc).__name__, str(exc))

    try:
        py_res = _run(None)
        rust_res = _run(_dlr_core_module)
    finally:
        xb._dlr_core_mod = orig_mod
    assert py_res == rust_res, f"generate_xbogus 分歧: {ms_stub!r}"


# 签名入口语料:真实房间/用户号 + 非 ASCII(UTF-8 多字节)+ 空串 + 含逗号/等号/问号的参数串
_DANMAKU_SIG_CORPUS = [
    ("7383573503129258802", "7383588170770138661"),
    ("1", "2"),
    ("房间号", "用户😀"),
    ("", ""),
    ("room,with=separators", "user&id?x"),
]


@pytest.mark.parametrize(("room_id", "unique_id"), _DANMAKU_SIG_CORPUS)
def test_differential_danmaku_signature(room_id: str, unique_id: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # danmaku_signature 串起「参数拼接 -> md5 -> generate_xbogus」全链路;随机源同样钉定
    from src.platforms import _xbogus as xb

    orig_mod = xb._dlr_core_mod

    def _run(flag: Any) -> str:
        xb._dlr_core_mod = flag
        monkeypatch.setattr(xb, "random", _rand_cycle([7, 200, 0, 254]))
        return xb.danmaku_signature(room_id, unique_id)

    try:
        py_res = _run(None)
        rust_res = _run(_dlr_core_module)
    finally:
        xb._dlr_core_mod = orig_mod
    assert py_res == rust_res
