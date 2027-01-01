// PyO3 扩展:热点函数下沉(M2)。语义唯一基准 = Python 侧同名实现 + 既有测试;
// 每个函数的行为契约见 docs/rust-acceleration/spec-phase1-url-matching.md §4,漂移由
// tests/test_differential_rust_core.py 差分锁死。扩展内禁止 I/O / 日志 / 全局状态(§3.3)。
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use regex::Regex;
use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};
use unicode_normalization::UnicodeNormalization;

// ---------------- 常量:与 Python 侧逐字对齐 ----------------

// 对齐 src/stream_select.py::_ALLOWED_STREAM_SCHEMES
const STREAM_SCHEMES: [&str; 4] = ["http", "https", "rtmp", "rtmps"];
// 对齐 main.py::_PROXY_PLATFORM_MIN_SUFFIX_LEN:过短条目(单字符/空)不参与判定
const PROXY_PLATFORM_MIN_SUFFIX_LEN: usize = 3;
// 对齐 src/stream_select.py::_MAX_NAME_CHARS(文件名长度上限,按字符数非字节)
const MAX_NAME_CHARS: usize = 60;
// 对齐 src/stream_select.py::_WINDOWS_RESERVED_NAMES(4 保留名 + COM1-9 + LPT1-9 = 22)
const WINDOWS_RESERVED_NAMES: [&str; 22] = [
    "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8",
    "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
];
// 对齐 main.py 的画质映射表(未知值回退 "OD")
const QUALITY_CODES: [(&str, &str); 10] = [
    ("原画", "OD"),
    ("蓝光", "BD"),
    ("蓝光30M", "BD30"),
    ("蓝光20M", "BD20"),
    ("蓝光8M", "BD8"),
    ("蓝光4M", "BD4"),
    ("超清", "UHD"),
    ("高清", "HD"),
    ("标清", "SD"),
    ("流畅", "LD"),
];
// 对齐 src/stream_select.py::_URL_PATTERN(contains_url 判据,字面平移)
const URL_PATTERN: &str = r"(https?://)?(www\.)?[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)+(:\d+)?(/.*)?";
// 对齐 src/utils.py::_EMOJI_PATTERN:显式码点范围表,无 Unicode 类别类,regex crate 逐字面等价
const EMOJI_CLASS: &str = "[\u{1F1E0}-\u{1F1FF}\u{1F300}-\u{1F5FF}\u{1F600}-\u{1F64F}\u{1F680}-\u{1F6FF}\u{1F700}-\u{1F77F}\u{1F780}-\u{1F7FF}\u{1F800}-\u{1F8FF}\u{1F900}-\u{1F9FF}\u{1FA00}-\u{1FA6F}\u{1FA70}-\u{1FAFF}\u{2702}-\u{27B0}]+";
// 对齐 clean_name 内的控制字符清除模式(Python: r"[\x00-\x1f\x7f]")
const CONTROL_CLASS: &str = "[\\x00-\\x1f\\x7f]";
// 对齐 urllib.parse::_check_bracketed_host 的 IPvFuture 形(\z 绝对结尾,Rust regex 同名锚)
const IPFUTURE_PATTERN: &str = r"\A[vV][a-fA-F0-9]+\..+\z";

fn url_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(URL_PATTERN).unwrap())
}
fn control_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(CONTROL_CLASS).unwrap())
}
fn emoji_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(EMOJI_CLASS).unwrap())
}
fn ipfuture_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(IPFUTURE_PATTERN).unwrap())
}

// 复刻 Python str.isspace 的字符集:比 Unicode White_Space 多 \x1c-\x1f(文件分隔符),
// 少不了其他成员;is_recordable_url 的空白判定用它而非 char::is_whitespace。
fn py_isspace(c: char) -> bool {
    matches!(
        c,
        '\t' | '\n'
            | '\u{0b}'
            | '\u{0c}'
            | '\r'
            | ' '
            | '\u{1c}'
            | '\u{1d}'
            | '\u{1e}'
            | '\u{1f}'
            | '\u{85}'
            | '\u{a0}'
            | '\u{1680}'
            | '\u{2000}'..='\u{200a}'
            | '\u{2028}'
            | '\u{2029}'
            | '\u{202f}'
            | '\u{205f}'
            | '\u{3000}'
    )
}

// ---------------- urllib.parse.urlsplit 复刻(安全防线子集) ----------------
// 只对齐本仓六个函数消费的行为面:scheme 归一 / netloc 存在性 / hostname(含 zone 保留) /
// port 惰性校验 / 构造期 ValueError 全家(括号失配、IPv4 入括号、非法 IPv6、IPvFuture、
// NFKC 注入)。对照 Python 3.14 Lib/urllib/parse.py:_urlsplit/_splitnetloc/_checknetloc/
// _check_bracketed_netloc/_check_bracketed_host/SplitResult.hostname/.port,逐条平移。
// Err(ValueError) 对应 Python 侧 try/except ValueError 的捕获面。

struct SplitResult {
    scheme: String,
    netloc: Option<String>,
    path: String,
}

// str.partition 语义:按首个分隔符切成 (前段, 是否命中, 后段)
fn partition(s: &str, sep: char) -> (&str, bool, &str) {
    match s.find(sep) {
        Some(i) => (&s[..i], true, &s[i + sep.len_utf8()..]),
        None => (s, false, ""),
    }
}

// str.rpartition 语义:按最后一个分隔符切成 (前段, 是否命中, 后段)
fn rpartition(s: &str, sep: char) -> (&str, bool, &str) {
    match s.rfind(sep) {
        Some(i) => (&s[..i], true, &s[i + sep.len_utf8()..]),
        None => ("", false, s),
    }
}

// urllib.parse._splitnetloc 的索引式内联:netloc 终止于 /?# 三者中最早出现者。
// 返回 netloc 结束位置(切分点),netloc = url[start..delim],余段 = url[delim..]——
// 用索引而非返回子串,避免 rest 借用函数内局部 String 的生命周期问题(E0597)。
fn splitnetloc_delim(url: &str, start: usize) -> usize {
    let mut delim = url.len();
    for c in ['/', '?', '#'] {
        if let Some(i) = url[start..].find(c).map(|i| i + start) {
            if i < delim {
                delim = i;
            }
        }
    }
    delim
}

// ipaddress.ip_address 的 IPv4 分支:四段点分,0-255,前导零非法("0" 本身合法)
fn is_valid_ipv4(s: &str) -> bool {
    let parts: Vec<&str> = s.split('.').collect();
    if parts.len() != 4 {
        return false;
    }
    parts.iter().all(|p| {
        // CPython IPv4Address:每组须全为十进制数字、长度 1-3、无前导零(仅 "0" 允许)
        !p.is_empty()
            && p.len() <= 3
            && p.bytes().all(|b| b.is_ascii_digit())
            && (*p == "0" || !p.starts_with('0'))
            && p.parse::<u16>().map(|v| v <= 255).unwrap_or(false)
    })
}

// ipaddress.IPv6Address 的解析面:单次 "::" 压缩、组 1-4 位十六进制、
// 末组可为 IPv4 嵌入(此时 hex 组 ≤ 6)、可选 %zone(zone 非空、至多一个 %)。
// 角例期望值已实测钉定:空 zone / 双 :: / 组超 4 位 / IPv4 前导零 / 组数 9 均非法。
fn is_valid_ipv6(s: &str) -> bool {
    // zone:至多一个 '%',且 zone 段非空('fe80::1%' 非法,'fe80::1%eth0' 合法)
    let (addr, zone) = match partition(s, '%') {
        (a, true, z) => {
            if z.is_empty() || z.contains('%') {
                return false;
            }
            (a, Some(z))
        }
        (a, false, _) => (a, None),
    };
    let _ = zone; // zone 内容不限(接口名任意),合法即通过
    let addr = addr;
    if addr.contains(":::") {
        return false;
    }
    let has_compression = addr.contains("::");
    // 分左右两组:一次 "::" 切分(若右侧仍有 "::" 则已由 ::: 检查排除;
    // "::x" 形态左侧为空串,"x::" 形态右侧为空串)
    let (left, right) = match addr.find("::") {
        Some(i) => (&addr[..i], &addr[i + 2..]),
        None => (addr, ""),
    };
    if right.contains("::") {
        return false;
    }
    // M-41：空组只在 "::" 压缩边界合法；无压缩段或单冒号首尾/中间出现空组一律非法
    let l_groups: Vec<&str> = if left.is_empty() { Vec::new() } else { left.split(':').collect() };
    if l_groups.iter().any(|g| g.is_empty()) {
        return false;
    }
    let r_groups: Vec<&str> = if right.is_empty() { Vec::new() } else { right.split(':').collect() };
    if r_groups.iter().any(|g| g.is_empty()) {
        return false;
    }
    // IPv4 嵌入只允许出现在末组(压缩形态下右组末组,无压缩形态下左组末组)
    let mut l_groups = l_groups;
    let mut r_groups = r_groups;
    let mut has_ipv4_tail = false;
    if let Some(last) = r_groups.last() {
        if last.contains('.') {
            if !is_valid_ipv4(last) {
                return false;
            }
            has_ipv4_tail = true;
            r_groups.pop();
        }
    } else if !has_compression {
        if let Some(last) = l_groups.last() {
            if last.contains('.') {
                if !is_valid_ipv4(last) {
                    return false;
                }
                has_ipv4_tail = true;
                l_groups.pop();
            }
        }
    }
    if l_groups.iter().any(|g| g.contains('.')) || r_groups.iter().any(|g| g.contains('.')) {
        return false;
    }
    let hex_groups = l_groups.len() + r_groups.len();
    // 合法组数:纯 hex ≤ 8;带 IPv4 尾 ≤ 6(+IPv4 占 2 组)。
    // "::" 压缩隐式引入至少一个零组,故压缩形态要求 hex 组 + 1 ≤ 上限
    //('::1:2:3:4:5:6:7:8' = 8 组 + 零组 = 9 超限,非法)。
    let limit = if has_ipv4_tail { 6 } else { 8 };
    if has_compression {
        if hex_groups + 1 > limit {
            return false;
        }
    } else if hex_groups != limit {
        return false;
    }
    let hex_ok = |g: &str| {
        g.len() >= 1 && g.len() <= 4 && g.bytes().all(|b| b.is_ascii_hexdigit())
    };
    l_groups.iter().all(|g| hex_ok(g)) && r_groups.iter().all(|g| hex_ok(g))
}

// urllib.parse._check_bracketed_host:括号内 host 须为合法 IPv6(可带 zone)或 IPvFuture;
// IPv4 入括号、非法字面量一律 ValueError。
// 错误类型是 String 而非 ():is_same_probe_scope 依赖 urlsplit **原样抛出** CPython 的
// ValueError 消息(见 is_same_probe_scope 注释),只判「是否出错」会把它静默降级成 False,
// 使调用方少剥一次 Cookie。既有六函数全部按 Err(_) 消费,换类型对它们无行为影响。
fn check_bracketed_host(hostname: &str) -> Result<(), String> {
    if hostname.starts_with('v') || hostname.starts_with('V') {
        if ipfuture_re().is_match(hostname) {
            Ok(())
        } else {
            Err("IPvFuture address is invalid".to_string())
        }
    } else if is_valid_ipv6(hostname) {
        Ok(())
    } else if is_valid_ipv4(hostname) {
        Err("An IPv4 address cannot be in brackets".to_string()) // "An IPv4 address cannot be in brackets"
    } else {
        // ipaddress.ip_address() 对既非 v4 也非 v6 的串抛 ValueError,消息用 {address!r}
        Err(format!(
            "{} does not appear to be an IPv4 or IPv6 address",
            py_repr(hostname)
        ))
    }
}

// Python str.__repr__ 的 **ASCII 子集**复刻(调用方以 isascii() 保证输入为 ASCII,
// 非 ASCII 主机名留在 Python 原体处理——见 is_same_probe_scope 的范围注释)。
// 规则:含单引号且不含双引号时用双引号,否则用单引号;反斜杠/制表/换行/回车转义;
// 其余 C0 控制字符与 DEL 转义成 \xNN(Python 用小写十六进制)。
fn py_repr(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || (c as u32) == 0x7f => {
                out.push_str(&format!("\\x{:02x}", c as u32))
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

// urllib.parse._check_bracketed_netloc:与 _hostinfo 同一切分口径
fn check_bracketed_netloc(netloc: &str) -> Result<(), String> {
    let (_, _, hostinfo) = rpartition(netloc, '@');
    let (before_bracket, have_open_br, bracketed) = partition(hostinfo, '[');
    let hostname;
    if have_open_br {
        // 括号前不允许有数据
        if !before_bracket.is_empty() {
            return Err("Invalid IPv6 URL".to_string());
        }
        let (h, _, after_bracket) = partition(bracketed, ']');
        // 括号后、端口分隔符前不允许有数据
        if !after_bracket.is_empty() && !after_bracket.starts_with(':') {
            return Err("Invalid IPv6 URL".to_string());
        }
        hostname = h;
    } else {
        let (h, _, _) = partition(hostinfo, ':');
        hostname = h;
    }
    check_bracketed_host(hostname)
}

// urllib.parse._checknetloc:非 ASCII netloc 做 NFKC 归一防注入(\u2100 展开为 a/c 形)
fn checknetloc(netloc: Option<&str>) -> Result<(), String> {
    let Some(netloc) = netloc else {
        return Ok(());
    };
    if netloc.is_ascii() {
        return Ok(());
    }
    let mut n = netloc.replace('@', "");
    n = n.replace(':', "");
    n = n.replace('#', "");
    n = n.replace('?', "");
    let n2: String = n.nfkc().collect();
    if n == n2 {
        return Ok(());
    }
    if n2.chars().any(|c| "/?#@:".contains(c)) {
        // 消息按 CPython 原文拼接(非 repr):"netloc '" + netloc + "' contains invalid ..."
        return Err(format!(
            "netloc '{netloc}' contains invalid characters under NFKC normalization"
        ));
    }
    Ok(())
}

// urllib.parse._urlsplit 主体。与 Python 版差异面:None netloc 表达为 Option,
// 其余切分顺序(lstrip C0+space → 去 \t\r\n → scheme → netloc+括号校验 → # → ?)逐条平移。
// Err(String) 对应 Python 侧 try/except ValueError 的捕获面,消息逐字对齐 CPython。
fn urlsplit(url: &str) -> Result<SplitResult, String> {
    // WHATWG C0 + space 前导剥离(仅前导,尾随空格保留)
    let url = url.trim_start_matches(|c: char| (c as u32) <= 0x20);
    // \t \r \n 全串移除
    let url: String = url.replace(['\t', '\r', '\n'], "");

    let mut scheme = String::new();
    let mut rest: &str = &url;
    if let Some(i) = url.find(':') {
        if i > 0 {
            let prefix = &url[..i];
            let first = prefix.chars().next().unwrap();
            let scheme_chars_ok = prefix
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || c == '+' || c == '-' || c == '.');
            if first.is_ascii_alphabetic() && scheme_chars_ok {
                scheme = prefix.to_ascii_lowercase();
                rest = &url[i + 1..];
            }
        }
    }

    let mut netloc: Option<String> = None;
    if rest.starts_with("//") {
        let delim = splitnetloc_delim(rest, 2);
        let nl = &rest[2..delim];
        let open = nl.contains('[');
        let close = nl.contains(']');
        if (open && !close) || (close && !open) {
            return Err("Invalid IPv6 URL".to_string()); // Invalid IPv6 URL(括号失配)
        }
        if open && close {
            check_bracketed_netloc(nl)?;
        }
        netloc = Some(nl.to_string());
        rest = &rest[delim..];
    }

    // 先 fragment 后 query(与 Python 顺序一致)
    let rest = match rest.find('#') {
        Some(i) => &rest[..i],
        None => rest,
    };
    let path = match rest.find('?') {
        Some(i) => &rest[..i],
        None => rest,
    };
    checknetloc(netloc.as_deref())?;
    Ok(SplitResult {
        scheme,
        netloc,
        path: path.to_string(),
    })
}

// SplitResult.hostname:hostinfo 取最后一个 @ 之后的 host 段;括号形态剥括号取内层;
// 空段返回 None;zone(% 后段)不参与小写化(Python 分区后仅 lower 前)
fn hostname_of(res: &SplitResult) -> Option<String> {
    let netloc = res.netloc.as_deref()?;
    let (_, _, hostinfo) = rpartition(netloc, '@');
    let (_, have_open_br, bracketed) = partition(hostinfo, '[');
    let raw = if have_open_br {
        let (h, _, _) = partition(bracketed, ']');
        h
    } else {
        let (h, _, _) = partition(hostinfo, ':');
        h
    };
    if raw.is_empty() {
        return None;
    }
    let (head, has_zone, zone) = partition(raw, '%');
    if has_zone {
        Some(format!("{}%{}", head.to_lowercase(), zone))
    } else {
        Some(head.to_lowercase())
    }
}

// SplitResult.port:空端口(None)、非 ASCII 数字或超 0-65535 均为 ValueError
fn port_of(res: &SplitResult) -> Result<Option<u32>, ()> {
    let netloc = match res.netloc.as_deref() {
        Some(n) => n,
        None => return Ok(None),
    };
    let (_, _, hostinfo) = rpartition(netloc, '@');
    let (_, have_open_br, bracketed) = partition(hostinfo, '[');
    let port_str = if have_open_br {
        let (_, _, after) = partition(bracketed, ']');
        let (_, _, p) = partition(after, ':');
        p
    } else {
        let (_, _, p) = partition(hostinfo, ':');
        p
    };
    if port_str.is_empty() {
        return Ok(None);
    }
    // Python: isdigit() and isascii() —— 等价于全 ASCII 数字
    if !port_str.bytes().all(|b| b.is_ascii_digit()) {
        return Err(());
    }
    match port_str.parse::<u32>() {
        Ok(v) if v <= 65535 => Ok(Some(v)),
        _ => Err(()),
    }
}

// ---------------- genericpath._splitext 复刻(平台分流) ----------------
// ntpath 的 altsep='\\'、posixpath 无 altsep;算法逐条平移:ext 从最后一个点起,
// 但跳过首个分隔符后的所有前导点('.m3u8' / '...txt' 无 ext,'a..txt' 有 ext)。
fn split_ext(p: &str) -> (&str, &str) {
    // Python 泛型算法:sepIndex=-1 表示无分隔符,i64 承载该语义
    let mut sep_index: i64 = p.rfind('/').map(|i| i as i64).unwrap_or(-1);
    // ntpath 的 altsep='\\',posixpath 无 altsep
    if cfg!(windows) {
        if let Some(i) = p.rfind('\\') {
            sep_index = sep_index.max(i as i64);
        }
    }
    let dot_index = p.rfind('.');
    if let Some(dot) = dot_index {
        if (dot as i64) > sep_index {
            // 跳过首个分隔符后的所有前导点;出现首个非点字符即取 ext
            let mut filename_index = (sep_index + 1).max(0) as usize;
            while filename_index < dot {
                if !p[filename_index..].starts_with('.') {
                    return (&p[..dot], &p[dot..]);
                }
                filename_index += 1;
            }
        }
    }
    (p, "")
}

// ---------------- PyO3 导出函数 ----------------

// 对齐 main._host_in_platform_list:hostname 小写化 + 条目三段 strip + 子串比对
#[pyfunction]
fn host_in_platform_list(record_url: &str, entries: Option<Vec<String>>) -> bool {
    let Some(entries) = entries.filter(|e| !e.is_empty()) else {
        return false;
    };
    let host = match urlsplit(record_url) {
        Ok(r) => hostname_of(&r).unwrap_or_default(),
        Err(_) => return false,
    };
    if host.is_empty() {
        return false;
    }
    for entry in entries {
        let token = entry
            .trim_matches(py_isspace)
            .trim_matches('/')
            .trim_matches('.')
            .to_lowercase();
        if token.chars().count() < PROXY_PLATFORM_MIN_SUFFIX_LEN {
            continue;
        }
        if host.contains(&token) {
            return true;
        }
    }
    false
}

// 对齐 main._match_host 的内层 _m:标签边界判据(host 等于片段,或等于「标签 + . + 片段」)。
// 标签归一(strip/lower/剥 scheme)留在 Python 侧工厂,本函数只消费已归一标签。
#[pyfunction]
fn host_matches_labels(url: &str, labels: Vec<String>) -> bool {
    let host = match urlsplit(url) {
        Ok(r) => hostname_of(&r).unwrap_or_default(),
        Err(_) => return false,
    };
    if host.is_empty() {
        return false;
    }
    labels.iter().any(|l| host == *l || host.ends_with(&format!(".{l}")))
}

// 对齐 main._stream_path_suffix:urlsplit 取 path,splitext 取末段扩展名并小写化
#[pyfunction]
fn stream_path_suffix(url: &str) -> String {
    match urlsplit(url) {
        Ok(r) => split_ext(&r.path).1.to_lowercase(),
        Err(_) => String::new(),
    }
}

// 对齐 src/stream_select.contains_url
#[pyfunction]
fn contains_url(string: &str) -> bool {
    url_re().is_match(string)
}

// rstr 编译缓存:rstr 是模块级常量(main.py 全库单一取值),但 Regex::new 每次编译 ~20µs,
// 不缓存会让 clean_name 相对 Python 原体回退一个量级(Python re 自带模式缓存)。
// 按原串缓存编译产物;公开 PyO3 函数可收到任意 rstr,故用有界缓存 + Arc 替代 Box::leak,
// 防外部调用传入大量不同模式导致进程级只增不减的内存泄漏（L-02）。
static RSTR_RE_CACHE: OnceLock<Mutex<HashMap<String, Arc<Regex>>>> = OnceLock::new();
const RSTR_RE_CACHE_MAX_ENTRIES: usize = 16;

fn rstr_re(rstr: &str) -> PyResult<Arc<Regex>> {
    let cache = RSTR_RE_CACHE.get_or_init(|| Mutex::new(HashMap::new()));
    let mut guard = cache.lock().expect("rstr 缓存锁中毒");
    if let Some(re) = guard.get(rstr) {
        return Ok(Arc::clone(re));
    }
    let body = translate_char_class(rstr)?;
    let re = Arc::new(
        Regex::new(&body).map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("rstr 翻译失败: {e}")))?,
    );
    if guard.len() >= RSTR_RE_CACHE_MAX_ENTRIES {
        guard.clear();
    }
    guard.insert(rstr.to_string(), Arc::clone(&re));
    Ok(re)
}

// 对齐 src/stream_select.clean_name(参数化 main.rstr / main.clean_emoji,保持调用点签名不变)。
// rstr 形状契约:单个字符类 "[ ... ]",内部转义按 Python 身份转义语义(\X → 字面 X)翻译;
// 形状不符时抛 RuntimeError —— rstr 是模块级常量,差分测试锁其形态,改形态须同步本翻译器。
#[pyfunction]
fn clean_name(input_text: &str, rstr: &str, clean_emoji: bool) -> PyResult<String> {
    let rstr_re = rstr_re(rstr)?;

    // 步骤顺序与 Python 逐条对齐,不得调换(截断/strip 的先后影响结果)
    let mut cleaned: String = rstr_re.replace_all(input_text.trim_matches(py_isspace), "_").into_owned();
    cleaned = cleaned.trim_matches('_').to_string();
    cleaned = control_re().replace_all(&cleaned, "_").into_owned();
    cleaned = cleaned.trim_matches('_').to_string();
    cleaned = cleaned.replace('（', "(").replace('）', ")");
    if clean_emoji {
        cleaned = emoji_re().replace_all(&cleaned, "_").into_owned();
        cleaned = cleaned.trim_matches('_').to_string();
    }
    cleaned = cleaned.replace('&', "_");
    // Windows 保留设备名:按第一个点切基础名,改名后接回原扩展名(CON.txt → CON_.txt)。
    // partition 第二元素是「是否命中」标志;Python partition 的中段语义:命中为 "."、未命中为 ""
    let (head, has_dot, tail) = partition(&cleaned, '.');
    let dot = if has_dot { "." } else { "" };
    let head_upper = head.to_uppercase();
    if WINDOWS_RESERVED_NAMES.contains(&head_upper.as_str()) {
        cleaned = format!("{head}_{dot}{tail}");
    }
    // 超长截断按字符数(Python len = 码点数,char count 同口径),截断后补 strip
    if cleaned.chars().count() > MAX_NAME_CHARS {
        cleaned = cleaned.chars().take(MAX_NAME_CHARS).collect();
        cleaned = cleaned.trim_matches('_').to_string();
    }
    if cleaned.is_empty() {
        Ok("空白昵称".to_string())
    } else {
        Ok(cleaned)
    }
}

// 把 Python re 单字符类翻译为 regex crate 等价类:
// ① Python 身份转义(\: \/ \* 等对非字母数字的转义)在 regex crate 是错误,剥掉反斜杠;
// ② 类内 regex 特殊字符(] \ ^ -)按类上下文转义;③ 其余字符字面保留(含全角)。
fn translate_char_class(rstr: &str) -> PyResult<String> {
    let inner = rstr
        .strip_prefix('[')
        .and_then(|s| s.strip_suffix(']'))
        .ok_or_else(|| {
            pyo3::exceptions::PyRuntimeError::new_err(
                "rstr 形状超出契约:预期单个字符类 [ ... ]",
            )
        })?;
    let mut out = String::from("[");
    let mut chars = inner.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\\' {
            // Python 身份转义:\<非字母数字> → 字面字符;字母数字转义(\d \w 等)不支持
            match chars.next() {
                Some(e) if !e.is_alphanumeric() => out.push_str(&escape_class_char(e)),
                Some(e) => {
                    return Err(pyo3::exceptions::PyRuntimeError::new_err(format!(
                        "rstr 含不支持的转义序列: \\{e}"
                    )))
                }
                None => {
                    return Err(pyo3::exceptions::PyRuntimeError::new_err(
                        "rstr 以裸反斜杠结尾",
                    ))
                }
            }
        } else {
            out.push_str(&escape_class_char(c));
        }
    }
    out.push(']');
    Ok(out)
}

// regex crate 字符类上下文的特殊字符(嵌套类 [ 亦须转义),其余字面保留
fn escape_class_char(c: char) -> String {
    match c {
        '\\' | ']' | '[' | '^' | '-' => format!("\\{c}"),
        _ => c.to_string(),
    }
}

// 对齐 src/stream_select.get_quality_code:静态映射,未知回退 "OD"
#[pyfunction]
fn get_quality_code(qn: &str) -> String {
    for (zh, code) in QUALITY_CODES {
        if zh == qn {
            return code.to_string();
        }
    }
    "OD".to_string()
}

// 对齐 src/stream_select._is_recordable_url:防 ffmpeg 选项注入的安全防线。
// 步骤顺序敏感:先拒空串/'-' 前缀/裸空白与控制字符,再 urlsplit(构造期 ValueError → False),
// 再惰性取 port(非法 → False),最后 scheme 白名单 + netloc 非空。
#[pyfunction]
fn is_recordable_url(url: &str) -> bool {
    if url.is_empty() || url.starts_with('-') {
        return false;
    }
    if url.chars()
        .any(|c| py_isspace(c) || (c as u32) < 0x20 || (c as u32) == 0x7f)
    {
        return false;
    }
    let parts = match urlsplit(url) {
        Ok(r) => r,
        Err(_) => return false,
    };
    if port_of(&parts).is_err() {
        return false;
    }
    STREAM_SCHEMES.contains(&parts.scheme.as_str())
        && parts.netloc.as_deref().is_some_and(|n| !n.is_empty())
}

// ---------------- SSRF 同域判定族(_registrable_domain / _is_same_probe_scope) ----------------
// 范围约束:**只服务 ASCII 主机名**。两处 Unicode 语义随 CPython 版本漂移,静态复刻无法同时
// 对齐本仓支持的 3.14/3.15,故非 ASCII 输入由 Python 侧派发头回退原体(见 stream_select.py):
//   ① _IPV4_HOST_PATTERN 的 \d 是 Unicode Nd —— 实测零位段数 3.14=76 / 3.15=77(2026-12-12);
//   ② str.lower() 的 final-sigma 上下文规则('ΑΣ' → 'ας')同属版本敏感面。
// 纯 ASCII 下 \d 即 [0-9]、lower() 即 ASCII 小写,语义封闭可差分证明。

// 对齐 src/stream_select.py::_TWO_LEVEL_PUBLIC_SUFFIXES(134 条,升序;取向保守:
// 漏登记只多剥一次 Cookie,错登记才是凭据外泄,故宁可多列)。与 Python 侧集合相等由
// 差分测试锁死,改一侧必须同步另一侧。
const TWO_LEVEL_PUBLIC_SUFFIXES: [&str; 134] = [
    "ac.cn", "ac.id", "ac.jp", "ac.th", "ac.uk", "co.id",
    "co.il", "co.in", "co.jp", "co.ke", "co.kr", "co.nz",
    "co.th", "co.tz", "co.uk", "co.za", "com.ae", "com.ar",
    "com.at", "com.au", "com.bd", "com.be", "com.bg", "com.bh",
    "com.bo", "com.br", "com.ch", "com.cn", "com.co", "com.cy",
    "com.cz", "com.de", "com.dk", "com.ec", "com.eg", "com.es",
    "com.fi", "com.fr", "com.gr", "com.hk", "com.hr", "com.hu",
    "com.ie", "com.is", "com.it", "com.jo", "com.kw", "com.lb",
    "com.lk", "com.lu", "com.mt", "com.mx", "com.my", "com.ng",
    "com.nl", "com.no", "com.np", "com.om", "com.pe", "com.ph",
    "com.pk", "com.pl", "com.pt", "com.py", "com.qa", "com.ro",
    "com.rs", "com.ru", "com.sa", "com.se", "com.sg", "com.sk",
    "com.tr", "com.tw", "com.ua", "com.uy", "com.ve", "com.vn",
    "edu.au", "edu.br", "edu.cn", "edu.hk", "edu.sg", "firm.in",
    "go.jp", "go.kr", "gov.au", "gov.br", "gov.cn", "gov.hk",
    "gov.uk", "idv.tw", "in.th", "ltd.uk", "me.uk", "ne.jp",
    "ne.kr", "net.au", "net.br", "net.cn", "net.hk", "net.in",
    "net.my", "net.nz", "net.ph", "net.sg", "net.tr", "net.tw",
    "net.uk", "net.vn", "or.id", "or.jp", "or.kr", "or.th",
    "org.au", "org.br", "org.cn", "org.hk", "org.in", "org.my",
    "org.nz", "org.ph", "org.sg", "org.tr", "org.tw", "org.uk",
    "org.vn", "org.za", "pe.kr", "plc.uk", "re.kr", "sch.uk",
    "web.id", "web.za",
];

// 对齐 _IPV4_HOST_PATTERN.fullmatch:判「是不是点分四段字面量」,命中即返回 ""
// (让调用方走 host 全等比较的保守分支,避免 example.com / evil.com 被误判同域)。
// 用 \A...\z 而非 ^...$:Python fullmatch 要求整串匹配,`1.2.3.4\n` 实测不匹配,
// 而 Rust 的 $ 默认也允许尾随换行,故必须钉 \z。
fn ipv4_host_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"\A\d{1,3}(?:\.\d{1,3}){3}\z").unwrap())
}

// 对齐 src/stream_select.py::_registrable_domain。末两段命中公共后缀表时退到前三段;
// 三段时退位后与「末两段比较」等价,返回 "" 让调用方走剥 Cookie 的保守分支。
#[pyfunction]
fn registrable_domain(host: &str) -> String {
    if ipv4_host_re().is_match(host) {
        return String::new();
    }
    let labels: Vec<&str> = host.split('.').collect();
    let n = labels.len();
    if n < 3 {
        return String::new();
    }
    let last2 = labels[n - 2..].join(".");
    if TWO_LEVEL_PUBLIC_SUFFIXES.contains(&last2.as_str()) {
        if n < 4 {
            return String::new();
        }
        return labels[n - 3..].join(".");
    }
    last2
}

// 对齐 src/stream_select.py::_is_same_probe_scope:派生地址与播放列表是否同 host 或同注册域。
// **异常语义是本函数契约的一部分**:urlsplit 对非法括号主机名抛 ValueError,Python 原体不捕获、
// 一路冒到 _probe_hls_segment 的 `except Exception` 分支(按「列表可达」处理)。若在扩展内把
// 出错静默降级成 Ok(false),调用方会少剥一次 Cookie —— 那是凭据外泄面,不是等价重构。
// 故 Err(msg) 必须原样转成 Python ValueError,消息逐字对齐 CPython。
// 求值顺序亦须对齐:base 先于 derived,base 抛错时 derived 不得被求值。
#[pyfunction]
fn is_same_probe_scope(base_url: &str, derived_url: &str) -> PyResult<bool> {
    let base_host = lower_hostname(base_url)?;
    let derived_host = lower_hostname(derived_url)?;
    if base_host.is_empty() || derived_host.is_empty() {
        return Ok(false);
    }
    if base_host == derived_host {
        return Ok(true);
    }
    let base_domain = registrable_domain(&base_host);
    Ok(!base_domain.is_empty() && base_domain == registrable_domain(&derived_host))
}

// (urlsplit(url).hostname or "").lower() —— hostname 为 None 时取空串。
// 本层只做 ASCII 小写:调用方已保证输入为 ASCII,非 ASCII 走 Python 原体(见函数族注释)。
fn lower_hostname(url: &str) -> PyResult<String> {
    let parts = urlsplit(url).map_err(pyo3::exceptions::PyValueError::new_err)?;
    Ok(hostname_of(&parts)
        .unwrap_or_default()
        .to_ascii_lowercase())
}

// ---------------- Tars 高层解码(虎牙弹幕推送) ----------------
// 语义基准 = src/platforms/_tars.py 的 TarsInputStream + src/platforms/huya.py 的
// decode_message/_decode_push_message/_decode_chat 三层组合,差分锁见
// tests/test_differential_rust_core.py。**只暴露一次性高层解码**,不暴露游标对象:
// 跨 FFI 维护状态机的复杂度高于收益(可行性报告 P1 C3)。扩展侧所有畸形帧统一抛
// ValueError,把 Python 原体里 IndexError/struct.error 的残留出口一并收口为可捕获异常;
// 递归深度上限防嵌套帧栈溢出(Python 原体由解释器 RecursionError 兜底,两侧均为错误出口)。

// 对齐 src/platforms/_tars.py 顶部的 Tars 类型编号常量
const TARS_INT1: u8 = 0;
const TARS_INT2: u8 = 1;
const TARS_INT4: u8 = 2;
const TARS_INT8: u8 = 3;
const TARS_FLOAT: u8 = 4;
const TARS_DOUBLE: u8 = 5;
const TARS_STRING1: u8 = 6;
const TARS_STRING4: u8 = 7;
const TARS_MAP: u8 = 8;
const TARS_LIST: u8 = 9;
const TARS_STRUCT_BEGIN: u8 = 10;
const TARS_STRUCT_END: u8 = 11;
const TARS_ZERO_TAG: u8 = 12;
const TARS_SIMPLE_LIST: u8 = 13;

// 合法弹幕帧嵌套不超过数层;256 只用于把恶意深嵌套挡成 ValueError,避免 Rust 栈溢出 abort
const TARS_MAX_DEPTH: usize = 256;

struct TarsReader<'a> {
    data: &'a [u8],
    pos: usize,
    depth: usize,
}

impl<'a> TarsReader<'a> {
    fn new(data: &'a [u8]) -> Self {
        Self { data, pos: 0, depth: 0 }
    }

    // 对齐 Python _need:负长度/越界一律拒成 ValueError。用 i128 累加防 i64::MAX 溢出 panic
    fn need(&self, n: i64) -> Result<usize, String> {
        let end = self.pos as i128 + n as i128;
        if n < 0 || end > self.data.len() as i128 {
            return Err(format!(
                "bad tars length: pos={} len={} total={}",
                self.pos, n, self.data.len()
            ));
        }
        Ok(n as usize)
    }

    fn advance(&mut self, n: i64) -> Result<(), String> {
        self.pos += self.need(n)?;
        Ok(())
    }

    // 对齐 _peek_field:不动游标;EOF 返回 None;tag==15 且后一字节存在时取后一字节为 tag
    fn peek_field(&self) -> Option<(u8, u8)> {
        if self.pos >= self.data.len() {
            return None;
        }
        let b = self.data[self.pos];
        let typ = b & 0x0F;
        let tag = (b & 0xF0) >> 4;
        if tag == 15 && self.pos + 1 < self.data.len() {
            return Some((typ, self.data[self.pos + 1]));
        }
        Some((typ, tag))
    }

    // 对齐 _take_head:消费头字节;tag==15 再吃一字节作为扩展 tag(缺失即错误)
    fn take_head(&mut self) -> Result<(u8, u8), String> {
        if self.pos >= self.data.len() {
            return Err(format!("bad tars head: pos={} total={}", self.pos, self.data.len()));
        }
        let b = self.data[self.pos];
        self.pos += 1;
        let typ = b & 0x0F;
        let tag = (b & 0xF0) >> 4;
        if tag == 15 {
            if self.pos >= self.data.len() {
                return Err(format!("bad tars head: pos={} total={}", self.pos, self.data.len()));
            }
            let ext = self.data[self.pos];
            self.pos += 1;
            return Ok((typ, ext));
        }
        Ok((typ, tag))
    }

    fn assert_progress(&self, before: usize) -> Result<(), String> {
        if self.pos <= before {
            return Err(format!(
                "tars parse stuck: pos={} (no progress from {})",
                self.pos, before
            ));
        }
        Ok(())
    }

    fn read_be_i32(&self, at: usize) -> i32 {
        i32::from_be_bytes([
            self.data[at],
            self.data[at + 1],
            self.data[at + 2],
            self.data[at + 3],
        ])
    }

    fn skip(&mut self, typ: u8) -> Result<(), String> {
        if self.depth >= TARS_MAX_DEPTH {
            return Err("tars nesting too deep".to_string());
        }
        self.depth += 1;
        let result = self.skip_inner(typ);
        self.depth -= 1;
        result
    }

    fn skip_inner(&mut self, typ: u8) -> Result<(), String> {
        match typ {
            TARS_INT1 => self.advance(1)?,
            TARS_INT2 => self.advance(2)?,
            TARS_INT4 | TARS_FLOAT => self.advance(4)?,
            TARS_INT8 | TARS_DOUBLE => self.advance(8)?,
            TARS_STRING1 => {
                if self.pos >= self.data.len() {
                    return Err(format!("bad tars length: pos={} total={}", self.pos, self.data.len()));
                }
                let n = self.data[self.pos] as i64;
                self.advance(1 + n)?;
            }
            TARS_STRING4 => {
                self.need(4)?;
                let n = self.read_be_i32(self.pos) as i64;
                // M-40：负长度必须拒绝（与 Python 原体 _advance(4); _advance(n) 同语义）
                if n < 0 {
                    return Err(format!("bad tars length: {n}"));
                }
                self.advance(4)?;
                self.advance(n)?;
            }
            TARS_SIMPLE_LIST => {
                self.take_head()?;
                let n = self.read_int(0)?;
                self.advance(n)?;
            }
            TARS_LIST => {
                let n = self.read_int(0)?;
                if n < 0 || n > self.data.len() as i64 {
                    return Err(format!("bad tars list size: {n}"));
                }
                for _ in 0..n {
                    let (t2, _) = self.take_head()?;
                    self.skip(t2)?;
                }
            }
            TARS_MAP => {
                let n = self.read_int(0)?;
                if n < 0 || n > self.data.len() as i64 {
                    return Err(format!("bad tars map size: {n}"));
                }
                for _ in 0..n {
                    let (t2, _) = self.take_head()?;
                    self.skip(t2)?;
                    let (t3, _) = self.take_head()?;
                    self.skip(t3)?;
                }
            }
            TARS_STRUCT_BEGIN => self.skip_to_struct_end()?,
            TARS_STRUCT_END | TARS_ZERO_TAG => {}
            _ => return Err(format!("Unknown tars type: {typ}")),
        }
        Ok(())
    }

    fn skip_to_struct_end(&mut self) -> Result<(), String> {
        loop {
            let Some((typ, _)) = self.peek_field() else {
                return Ok(());
            };
            if typ == TARS_STRUCT_END {
                self.take_head()?;
                return Ok(());
            }
            let before = self.pos;
            self.take_head()?;
            self.skip(typ)?;
            self.assert_progress(before)?;
        }
    }

    fn goto(&mut self, tag: u8) -> Result<Option<(u8, u8)>, String> {
        loop {
            let Some((typ, cur_tag)) = self.peek_field() else {
                return Ok(None);
            };
            if typ == TARS_STRUCT_END || cur_tag > tag {
                return Ok(None);
            }
            let before = self.pos;
            self.take_head()?;
            if cur_tag == tag {
                return Ok(Some((typ, tag)));
            }
            self.skip(typ)?;
            self.assert_progress(before)?;
        }
    }

    // 对齐 read_int:缺失或类型不符返回 default=0;ZERO_TAG 返回 0
    fn read_int(&mut self, tag: u8) -> Result<i64, String> {
        let Some((typ, _)) = self.goto(tag)? else {
            return Ok(0);
        };
        let value = match typ {
            TARS_ZERO_TAG => 0,
            TARS_INT1 => {
                self.need(1)?;
                let v = self.data[self.pos] as i8 as i64;
                self.pos += 1;
                v
            }
            TARS_INT2 => {
                self.need(2)?;
                let v = i16::from_be_bytes([self.data[self.pos], self.data[self.pos + 1]]) as i64;
                self.pos += 2;
                v
            }
            TARS_INT4 => {
                self.need(4)?;
                let v = self.read_be_i32(self.pos) as i64;
                self.pos += 4;
                v
            }
            TARS_INT8 => {
                self.need(8)?;
                let v = i64::from_be_bytes([
                    self.data[self.pos],
                    self.data[self.pos + 1],
                    self.data[self.pos + 2],
                    self.data[self.pos + 3],
                    self.data[self.pos + 4],
                    self.data[self.pos + 5],
                    self.data[self.pos + 6],
                    self.data[self.pos + 7],
                ]);
                self.pos += 8;
                v
            }
            _ => {
                self.skip(typ)?;
                return Ok(0);
            }
        };
        Ok(value)
    }

    // 读取 STRING1(单字节长度)/STRING4(4 字节大端长度)的长度域并消费它
    fn read_len(&mut self, typ: u8) -> Result<i64, String> {
        if typ == TARS_STRING1 {
            self.need(1)?;
            let n = self.data[self.pos] as i64;
            self.advance(1)?;
            Ok(n)
        } else {
            self.need(4)?;
            let n = self.read_be_i32(self.pos) as i64;
            self.advance(4)?;
            Ok(n)
        }
    }

    // 先 need(n) 再切片并推进:负长度/越界在此拒成 ValueError(等价 Python _need + 切片 + _advance)
    fn take_slice(&mut self, n: i64) -> Result<&'a [u8], String> {
        let len = self.need(n)?;
        let slice = &self.data[self.pos..self.pos + len];
        self.pos += len;
        Ok(slice)
    }

    // 对齐 read_string:缺失/类型不符返回 "";ZERO_TAG 返回 "";UTF-8 忽略错误解码
    fn read_string(&mut self, tag: u8) -> Result<String, String> {
        let Some((typ, _)) = self.goto(tag)? else {
            return Ok(String::new());
        };
        match typ {
            TARS_ZERO_TAG => Ok(String::new()),
            TARS_STRING1 | TARS_STRING4 => {
                let n = self.read_len(typ)?;
                let bytes = self.take_slice(n)?;
                Ok(decode_utf8_ignore(bytes))
            }
            _ => {
                self.skip(typ)?;
                Ok(String::new())
            }
        }
    }

    // 对齐 read_bytes:缺失/类型不符返回空;SIMPLE_LIST 与 STRING1/4 均视作字节串
    fn read_bytes(&mut self, tag: u8) -> Result<Vec<u8>, String> {
        let Some((typ, _)) = self.goto(tag)? else {
            return Ok(Vec::new());
        };
        match typ {
            TARS_ZERO_TAG => Ok(Vec::new()),
            TARS_SIMPLE_LIST => {
                self.take_head()?;
                let n = self.read_int(0)?;
                Ok(self.take_slice(n)?.to_vec())
            }
            TARS_STRING1 | TARS_STRING4 => {
                let n = self.read_len(typ)?;
                Ok(self.take_slice(n)?.to_vec())
            }
            _ => {
                self.skip(typ)?;
                Ok(Vec::new())
            }
        }
    }

    // 对齐 read_struct 的「是否进入结构体」判定:缺失/ZERO_TAG/非 STRUCT_BEGIN 返回 false
    // (非 STRUCT_BEGIN 的字段体被跳过),只有 STRUCT_BEGIN 返回 true,由调用方解析字段后 finish_struct
    fn enter_struct(&mut self, tag: u8) -> Result<bool, String> {
        let Some((typ, _)) = self.goto(tag)? else {
            return Ok(false);
        };
        match typ {
            TARS_ZERO_TAG => Ok(false),
            TARS_STRUCT_BEGIN => Ok(true),
            _ => {
                self.skip(typ)?;
                Ok(false)
            }
        }
    }

    fn finish_struct(&mut self) -> Result<(), String> {
        loop {
            let Some((typ, _)) = self.peek_field() else {
                return Ok(());
            };
            if typ == TARS_STRUCT_END {
                self.take_head()?;
                return Ok(());
            }
            let before = self.pos;
            self.take_head()?;
            self.skip(typ)?;
            self.assert_progress(before)?;
        }
    }
}

// 对齐 bytes.decode("utf-8", errors="ignore"):跳过非法字节序列(含截断的多字节尾部),
// 不插入 U+FFFD。Rust 的 Utf8Error 按最大非法子段给出 error_len,与 Python 的忽略粒度一致。
fn decode_utf8_ignore(mut bytes: &[u8]) -> String {
    let mut out = String::new();
    loop {
        match std::str::from_utf8(bytes) {
            Ok(valid) => {
                out.push_str(valid);
                break;
            }
            Err(err) => {
                let valid_up_to = err.valid_up_to();
                if let Ok(valid) = std::str::from_utf8(&bytes[..valid_up_to]) {
                    out.push_str(valid);
                }
                match err.error_len() {
                    Some(len) => bytes = &bytes[valid_up_to + len..],
                    None => break,
                }
            }
        }
    }
    out
}

// 对齐 huya.py 的 decode_message -> _decode_push_message -> _decode_chat/online 三层:
// 返回 None(非推送帧或未知 uri)/ ("chat", nick, content, font_color) / ("online", "", "", online)。
// 任意畸形帧返回 Err(ValueError):Python 原体在部分截断路径抛 IndexError/struct.error,
// 平台侧 except Exception 对两者一视同仁,扩展侧统一收口为 ValueError 属收紧而非放宽。
fn decode_hy_push_inner(data: &[u8]) -> Result<Option<(String, String, String, i64)>, String> {
    let mut stream = TarsReader::new(data);
    let cmd_type = stream.read_int(0)?;
    if cmd_type != 7 {
        return Ok(None);
    }
    let push_data = stream.read_bytes(1)?;
    let mut push = TarsReader::new(&push_data);
    let uri = push.read_int(1)?;
    let msg = push.read_bytes(2)?;
    if uri == 1400 {
        let mut chat = TarsReader::new(&msg);
        let nick = if chat.enter_struct(0)? {
            let value = chat.read_string(2)?;
            chat.finish_struct()?;
            value
        } else {
            String::new()
        };
        let content = chat.read_string(3)?;
        let mut font_color: i64 = 0;
        if chat.enter_struct(6)? {
            font_color = chat.read_int(0)?;
            chat.finish_struct()?;
        }
        return Ok(Some(("chat".to_string(), nick, content, font_color)));
    }
    if uri == 8006 {
        let mut online_stream = TarsReader::new(&msg);
        let online = online_stream.read_int(0)?;
        return Ok(Some(("online".to_string(), String::new(), String::new(), online)));
    }
    Ok(None)
}

#[pyfunction]
fn decode_hy_push(data: &Bound<'_, PyBytes>) -> PyResult<Option<(String, String, String, i64)>> {
    decode_hy_push_inner(data.as_bytes()).map_err(pyo3::exceptions::PyValueError::new_err)
}

// ---------------- SSRF IP 字面量纯算术子集(inet_aton 归一) ----------------
// 对齐 src/stream_select.py::_aton_part/_ipv4_from_aton 与 src/web_config.py::_parse_aton_part/
// _ipv4_from_aton 的收敛实现:只做 ASCII 整数算术(8/10/16 进制、前导零、1~4 段、越界),
// 产出 IPv4 的 u32;**不触碰 ipaddress 的 is_private/is_reserved 语义面**(那部分随 CPython
// 版本漂移,留在 Python)。两份 Python 原体已收敛为同一严格口径(只收 ASCII 数字,
// 不收符号/下划线/空白/非 ASCII 数字),与本函数逐输入等价(可行性报告 P2)。

fn parse_aton_part(part: &str) -> Option<u32> {
    if part.is_empty() {
        return None;
    }
    let bytes = part.as_bytes();
    let (digits, base): (&[u8], u32) = if bytes.len() >= 2 && bytes[0] == b'0' && (bytes[1] == b'x' || bytes[1] == b'X')
    {
        (&bytes[2..], 16)
    } else if bytes[0] == b'0' && bytes.len() > 1 {
        (&bytes[1..], 8)
    } else {
        (bytes, 10)
    };
    if digits.is_empty() {
        return None;
    }
    let mut value: u64 = 0;
    for &b in digits {
        let digit = match b {
            b'0'..=b'9' => (b - b'0') as u32,
            b'a'..=b'f' => (b - b'a' + 10) as u32,
            b'A'..=b'F' => (b - b'A' + 10) as u32,
            _ => return None,
        };
        if digit >= base {
            return None;
        }
        value = value * base as u64 + digit as u64;
        // 合法 IPv4 任何段都不超过 u32::MAX(末段上限 2^32-1),超界即不可恢复为合法地址
        if value > u32::MAX as u64 {
            return None;
        }
    }
    Some(value as u32)
}

// 对齐 _ipv4_from_aton:返回 u32 形式的 IPv4 地址(网络序数值),非法形态返回 None
fn ipv4_from_aton_inner(host: &str) -> Option<u32> {
    let parts: Vec<&str> = host.split('.').collect();
    let n = parts.len();
    if n == 0 || n > 4 {
        return None;
    }
    let last = n - 1;
    let mut total: u32 = 0;
    for (i, part) in parts.iter().enumerate() {
        let value = parse_aton_part(part)?;
        if i < last {
            if value > 0xFF {
                return None;
            }
            total |= value << (8 * (3 - i));
        } else {
            let limit: u64 = 1u64 << (8 * (5 - n));
            if (value as u64) >= limit {
                return None;
            }
            total |= value;
        }
    }
    Some(total)
}

#[pyfunction]
fn ipv4_from_aton(host: &str) -> Option<u32> {
    ipv4_from_aton_inner(host)
}

// ---------------- X-Bogus 字节运算(RC4 + 自定义 base64) ----------------
// 对齐 src/platforms/_xbogus.py::_rc4_encrypt / _encode_base64:只下沉纯字节运算,
// MD5/random 留在 Python(hashlib 已是 C 实现,随机源需与调用方同源;可行性报告 P3)。
// 字母表与 Python 侧 XBOGUS_ALPHABET 逐字对齐,差分锁见 tests/test_differential_rust_core.py。

const XBOGUS_ALPHABET: &[u8; 64] =
    b"Dkdpgh4ZKsQB80/Mfvw36XI1R25+WUAlEi7NLboqYTOPuzmFjJnryx9HVGcaStCe";

// 对齐 _rc4_encrypt(key, data):单字节密钥 RC4(KSA + PRGA)。key 取低 8 位:
// Python 侧 (j + s[i] + key) & 0xFF 对任意整数等价于 mod 256(含负数)。
fn rc4_encrypt_bytes(key: i64, data: &[u8]) -> Vec<u8> {
    let key = (key & 0xFF) as u8;
    let mut s = [0u8; 256];
    for (i, slot) in s.iter_mut().enumerate() {
        *slot = i as u8;
    }
    let mut j: u8 = 0;
    for i in 0..256 {
        j = j.wrapping_add(s[i]).wrapping_add(key);
        s.swap(i, j as usize);
    }
    let mut out = data.to_vec();
    let mut ii: u8 = 0;
    let mut jj: u8 = 0;
    for byte in out.iter_mut() {
        ii = ii.wrapping_add(1);
        jj = jj.wrapping_add(s[ii as usize]);
        s.swap(ii as usize, jj as usize);
        let k = s[s[ii as usize].wrapping_add(s[jj as usize]) as usize];
        *byte ^= k;
    }
    out
}

#[pyfunction]
fn rc4_encrypt<'py>(py: Python<'py>, key: i64, data: &Bound<'py, PyBytes>) -> Bound<'py, PyBytes> {
    let out = rc4_encrypt_bytes(key, data.as_bytes());
    PyBytes::new(py, &out)
}

// 对齐 _encode_base64(data):每 3 字节切 4 个 6bit 值,用 X-Bogus 自定义表映射;
// 尾部规则与标准 base64 一致(余 1 字节补 "=="、余 2 字节补 "="),空输入返回空串。
fn xbogus_base64_str(bytes: &[u8]) -> String {
    let n = bytes.len();
    let mut out = String::with_capacity(n.div_ceil(3) * 4);
    let mut i = 0;
    while i < n {
        let b0 = bytes[i];
        let b1 = if i + 1 < n { bytes[i + 1] } else { 0 };
        let b2 = if i + 2 < n { bytes[i + 2] } else { 0 };
        out.push(XBOGUS_ALPHABET[((b0 >> 2) & 0x3F) as usize] as char);
        out.push(XBOGUS_ALPHABET[(((b0 << 4) | (b1 >> 4)) & 0x3F) as usize] as char);
        if i + 1 < n {
            out.push(XBOGUS_ALPHABET[(((b1 << 2) | (b2 >> 6)) & 0x3F) as usize] as char);
        } else {
            out.push('=');
        }
        if i + 2 < n {
            out.push(XBOGUS_ALPHABET[(b2 & 0x3F) as usize] as char);
        } else {
            out.push('=');
        }
        i += 3;
    }
    out
}

#[pyfunction]
fn xbogus_base64(data: &Bound<'_, PyBytes>) -> String {
    xbogus_base64_str(data.as_bytes())
}

// PyO3 模块注册:函数名与 .pyi 存根、Python 侧覆盖模式逐一对齐
#[pymodule]
#[pyo3(name = "_dlr_core")]
fn dlr_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(core_version, m)?)?;
    m.add_function(wrap_pyfunction!(host_in_platform_list, m)?)?;
    m.add_function(wrap_pyfunction!(host_matches_labels, m)?)?;
    m.add_function(wrap_pyfunction!(stream_path_suffix, m)?)?;
    m.add_function(wrap_pyfunction!(contains_url, m)?)?;
    m.add_function(wrap_pyfunction!(clean_name, m)?)?;
    m.add_function(wrap_pyfunction!(get_quality_code, m)?)?;
    m.add_function(wrap_pyfunction!(is_recordable_url, m)?)?;
    m.add_function(wrap_pyfunction!(registrable_domain, m)?)?;
    m.add_function(wrap_pyfunction!(is_same_probe_scope, m)?)?;
    m.add_function(wrap_pyfunction!(decode_hy_push, m)?)?;
    m.add_function(wrap_pyfunction!(ipv4_from_aton, m)?)?;
    m.add_function(wrap_pyfunction!(rc4_encrypt, m)?)?;
    m.add_function(wrap_pyfunction!(xbogus_base64, m)?)?;
    Ok(())
}

// PyO3 返回版本字符串,供 Python 侧探测扩展可用性与版本对账。
#[pyfunction]
fn core_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

// ---------------- Rust 侧单元测试(cargo test,M3 与差分互为补充) ----------------
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_host_matches_labels_boundary() {
        // SSRF 用例:子串/前缀不得命中(对齐 main.py 注释里的攻击形态)
        assert!(host_matches_labels("https://weibo.com/x", vec!["weibo.com".into()]));
        assert!(!host_matches_labels("https://evilweibo.com/", vec!["weibo.com".into()]));
        assert!(!host_matches_labels("https://evil3.cn/", vec!["3.cn".into()]));
        assert!(host_matches_labels("https://www.3.cn/", vec!["3.cn".into()]));
    }

    #[test]
    fn test_is_recordable_url_guards() {
        assert!(!is_recordable_url(""));
        assert!(!is_recordable_url("-i foo"));
        assert!(!is_recordable_url("file:///etc/passwd"));
        assert!(!is_recordable_url("concat:1-2"));
        assert!(!is_recordable_url("http://h:99999/"));
        assert!(is_recordable_url("http://cdn.example.com/live.m3u8"));
        assert!(is_recordable_url("rtmps://a.b/c"));
        assert!(!is_recordable_url("ftp://a.b/c"));
        assert!(!is_recordable_url("http://[gg::1]/"));
        assert!(is_recordable_url("http://[::1]:8080/x"));
    }

    #[test]
    fn test_split_ext_platform() {
        let (root, ext) = split_ext("/a.b/c.flv");
        assert_eq!(ext, ".flv");
        assert_eq!(root, "/a.b/c");
    }

    #[test]
    fn test_clean_name_reserved_and_truncate() {
        // 期望值以 Python 真实实现实测裁定(2026-11-29,Python 3.14 venv):
        // 'CON.txt' → 'CON_txt'(rstr 含 '.',点先于保留名检查被替换,'CON_.txt' 形态不可达);
        // 'CON' → 'CON_'(无点路径命中保留名改名)。差分测试以双实现一致为准,不以注释为准。
        // rstr 与 main.rstr 逐字符对齐:类内末尾是 U+00A0(不间断空格),不是普通空格。
        let rstr = format!(r#"[\/\\\:\*\？?\"\<\>\|&#.。,， ~！·%{}]"#, '\u{a0}');
        assert_eq!(clean_name("CON.txt", &rstr, true).unwrap(), "CON_txt");
        assert_eq!(clean_name("CON", &rstr, true).unwrap(), "CON_");
        assert_eq!(clean_name("a&b", &rstr, true).unwrap(), "a_b");
    }

    #[test]
    fn test_urlsplit_nfkc_reject() {
        // \u2100 NFKC 展开为 "a/c" → netloc 注入形态,构造期必须报错
        assert!(urlsplit("http://exa\u{2100}mple/").is_err());
    }

    #[test]
    fn test_ipv4_from_aton_forms() {
        assert_eq!(ipv4_from_aton_inner("2130706433"), Some(0x7F00_0001));
        assert_eq!(ipv4_from_aton_inner("0177.0.0.1"), Some(0x7F00_0001));
        assert_eq!(ipv4_from_aton_inner("127.1"), Some(0x7F00_0001));
        assert_eq!(ipv4_from_aton_inner("0x7f.0.0.1"), Some(0x7F00_0001));
        assert_eq!(ipv4_from_aton_inner("0x7f000001"), Some(0x7F00_0001));
        assert_eq!(ipv4_from_aton_inner("1.2.3"), Some(0x0102_0003));
        assert_eq!(ipv4_from_aton_inner("0"), Some(0));
        assert_eq!(ipv4_from_aton_inner("255.255.255.255"), Some(u32::MAX));
        assert_eq!(ipv4_from_aton_inner("256.1.1.1"), None);
        assert_eq!(ipv4_from_aton_inner("999.1.1.1"), None);
        assert_eq!(ipv4_from_aton_inner("1.2.3.4.5"), None);
        assert_eq!(ipv4_from_aton_inner("example.com"), None);
        // 严格口径:符号/下划线/空白/非 ASCII 数字/双前缀一律拒(与收敛后的 Python 原体一致)
        assert_eq!(ipv4_from_aton_inner("+1"), None);
        assert_eq!(ipv4_from_aton_inner("-1"), None);
        assert_eq!(ipv4_from_aton_inner("1_0"), None);
        assert_eq!(ipv4_from_aton_inner(" 1"), None);
        assert_eq!(ipv4_from_aton_inner("0x0x10"), None);
        assert_eq!(ipv4_from_aton_inner("１２"), None);
    }

    #[test]
    fn test_rc4_and_xbogus_base64() {
        // 期望值以 Python 原体实测钉定(2026-12-20,Python 3.15 venv)
        assert_eq!(
            rc4_encrypt_bytes(1, b"Plaintext"),
            vec![0x56, 0x64, 0x6f, 0x67, 0x76, 0x54, 0x4c, 0x51, 0x4d]
        );
        assert_eq!(
            rc4_encrypt_bytes(255, b"Plaintext"),
            vec![0x3d, 0x49, 0x4e, 0x4d, 0x1e, 0x27, 0x7e, 0xc8, 0x4d]
        );
        assert_eq!(xbogus_base64_str(b""), "");
        assert_eq!(xbogus_base64_str(b"a"), "Rf==");
        assert_eq!(xbogus_base64_str(b"ab"), "RIK=");
        assert_eq!(xbogus_base64_str(b"abc"), "RIsN");
        assert_eq!(xbogus_base64_str(b"abcd"), "RIsN2D==");
        assert_eq!(xbogus_base64_str(&[0x00]), "DD==");
        assert_eq!(xbogus_base64_str(&[0xff, 0xff]), "eeS=");
        assert_eq!(xbogus_base64_str(&[1, 2, 3, 4, 5]), "DfKpkD6=");
    }

    // 构造一个 HYMessage 弹幕推送帧(与 tests/test_huya_tars_simple_list.py 的官方编码同构)
    fn hy_chat_frame(nick: &str, content: &str, font_color: i32) -> Vec<u8> {
        let mut msg = Vec::new();
        msg.push(TARS_STRUCT_BEGIN);
        msg.push((2 << 4) | TARS_STRING1);
        msg.push(nick.len() as u8);
        msg.extend_from_slice(nick.as_bytes());
        msg.push(TARS_STRUCT_END);
        msg.push((3 << 4) | TARS_STRING1);
        msg.push(content.len() as u8);
        msg.extend_from_slice(content.as_bytes());
        msg.push((6 << 4) | TARS_STRUCT_BEGIN);
        msg.push(TARS_INT4);
        msg.extend_from_slice(&font_color.to_be_bytes());
        msg.push(TARS_STRUCT_END);
        let mut push = Vec::new();
        push.push((1 << 4) | TARS_INT2);
        push.extend_from_slice(&1400i16.to_be_bytes());
        push.push((2 << 4) | TARS_SIMPLE_LIST);
        push.push(TARS_INT1);
        push.push(TARS_INT1);
        push.push(msg.len() as u8);
        push.extend_from_slice(&msg);
        let mut frame = Vec::new();
        frame.push(TARS_INT1);
        frame.push(7);
        frame.push((1 << 4) | TARS_SIMPLE_LIST);
        frame.push(TARS_INT1);
        frame.push(TARS_INT1);
        frame.push(push.len() as u8);
        frame.extend_from_slice(&push);
        frame
    }

    #[test]
    fn test_decode_hy_push_chat_and_malformed() {
        let frame = hy_chat_frame("测试用户", "你好呀", 0xFFFFFF);
        assert_eq!(
            decode_hy_push_inner(&frame).unwrap(),
            Some(("chat".to_string(), "测试用户".to_string(), "你好呀".to_string(), 0xFFFFFF))
        );
        // 非推送 cmd_type
        assert_eq!(decode_hy_push_inner(&[0x00, 0x01]).unwrap(), None);
        // 空帧:read_int 缺省 0 -> 非推送,不报错(与 Python 原体一致)
        assert_eq!(decode_hy_push_inner(b"").unwrap(), None);
        // 畸形帧:tag0 STRING1 截断 -> Err(ValueError)
        assert!(decode_hy_push_inner(&[0x06]).is_err());
        // 未知类型字段(外层 tag0 typ=14) -> Err
        assert!(decode_hy_push_inner(&[0x0E]).is_err());
        // 负长度 STRING4(tag1 字段) -> Err
        assert!(decode_hy_push_inner(&[0x00, 0x07, 0x17, 0xFF, 0xFF, 0xFF, 0xFF]).is_err());
        // 截断前缀:所有前缀都不得挂死/越界,统一走 Ok(None) 或 Err
        for cut in 0..frame.len() {
            let _ = decode_hy_push_inner(&frame[..cut]);
        }
    }
}
