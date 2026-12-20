# 全模块 Rust 替代可行性分析（含候选清单与优先级）

> 性质：**只读分析**，未修改任何生产源文件。
> 日期：2026-12-20 ｜ 分支：`main` ｜ 版本：4.9.0
> 取证基线：全仓 Python 模块（`wc -l` 实测 44,474 行：根目录 6 个 + `src/` 顶层 41 个 + `platforms/` 8 个 +
> `proto/` 2 个 + `gui_qt/` 17 个）、`rust/src/lib.rs`（现有 PyO3 扩展 10 个导出）、`src/_dlr_core.pyi`、
> `docs/rust-acceleration/spec-phase1-url-matching.md`（Phase 1 契约）、
> `docs/rust-acceleration/analysis-module-rewrite-candidates.md`（2026-12-12 前次结论）。
> 本机解释器：**Python 3.13.5**（沙箱）。仓库目标为 3.14 / 3.15，实测绝对值不可直接当验收基线，
> 但下文所有结论只用「数量级与比例」，不使用绝对值排序。
>
> 与既有文档的关系：本文**覆盖并修正**前次结论。第 4 节给出两处实质性调整（Tars 与 SSRF 族的相对优先级、
> SSRF 族的准入范围收紧），理由均在对应条目内逐条给出，不复述旧文。

---

## 1. 结论摘要

1. **本仓不存在由 Python 实现的 CPU 热点。** 录制热路径是 `ffmpeg` 子进程（已原生），网络层是
   `httpx` / `websockets` / `brotli` / `zlib`（已在 C 层，等待期间释放 GIL），协议层是 `protobuf`（官方
   wheel 默认 upb C 实现）。实测：Tars 整帧解码 **2.9 µs**、X-Bogus 签名 **24.9 µs**、393 KB 抖音页面三条
   正则合计 **0.81 ms** —— 相对一次 HTTP 探测（10² ms 量级）低 2~5 个数量级。
2. **因此「性能敏感」在本仓几乎不能作为替代理由。** 真正成立的判据是三条：**语义封闭可差分证明**、
   **接口边界清晰（叶子函数）**、**安全防线单源化收益**。CPU 只作为「不劣化」的验收项，不作为收益主张。
3. **可替代面极窄，且已被现有扩展基本覆盖。** 新增候选只有 4 项：`_tars` 高层解码（P1）、
   SSRF 字面量**纯算术子集**（P2）、`_xbogus` 字节运算（P3，校准样本）、`spider.py` 正则提取（P4，有条件）。
4. **两类看似顺手的路线应明确否决**：用 Rust 内嵌 JS 引擎替掉 Node 签名脚本、用 `reqwest/hyper` 替掉
   `httpx/websockets`。前者把「可热换资产」变成「重编译 + 重钉哈希」，后者要重对齐 TLS / 代理 / HTTP2 /
   Cookie / gzip-brotli 全语义，且**换不来任何并行收益**（I/O 等待本就释放 GIL）。
5. **最大的真实成本不在写 Rust，而在交付链同步**：abi3 单产物、CI `rust-ext` job、PyInstaller 收集
   `_dlr_core`、Docker 多阶段构建、`build_exe.py --require-pinned`、双实现差分锁。这条成本与收益的
   比值，决定了「只迁小叶子」在本仓是唯一正确策略。

---

## 2. 判定方法与判据

### 2.1 七项判据

| 编号 | 判据 | 判定口径 | 本仓取值方式 |
| --- | --- | --- | --- |
| C1 | **CPU 局部性** | 是否处于「高频 × 单次非平凡计算」路径 | 实测单次耗时 × 调用频率（Hz）；无实测者按结构判定 |
| C2 | **语义封闭性 / 可差分证明** | 纯函数、无 I/O、无全局状态、可枚举语料 | 能否写出「同语料双实现逐例一致」的差分测试 |
| C3 | **接口边界清晰度** | 叶子函数（入参出参即全部契约）vs 编排/框架回调 | 是否需要跨 FFI 传对象、回调、句柄 |
| C4 | **安全收益** | 是否属注入/SSRF/凭据防线，或含手写边界校验 | 迁移后能否把「运行时防御」变「编译期保证」 |
| C5 | **变更/风控耦合度** | 逻辑是否随平台改版高频变动 | 是否属「平台可热换资产」 |
| C6 | **交付链成本** | 新增产物对三形态（CLI/GUI/Web）+ Docker + PyInstaller 的连带改动 | 新增导出面大小 × 打包面数量 |
| C7 | **版本语义敏感性** | 行为是否依赖 CPython / stdlib 版本（3.14 vs 3.15） | 依赖 `ipaddress` / `re` / Unicode 属性的，一律视为高 |

C7 是本仓特有的硬约束：仓库同时支持 3.14 与 3.15（`pyproject.toml [tool.douyin-live-recorder]`，回归锁
`tests/test_runtime_version_compat.py`），而 Rust 侧一旦复刻 stdlib 语义就等于**冻结一个版本**。
现有 `registrable_domain` / `is_same_probe_scope` 已用「非 ASCII 输入回退 Python 原体」处理这一面
（`rust/src/lib.rs` 函数族注释：`\d` 的 Unicode Nd 码点表 3.14=76 / 3.15=77）。

### 2.2 准入规则（fail-closed）

> **只有同时满足 C2=高 ∧ C3=高 ∧ C7=低，且 (C1=高 ∨ C4=高) 的模块，才进入候选清单。**
> 任一红线不满足即判「不迁」，不得以「顺手」为理由扩面。

这条规则直接解释了第 5 节的长清单：不是这些模块「做不到」，而是红灯项无法用收益抵消。

### 2.3 为什么「性能」不能作为理由

| 实测项 | 数值 | 取数方式 |
| --- | --- | --- |
| `_tars` 整帧解码（含 struct + 3 字段） | **2.9 µs / 帧** | `timeit` 2 万次，`TarsInputStream(frame).read_string(0)` |
| `_xbogus.generate_xbogus` | **24.9 µs / 次** | `timeit` 3 千次；WS 握手期一次 |
| 抖音页面三条回退正则（393 KB 合成 HTML） | **0.81 ms / 轮** | `re.search` × 3，DOTALL |
| `urllib.parse.urlsplit` | **2.16 µs** | 2 千个变长 URL 轮转 |
| `ipaddress.ip_address` | **1.26 µs** | 5 万次 |
| 凭据掩码**代表性单条**正则 `re.sub` | **3.18 µs / 行** | 5 万次（同形态简化式；真实实现是 6 条串联，未逐一实测） |

对照量级：一次流地址探测 / 状态轮询是 10² ms（`stream_select` 的候选逐个 GET，`main` 每 3 s 轮询房间
状态）。即**最贵的 Python 纯计算项也只占一次网络等待的 10⁻⁵~10⁻³**。把这个差距写成「显著加速」会直接
误导验收（Phase 1 规格 §1 已钉死「胜利标准是不劣化 + 有基线对比数据」）。

真正的 Python CPU 消耗往往不在算法，而在**日志格式化与 IO 编排**（`loguru` 的记录构造 + 上下文 +
文件 sink、`i18n.tr` 查表 format、`json.dumps`）。这类开销的替代方案是换日志库/改采样，而不是搬进 Rust ——
它们含全局状态与 I/O，违反现有扩展「禁止 I/O / 日志 / 全局状态」约束（`rust/src/lib.rs` 头注释）。

---

## 3. 全模块清单：职责、依赖、实现边界

表格列含义：**规模**=`wc -l` 实测；**边界**=实现边界类型（纯计算 / I/O 编排 / 并发原语 / 框架绑定 /
生成物 / 资产 / 工具链）；**适配**=本文判定（`已下沉` / `候选 Pn` / `不迁` / `部分`）。

### 3.1 入口与录制引擎

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `main.py` | 5875 | 录制主循环、平台分派表（51 平台 `_resolve_*`）、ffmpeg 命令构造、分段/看门狗、全局锁与状态 | i18n、src.*、ffmpeg_proc、scheduler | I/O 编排 + 框架 | **部分**：仅 URL 匹配/后缀/SQL 无关叶子已下沉（4 个导出）；主体不迁 |
| `web.py` | 453 | Web 入口：与 main 共用引擎，主线程在 uvicorn/Qt 托盘间分配 | main、web_api、web_tray | I/O 编排 | 不迁 |
| `gui.py` | 54 | GUI 薄入口：写 `GUI_PARENT_ENV` 标记后转发 `src.gui_qt.app` | src.logger | 框架绑定 | 不迁 |
| `i18n.py` | 395 | 三格式翻译目录（.mo/.json/.yaml）、热切换 `set_language`、`tr()` 单入口 | stdlib、loguru | 纯查表 + 全局态 | 不迁（全局态 + 每次日志调用；`str.format` 已 C 层） |
| `msg_push.py` | 703 | 8 个推送渠道（Bark/钉钉/ntfy/PushPlus/邮件/TG/息知…） | stdlib、urllib、smtplib | I/O 编排 | 不迁（网络 + TLS + 凭据） |
| `src/recorder_status.py` | 252 | 运行状态快照 + 控制台刷屏 | main（惰性）、ffmpeg_proc | I/O 编排 + 全局态 | 不迁 |
| `src/scheduler.py` | 558 | `ResizableSemaphore` / `PlatformBreaker` / `ConcurrencyScheduler` 自适应并发 | threading、i18n | **并发原语** | 不迁（见 5.2：锁顺序 + GIL 假设 + standalone 孪生副本） |
| `src/notify.py` | 367 | 状态推送、录后脚本、错误率调速、房间状态清理 | main、msg_push、video_postprocess | I/O 编排 | 不迁 |
| `src/room.py` | 367 | 房间页解析与平台落地页还原（抖音/B站/虎牙粉丝页等） | httpx、spider、ttwid、proxy | I/O + 正则 | 不迁（与 HTTP 强耦合；P4 的前置解耦对象） |
| `src/stream.py` | 1331 | 各平台解析结果归一化 + 画质档位映射与就近降级 | spider、async_http、utils | 纯映射 + 编排 | 部分：`QUALITY_CODES` 静态映射已下沉（`get_quality_code`）；其余不迁 |
| `src/stream_select.py` | 1547 | 选源探针：候选校验、HLS 变体选择、SSRF 字面量闸门、退避 | httpx、ipaddress、urllib | I/O + 安全判定 | **部分**：`contains_url`/`clean_name`/`_is_recordable_url`/`_registrable_domain`/`_is_same_probe_scope` 已下沉；SSRF 纯算术子集列 P2 |
| `src/ffmpeg_proc.py` | 316 | ffmpeg 子进程登记、三级终止（q→terminate→kill）、并行清理 | subprocess、threading | 进程 I/O | 不迁 |
| `src/collector.py` | 647 | 弹幕异步客户端包装成同步线程化采集器，投递 SRT 队列 | asyncio、srt_writer、hub | 并发 + 队列 | 不迁 |
| `src/video_postprocess.py` | 489 | 分段/转封装/转码/时间字幕（ffmpeg 编排） | subprocess、main（惰性） | I/O 编排 | 不迁（CPU 在 ffmpeg 内） |
| `src/srt_writer.py` | 267 | 按分片写 SRT，时间轴锚定与重置 | threading、i18n | I/O + 锁 | 不迁（每消息仅格式化 + 写盘，I/O 主导） |
| `src/danmaku_monitor.py` | 847 | 进程级弹幕枢纽：统计精确 + 展示流采样、JSONL 边车轮转 | threading、queue、json | 并发 + I/O | 不迁（环形缓冲 + 采样 + 轮转退避，全为状态机而非计算） |
| `src/log_archive.py` | 416 | 收尾归档四类日志（改名 + 序号避让） | logger、danmaku_monitor | 文件 I/O | 不迁 |
| `src/logger.py` | 313 | loguru 配置、轮转、GUI 父进程 sink 归属 | loguru、config_bool | 框架绑定 | 不迁 |
| `src/base.py` | 115 | 弹幕消息/客户端抽象基类 | asyncio | 纯数据契约 | 不迁（ABC/枚举是 Python 侧契约） |
| `src/startup_cleanup.py` | 229 | 启动期陈旧 `.pyc` 清理（源码内容哈希基线） | hashlib、os | 文件 I/O（sha256 已 C） | 不迁 |

### 3.2 平台抓取与协议

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/spider.py` | 7174 | 51 平台取流解析（122 个顶层 def / 58 个 `get_*`），大 HTML 正则 + JSON + 签名粘合 | httpx、exejs、utils、ttwid | I/O + 正则 | **候选 P4（有条件）** |
| `src/platforms/douyin.py` | 273 | 抖音弹幕 WS：PushFrame proto + gzip 限长解压 + X-Bogus 签名 | protobuf、ws_client、_xbogus | I/O + 协议 | 不迁（见 5.3：protobuf 已 C） |
| `src/platforms/bilibili.py` | 389 | B 站弹幕：16B 帧头 + zlib/brotli + buvid 鉴权 | brotli、zlib（均 C） | 协议 + I/O | 不迁（压缩已在 C 层，帧头解析 16 字节） |
| `src/platforms/douyu.py` | 188 | 斗鱼 STT 文本协议（`\0` 分隔 + 小端长度） | struct | 协议 + I/O | 不迁（每消息 ≪ 1 µs 级切片操作） |
| `src/platforms/huya.py` | 176 | 虎牙弹幕：Tars 编码 + `HYPushMessage`（uri=1400/8006） | `_tars` | 协议 + I/O | 承载 P1 的调用方 |
| `src/platforms/twitch.py` | 147 | Twitch IRC over WS | urllib（代理） | 协议 + I/O | 不迁 |
| `src/platforms/_tars.py` | 322 | 极简 Tars 编解码：手写游标 + `_need` 边界 + `_assert_progress` 防死循环 | struct | **纯二进制解析（无 I/O）** | **候选 P1** |
| `src/platforms/_xbogus.py` | 131 | RC4 + 自定义 base64 + MD5 尾部，生成 X-Bogus 签名 | hashlib（C） | **纯字节运算** | **候选 P3** |
| `src/proto/douyin_pb2.py` | 130 | protoc 生成物（`PushFrame`/`Response`/`ChatMessage`） | `google.protobuf` | 生成物 | 不迁（默认 upb 为 C 实现；改 `prost` 只省依赖、不提速，且破坏 proto 重生成链） |
| `src/javascript/*.js` | 1928 | 5 个签名脚本（含 JSVMP 混淆 `x-bogus.js`、vendored `crypto-js.min.js`） | Node（`exejs`） | **可热换资产** | 不迁（见 5.1） |

### 3.3 网络层

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/async_http.py` | 853 | 异步客户端池、出站安全闸门（scheme/逐跳/响应体上限）、跨源剥凭据头 | httpx、utils、proxy | I/O + 安全判定 | 不迁（见 5.4）；`is_safe_http_url` 判据归属 `utils` |
| `src/sync_http.py` | 568 | 同步通道：urllib 直连 / requests 代理，同口径三处闸门 | urllib、requests | I/O + 安全判定 | 不迁 |
| `src/ws_client.py` | 475 | WS 心跳 + 指数退避重连 + 脱敏回调约定 | websockets | I/O | 不迁 |
| `src/cookie_cache.py` | 522 | 进程内 cookie 单飞缓存（跨事件循环 `threading.Lock`） | threading、async_http | **并发原语** | 不迁（GIL 假设 + 跨 loop 唤醒语义） |
| `src/ttwid.py` | 222 | 抖音 ttwid 三层缓存与失效 | cookie_cache、async_http | I/O + 缓存 | 不迁 |
| `src/proxy.py` | 344 | 系统代理探测（Windows 注册表 / 环境变量）、no_proxy 归一 | winreg、urllib | I/O + 平台 | 不迁（OS API 绑定） |
| `src/http_config.py` | 58 | 全局 SSL 校验开关与平台级覆盖 | 无 | 全局可变态 | 不迁（全局态，且是安全开关） |
| `src/utils.py` | 1212 | 全仓工具：安全 URL 白名单、JS 运行（node 子进程 + 哈希钉定）、原子写、INI 读写、凭据掩码、去重、磁盘 | exejs、subprocess、hashlib | 混合（含安全纯函数） | **部分**：`host_in_platform_list`/`clean_name` 相关已下沉；`is_safe_http_url`/`mask_credentials` 见 5.5 |

### 3.4 配置与本地化

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/config_bool.py` | 115 | 全仓唯一「字符串→bool」解析（零依赖，供 logger 早期导入） | 无 | **纯函数** | 不迁（成本已趋零；且是跨语言前端 `app.js` 的同源表） |
| `src/config_read.py` | 124 | 容错 INI 解析 + 重复键点名 | configparser、web_config | 纯读 | 不迁（configparser 已在 C 侧解析，仅薄封装） |
| `src/config_io.py` | 619 | 配置写回：行级替换、原子写、备份脱敏、权限硬化 | main（惰性）、shutil | 文件 I/O | 不迁 |
| `src/web_config.py` | 1368 | Web 配置读写纯函数、URL 目标校验（`_host_internal_reason`）、PBKDF2 口令 | ipaddress、hmac、socket | 混合（安全纯函数 + DNS） | **部分**：`_parse_ip_literal` 与本族同属 P2 讨论面；其余不迁（含 DNS 解析） |
| `src/web_models.py` | 211 | 请求体校验（替代 pydantic） | dataclasses | 纯校验 | 不迁（Python 契约层，跨 FFI 无收益） |
| `src/ui_theme.py` / `ui_scale.py` / `ui_fonts.py` / `ui_icons.py` / `ui_i18n.py` | 87/93/142/241/100 | GUI 偏好层（主题/缩放/字体/图标/i18n 登记表），**刻意不 import Qt** | configparser、web_config | 纯偏好 + 文件 I/O | 不迁 |

### 3.5 Web 面板

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/web_api.py` | 1703 | Starlette 应用：26 个端点、鉴权/锁定/PBKDF2、SSE 状态流、日志尾读 | starlette、web_config、main | **框架绑定** | 不迁（见 5.6） |
| `src/web_tray.py` | 541 | Web 控制台托盘化（Qt + Win32 窗口样式） | PySide6、ctypes | OS + 框架 | 不迁 |
| `web/app.js` / `motion.js` / `style.css` / `index.html` | — | 面板前端（零构建） | 浏览器 | 前端资产 | 不迁 |
| `index.html`（根目录） | — | 历史遗留单页（上游 2023 版） | — | 资产 | 不迁 |

### 3.6 GUI（PySide6）

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/gui_qt/app.py` | 127 | Qt 应用装配 + 崩溃兜底 | PySide6 | 框架绑定 | 不迁 |
| `src/gui_qt/main_window.py` | 1407 | 单窗口协调器（侧栏 + 5 页 + 跨切面） | 全部 gui_qt | 框架绑定 | 不迁 |
| `src/gui_qt/recorder.py` | 499 | 录制子进程控制器（不含控件） | subprocess、queue | 进程 I/O | 不迁 |
| `src/gui_qt/shared.py` | 453 | 框架无关工具（数值容错、状态行匹配、原子写） | ctypes、re | 混合 | 不迁（第二副本，待 gui.py 退役后合并） |
| `src/gui_qt/theme.py` | 505 | 颜色 token + QSS 生成（唯一事实源） | PySide6 | 框架绑定 | 不迁 |
| `src/gui_qt/widgets.py` | 398 | 自定义控件 | PySide6 | 框架绑定 | 不迁 |
| `src/gui_qt/tray.py` | 154 | 托盘 | PySide6 | 框架绑定 | 不迁 |
| `src/gui_qt/settings_dialog.py` | 205 | 设置对话框 | PySide6 | 框架绑定 | 不迁 |
| `src/gui_qt/danmaku_monitor.py` | 225 | tail `danmaku_monitor.jsonl` | threading、json | I/O | 不迁 |
| `src/gui_qt/quality_monitor.py` | 109 | 状态行 → 画质表（主线程单线程，刻意不加锁） | re | 纯解析 | 不迁（每行一次正则） |
| `src/gui_qt/pages/*` | 92/189/317/199/67 | 配置 / 仪表盘 / 弹幕 / 画质 / 运行日志五页 | PySide6 | 框架绑定 | 不迁 |

### 3.7 安装器、工具链与交付

| 模块 | 规模 | 职责 | 主要依赖 | 边界 | 适配 |
| --- | --- | --- | --- | --- | --- |
| `src/ffmpeg_install.py` | 1203 | ffmpeg 运行期安装（三类钉定 ②） | hashlib、shutil、subprocess | I/O 编排 | 不迁（sha256/解压均 C 层 + 网络） |
| `src/ffmpeg_linux_download.py` | 801 | Linux 直下安装器（月末标签 + digest 校验） | urllib、zipfile | I/O 编排 | 不迁 |
| `src/ffmpeg_master_download.py` | 865 | Windows master 滚动构建下载（镜像 + 白名单） | urllib | I/O 编排 | 不迁 |
| `src/node_install.py` | 546 | Node 运行期安装（NodeSource/官方包 + 版本校验） | requests、distro | I/O 编排 | 不迁 |
| `build_exe.py` | 2850 | PyInstaller 打包三入口 + 运行时钉定（`--pin-source adopt`） | PyInstaller、maturin | **工具链** | 不迁（需 `collect_submodules('src._dlr_core')`，属扩展的**成本项**） |
| `scripts/*.py`（15 个） | — | 门禁：coverage / annotations / version / runtime pins / gates 编排 / hook guard | pytest、ruff、mypy | 工具链 | 不迁（`check_runtime_pins.py` 是扩展发布链的同步义务） |
| `Dockerfile` / `docker-compose.yaml` | — | 多阶段构建（`PYTHON_VERSION` / `NODE_MAJOR` 参数化） | — | 交付链 | 不迁（但每次扩导出面都要验） |
| `rust/`（Cargo.toml、lib.rs、toolchain） | 836 | 现有 PyO3 扩展：10 个导出、abi3-py314、cargo 单测 | pyo3 0.30、regex 1、unicode-normalization | **扩展宿主** | 已落地 |

### 3.8 测试与基线

| 资产 | 规模 | 作用 | 与替代决策的关系 |
| --- | --- | --- | --- |
| `tests/test_*.py` | 159 文件 | 平台解析、ffmpeg 参数、并发、运行时钉定、GUI 契约 | 任何下沉的**准入基线**；改坏即红 |
| `tests/test_differential_rust_core.py` | — | 双实现逐例差分（扩展缺失整文件 skip，故 CI 用 `rust-ext` job 强制编译防假绿） | 新增候选必须复用同一范式 |
| `tests/frontend/*.mjs` + `.py` 包装 | 4 组 | `node:test` 零依赖前端用例 | 与 Rust 无关 |
| `tests/golden/start_record_commands.json` | — | ffmpeg 命令基线 | 与 Rust 无关（录制命令不迁） |

---

## 4. 候选模块清单（结构化）

字段口径：**替代理由**只写命中 C1~C7 的那几条；**预期收益**必须区分「可承诺」与「不承诺」；
**影响范围**列到文件与调用点；**风险**写可观测的失效形态。

### 4.1 P0 — 已落地（保持，不新增迁移）

| 项 | 内容 |
| --- | --- |
| 现状 | `src._dlr_core` 导出 10 个：`core_version` / `host_in_platform_list` / `host_matches_labels` / `stream_path_suffix` / `contains_url` / `clean_name` / `get_quality_code` / `is_recordable_url` / `registrable_domain` / `is_same_probe_scope`。接线点 9 处派发头（`main.py` 3、`stream_select.py` 6，另有 2 处模块级 `_dlr_core_mod` 赋值） |
| 判据命中 | C2 高（纯函数）、C3 高（叶子）、C4 中（`is_recordable_url` 是 ffmpeg 选项注入防线）、C7 已处理（非 ASCII 回退） |
| 理由 | 工具链已验证；`abi3-py314` 单产物覆盖 3.14/3.15 |
| 收益 | 保持现状即收益：安全防线单源化 + 差分锁 + 变异验证范式可复用 |
| 影响 | `rust/src/lib.rs`、`src/_dlr_core.pyi`、`stream_select.py`、`main.py`、CI `rust-ext`、`build_exe.py` 收子模块 |
| 风险 | 双实现漂移（差分锁覆盖）；扩展缺失时降级路径必须恒可用 |
| 优先级 | **P0 保持** |

### 4.2 P1 — `src/platforms/_tars.py` 高层解码

| 项 | 内容 |
| --- | --- |
| 现状 | 322 行手写 Tars 编解码。`_need` / `_advance` / `_assert_progress` 是**补丁式防御**，注释记录了两次真实故障：负长度使 `_goto`/`finish_struct` 的 `while True` 退回同一字段头形成 100% CPU 死循环；截断帧 `b'\x17\x00'` 直接抛 `struct.error` 绕过「畸形帧降级 ValueError」承诺 |
| 判据命中 | **C2 高**（协议自包含、无 I/O、语料=录制帧）、**C3 高**（叶子；建议只暴露 `decode_hy_push(bytes) -> 语义结构`，不暴露游标类）、**C4 高**（把运行时边界防御变编译期切片保证）、C7 低（不依赖 stdlib 语义）、**C1 低**（实测 2.9 µs/帧） |
| 替代理由 | 唯一满足全部准入且风险最低的候选。**不以性能为理由**：实测 2.9 µs/帧，即 1000 条/秒也只占 0.3% 单核 |
| 预期收益（可承诺） | ① 越界/负长度从「运行时 if」变「切片 panic-free 逻辑」，该类 bug 结构性消失；② 手写游标维护面从 322 行降到协议定义；③ `_assert_progress` 语义由类型/循环结构保证而非断言 |
| 预期收益（**不承诺**） | 吞吐提升（量级 10⁻⁶）；降低弹幕延迟（解析不是瓶颈） |
| 影响范围 | `src/platforms/huya.py`（唯一调用方：`WSCmd`/`HYPushMessage`）、`_tars.py`（保留为降级实现）、`rust/src/lib.rs`、`.pyi`、`tests/test_tars_frames.py` 与 `tests/test_huya_tars_simple_list.py`（扩为差分）、CI `rust-ext`、`build_exe.py` |
| 风险 | ① **FFI 边界新增**：若暴露游标对象，跨语言状态机维护复杂度反升 → 故限定为高层一次性解码；② 差分语料不足会掩盖「未知 tag / 嵌套结构 / 扩展 tag」差异 → 语料必须含负长度、越界、未知 type、tag≥15、SIMPLE_LIST、嵌套 MAP；③ 虎牙协议若改版，Rust 侧需重编译（C5 中） |
| 成本 | 中：约 300~400 行 Rust + 1 个导出 + 差分用例扩展 |
| 验收 | 真实录制帧逐字节（语义）差分一致；畸形帧语料不退化（仍为 ValueError 语义）；变异验证：故意改坏 `_need` 下界须转红 |

### 4.3 P2 — SSRF 字面量解析的**纯算术子集**

> **对 2026-12-12 前次结论的调整**：前次把整族（含 `_literal_address` / `_is_internal_host`）列 P1-A。
> 本文收紧为「只迁纯算术部分」，**不动 `ipaddress` 语义面**，理由见下「风险①」。

| 项 | 内容 |
| --- | --- |
| 现状 | 存在**两份** IP 字面量解析：`stream_select._aton_part` / `_ipv4_from_aton` / `_literal_address` 与 `web_config._parse_ip_literal`（后者再调自己的 `_ipv4_from_aton`）。两者都把 `2130706433` / `0177.0.0.1` / `127.1` / `0x7f.0.0.1` 归一后再交给 `ipaddress` |
| 判据命中 | **C2 高**（`_aton_part`/`_ipv4_from_aton` 是纯整数运算，与版本无关）、**C3 高**（`str -> IPv4 u32`）、**C4 高**（SSRF 防线，误判即内网可达）、**C7 低（仅限算术子集）**；`_is_internal_host` / `_internal_ip_reason` 因 C7 高**不入选** |
| 替代理由 | ① 把「同一判据两份实现」收敛成一份（`stream_select` 与 `web_config` 各自维护 aton 归一，是最现实的漂移风险）；② 算术逻辑可穷举差分（8/10/16 进制、前导零、越界、4 段语义） |
| 预期收益（可承诺） | 单一 aton 实现 + 差分证明等价；`ipaddress` 语义面留在 Python，版本差异仍由 CPython 兜住 |
| 预期收益（**不承诺**） | 探测提速（实测 `ipaddress` 1.26 µs、`urlsplit` 2.16 µs，对 10² ms 探测无意义） |
| 影响范围 | `src/stream_select.py`（`_aton_part`/`_ipv4_from_aton` 派发头）、`src/web_config.py`（`_parse_ip_literal` 复用同一实现）、`rust/src/lib.rs`、`.pyi`、`tests/test_sync_probe_internal_guard.py` + `tests/test_regression_wp_b_netguard.py` + `tests/test_web_config.py` |
| 风险 | ① **C7 红线**：`ipaddress` 的 `is_private` / `is_reserved` / `is_global` 语义随 CPython 版本变动（`web_config` 注释已记录「CGNAT 100.64/10 在 3.14 已不算私网」），把属性判定搬进 Rust 等于冻结一个版本、**静默破坏 3.14/3.15 一致性**；② 两份实现的**收敛**属源码改动，触碰安全防线，必须先有差分再合并；③ 若同批改动 `web_config`，会牵连 Web 面板写配置端点的 422 文案（`_host_internal_reason` 的返回值直接拼进 `detail` 展示给用户） |
| 成本 | 中低（算术 ~120 行 Rust），但**协调成本高**（两个模块 × 安全用例） |
| 验收 | 进制/前导零/段数/越界的穷举差分；断言 `web_config` 与 `stream_select` 对同一输入结论一致（新增一条跨模块一致性用例） |

### 4.4 P3 — `src/platforms/_xbogus.py`（校准样本）

| 项 | 内容 |
| --- | --- |
| 现状 | RC4（`bytearray` 原地）、自定义 base64 表、MD5 尾部；`generate_xbogus` 实测 24.9 µs/次，WS 握手期一次 |
| 判据命中 | C2 高（算法固定、输出可逐字节断言）、C3 高（`str -> str`）、C7 低、C1 低、C4 低 |
| 替代理由 | **成本最低的校准样本**：无 I/O、依赖少（`hashlib` 已在 C 层）、输出可逐字节断言；用于验证「第二个模块接入导出面」的流程成本 |
| 预期收益（可承诺） | 字节级一致的差分锁；RC4 的 256 字节 KSA + 逐字节 PRGA 从解释器循环变机器码 |
| 预期收益（**不承诺**） | 显著加速（握手期一次，绝对节省 ≈ 20 µs/连接）；验收文案不得写「加速签名链路」 |
| 影响范围 | `_xbogus.py`、`src/platforms/douyin.py`（签名调用点）、`rust/src/lib.rs`、`.pyi`、`tests/test_douyin_signature_encoding.py` 与 `tests/test_douyin_danmaku.py` |
| 风险 | ① `hashlib` 是 C 实现，**MD5/hexdigest 不搬家**，只搬 RC4 + 自定义 base64，收益面比想象小；② 自定义 base64 的尾部 `=` 规则（余 1/2 字节）曾出过 `IndexError`，差分语料必须含 0/1/2 余数字节；③ 混淆脚本 `x-bogus.js` 才是权威实现，若平台改签名，Rust 版与 Python 版要同步改——C5 中 |
| 成本 | 低（~150 行 Rust） |
| 验收 | 逐字节一致（含空输入、1/2 余数、非 ASCII query）；变异验证改坏字母表须转红 |

### 4.5 P4 — `src/spider.py` 正则提取热点（有条件，未满足前置前不动）

| 项 | 内容 |
| --- | --- |
| 现状 | 7174 行、122 个顶层函数、58 个 `get_*` 平台取流函数、71 处 `re.`；抖音回退解析用 `re.search` + `DOTALL` 在整页 HTML 上抠内联 JSON（实测 393 KB 页面三条正则合计 **0.81 ms**） |
| 判据命中 | C1 **中**（唯一成规模的 Python 正则面，但只在「API 失败 → HTML 回退」路径命中）、C2 **低-中**（`regex` crate 不支持回向引用/前瞻，Unicode `\d`/`\w` 语义与 `re` 不同）、C3 **低**（解析与 `async_http` 请求强耦合）、C5 **高**（平台改版即改） |
| 替代理由 | 唯一存在真实「按轮次重复的 CPU 池」的模块；但必须先完成「解析器与 HTTP 解耦」 |
| 预期收益（可承诺） | 单页解析耗时下降（正则在 Rust 侧快 3~10 倍，绝对量 0.81 ms → 0.1~0.3 ms）；但**收益兑现条件是失败的 API 路径高频命中**，当前无法证明 |
| 预期收益（**不承诺**） | 提升开播检测灵敏度；降低漏播率 |
| 前置条件（缺一不可） | ① 解析函数抽成纯函数（入参 `html: str` / `json: str`，出参 dict），与 `async_http` 解耦；② 用**脱敏**语料建逐平台差分库（真实页面含 Cookie/房间号，不得入库）；③ 逐平台小批量推进，语法差异处（前瞻/回向引用）保留 Python 原体并在派发头回退 |
| 影响范围 | `spider.py` 数十个函数、`room.py`、`stream.py`、`main.py` 分派表；回归面最大（159 个用例里平台相关占多数） |
| 风险 | ① 正则语义差异导致「某平台静默解析失败」——失效形态是「未开播」而非报错，最难归因；② 平台改版的应对成本从「改 Python 一行」变成「改 Rust + 重编译 + 重新差分」；③ 语料含凭据/房间号的合规风险（AGENTS 凭据红线） |
| 成本 | **高**（数十平台 + 语料库 + 解耦重构） |
| 优先级 | **P4 有条件**：前置三条件全部满足后再立项 |

---

## 5. 不适合替代的模块及原因

### 5.1 签名 JS 脚本（`src/javascript/*.js` + `utils.run_js_async` / `run_node_script_async`）

- **否决理由**：这些是可**热换资产**（`_JS_SHA256_EXPECTED` 5 条钉定，`crypto-js.min.js` 也照样登记）。
  `x-bogus.js` 是 JSVMP 混淆 + `eval` 产物，逆向成本极高且平台会改。
- **Rust 化后的失效形态**：平台改签名 → 需要「逆向 + 重写 Rust + 重编译 + 重钉哈希 + 发版」，而现状是
  「换一个 .js 文件 + 更新一行哈希」。C5 判定为高耦合，净负收益。
- **内嵌 JS 引擎（boa/quickjs）同样否决**：仍要自己维护 JS 运行时兼容面（`eval`、`crypto-js` 的
  TypedArray/BigInt、超时隔离），且失去「用真 Node 调试脚本」这一排障手段；`run_node_script_async`
  已用「读字节 → 校验 → 同一份字节经 stdin 交给 node」消除 TOCTOU，安全性问题已解。

### 5.2 并发与调度（`src/scheduler.py`、`src/cookie_cache.py`、`src/ttwid.py`、`src/collector.py`）

- **否决理由**：这里的「并发需求」不是并行计算，而是 I/O 协调（信号量调容、熔断探针租约、跨事件
  循环单飞唤醒）。Rust 无法消除 GIL 对这些语义的约束，反而要重新证明：锁顺序、`threading.Lock` 跨
  `await` 持有、`call_soon_threadsafe` 跨 loop 唤醒、孤儿 inflight 回收。
- **额外成本**：`scripts/douyin_live_recorder_standalone.py` 持有 `ResizableSemaphore`/`PlatformBreaker`
  **独立副本**且已与主实现不等价（副本缺 `_grant_probe`/`_end_probe`/`error_rate`）。改成 Rust 会引入
  **第三份**实现，同步义务从 2 份变 3 份。
- 判定：**不迁**（C3 低、C7 高、收益 0）。

### 5.3 协议层已有 C 实现的部分（`src/proto/douyin_pb2.py`、`platforms/bilibili.py` 压缩、`platforms/douyu.py` 帧头）

- **否决理由**：`protobuf>=6.33.5` 官方 wheel 默认 upb（C）实现，Python 侧只做薄封装；`brotli` / `zlib`
  是 C 扩展；斗鱼帧头是几次 `struct.unpack` 加一次切片。这些位置的 Python 开销已是「一次 C 调用」。
- **改 `prost` 只省依赖不增速**，且要接管 `protoc` 重生成链（`pyproject` 已显式把 `douyin.proto` 打进
  sdist，并注明跨大版本升级须同代 `protoc` 重生成）。
- 判定：**不迁**。

### 5.4 网络层（`async_http.py`、`sync_http.py`、`ws_client.py`）

- **否决理由**：横向替换而非纵向加速。要重对齐：连接池与 `httpx` 的 keep-alive 语义、HTTP/2（`h2`）、
  SOCKS（`socksio`）、代理级联、`ssl_verify` 三档覆盖（`http_config` 的 `ssl_verify` /
  `stream_ssl_verify` / 平台级 overrides）、gzip/brotli 解压上限、逐跳闸门与跨源剥凭据头的钩子顺序。
- **关键误判点**：`reqwest/hyper` 不会让等待变快——I/O 等待本来就在 GIL 之外。
- 判定：**不迁**（C3 极低、C6 极高）。

### 5.5 全仓安全闸门的「判据函数」（`utils.is_safe_http_url`、`utils.mask_credentials`）

- `is_safe_http_url` 是**唯一** scheme+netloc 闸门（`async_http` / `sync_http` / `room` / `spider` 全部引用），
  判据本身只有 3 行（`urlparse` + 白名单 + netloc 非空），实测 `urlsplit` 2.16 µs。
  **它已经足够便宜且只有一份**，迁 Rust 的收益是 0，风险是「第二份 urlsplit 复刻」（Phase 1 已证明
  复刻一个 `urlsplit` 子集要 ~300 行 Rust 才能对齐括号/IPvFuture/NFKC 角例）。
- `mask_credentials` 由 **6 条正则串联** 组成（代理凭据 2 条 + JSON / 头 / query / 百分号编码 query + INI 行兜底），
  替换串全部是回向引用（`\1***`），而 `regex` crate **不支持回向引用**；重构成「捕获组拼接」会改变边界行为，
  且失效形态是**凭据明文落盘**——这是安全回归，不是性能问题（同形态单条正则实测 3.18 µs/行，真实实现
  是 6 条串联，量级仍在 µs 级，不构成瓶颈）。
- 更关键的是它与剥头判据**同源**：`is_credential_key` 与 `mask_credentials` 共用 `_SECRET_KEYS` 一份键名表
  （`async_http` 跨源剥凭据头直接复用）。搬进 Rust 会让这份表出现跨语言第二副本，漂移即漏剥。
- 判定：**不迁**（C4 高但方向相反：改动即风险；C6 高）。

### 5.6 配置 / Web / GUI / i18n（`config_*`、`web_*`、`ui_*`、`gui_qt/*`、`i18n.py`）

- **否决理由**：`Starlette` / `uvicorn` / `PySide6` 无等价 Rust 生态；这些模块的价值在于「与 Python
  框架的契约」（路由装饰器、信号槽、`Signal`/`Slot` 线程归属、`dataclass` 请求体校验）。
  跨 FFI 传 Qt 对象 / ASGI scope 属于典型反模式。
- `config_bool.parse_config_bool` 虽是纯函数且 C2 高，但与 `web/app.js` 的 `CONFIG_TRUE_TOKENS`
  同源（双语言常量表），迁 Rust 会引入**第三份**表；C6 高于收益，判定不迁。
- `web_config` 的 PBKDF2 是 `hashlib` C 实现（~150 ms/次登录，CPU 密集但**已原生**）；换成 Rust
  `argon2` 属**口令存储格式变更**，牵涉既有口令兼容，不是性能优化。
- 判定：**不迁**。

### 5.7 安装器与工具链（`ffmpeg_*`、`node_install.py`、`build_exe.py`、`scripts/*`、`Dockerfile`）

- **否决理由**：I/O 编排 + 网络下载 + 解压（`zipfile`/`tarfile` 均 C 层），CPU 无占比；且它们是
  **钉定/校验链**（三类钉定），改动即触碰发布安全红线。
- 它们同时是**扩展的成本承担者**：每次扩导出面都要确认 `build_exe.py` 的
  `hiddenimports` 收集 `src._dlr_core`、Docker 多阶段构建仍带 wheel、`check_runtime_pins.py` 仍绿。
- 判定：**不迁**（但作为候选的成本项必须计入）。

---

## 6. 优先级总表与启动门槛

| 优先级 | 候选 | 判定依据摘要 | 可承诺收益 | 成本 | 启动门槛 |
| --- | --- | --- | --- | --- | --- |
| **P0** | 现有 10 个导出 | C2/C3 高，已落地 | 安全防线单源 + 差分范式 | 已付 | 维持双实现与差分锁 |
| **P1** | `_tars` 高层解码 | C2/C3/C4 高，C7 低，C1 低 | 结构性消除游标越界类 bug | 中 | 录制帧语料 + 畸形帧语料齐备 |
| **P2** | SSRF aton 纯算术子集 | C2/C3/C4 高，C7 低（限算术） | 两份字面量解析收敛为一份 | 中低（协调高） | 先出跨模块一致性用例，再动手 |
| **P3** | `_xbogus` | C2/C3 高，C1 低 | 字节级等价 + 流程校准 | 低 | 尾字节 `=` 语料齐备 |
| **P4** | `spider.py` 正则 | C1 中，C2/C3 低，C5 高 | 单页 0.81 ms → 0.1~0.3 ms | 高 | ①解耦 ②脱敏语料库 ③逐平台差分，三条全绿 |
| 不迁 | 见第 5 节 | 红灯项（C3/C5/C6/C7） | — | — | 不立项 |

**排序理由（与 2026-12-12 前次结论的差异）**：前次把 SSRF 整族列 P1-A、Tars 列 P1-B。本文对调，
因为 Tars 的 C7=低（不依赖任何 stdlib 语义，协议自包含、语料可取自录制帧），而 SSRF 的
`_is_internal_host` / `_internal_ip_reason` C7=高（`ipaddress` 属性语义随 CPython 版本漂移，仓库注释已
记录 CGNAT 在 3.14 改判）。**风险更低者先做**，与前次「同族复用工具链边际成本最低」的排序依据不同：
本文把「语义版本敏感性」排在「工具链复用」之前。

### 6.1 立项自检清单（fail-closed，任一为「否」即不立项）

1. 该模块是否**无 I/O、无日志、无全局状态**？（现有扩展 §3.3 禁止事项）
2. 能否写出「同语料双实现逐例一致」的差分测试，且语料可用**脱敏**真机数据构成？
3. 行为是否**不依赖** CPython / stdlib 版本语义（`ipaddress`/`re`/Unicode 属性）？若依赖，是否有
   「非 ASCII / 边界输入回退 Python 原体」的派发头方案（参照 `registrable_domain`）？
4. 调用点是否可零改动（函数名覆盖 + 可选降级）？
5. 交付链是否可闭合：`.pyi` 同步、CI `rust-ext`、`build_exe.py` 收集、Docker wheel、`run_gates.py` 全绿？
6. 收益主张是否**不含**「显著加速」（除非先给出同机基线对比数据）？

---

## 7. 风险登记

| 编号 | 风险 | 可观测失效形态 | 现有缓解 | 需补充 |
| --- | --- | --- | --- | --- |
| R1 | **双实现漂移** | 扩展开/关两形态行为不一致 | 差分测试 + `_dlr_core_mod` 派发头 + 变异验证 | 新候选沿用同一范式 |
| R2 | **CPython 版本语义** | 3.14 与 3.15 判定不同（`\d` 码点表、`is_private` 改判） | 非 ASCII 回退 + 差分数值钉定 | 候选立项时逐函数标注 C7 结论 |
| R3 | **交付链断裂** | 打包产物缺 `_dlr_core` → 静默降级，仍「看起来正常」 | CI `rust-ext` 强制编译 + `build_exe.py --smoke` | 扩导出面后重跑 `build-verify` |
| R4 | **GIL 误解** | 以为「Rust = 并行」，实际 PyO3 调用仍持 GIL 串行 | 现有扩展全为纯函数、微秒级 | 候选不得引入长计算/阻塞调用 |
| R5 | **平台风控耦合** | 平台改版后 Rust 侧解析固化，修复周期从「改一行」变「发版」 | C5 判据 + 只迁不随平台变的部分 | P4 必须逐平台、可回退 |
| R6 | **差分假绿** | 扩展未编译时差分整文件 skip，坏代码也「全绿」 | CI `rust-ext` job 强制编译 | 新差分用例遵守同一 skip 口径 |
| R7 | **安全防线回归** | 掩码/内网判定改动导致凭据明文或 SSRF 可达 | AGENTS 凭据红线 + 判据单源 | 触碰安全函数必须单独评审 |

---

## 8. 附录

### 8.1 复核命令

```bash
# 规模读数（本文 44,474 行的取数口径：根目录 + src 全层）
wc -l *.py src/*.py src/*/*.py | tail -1
wc -l *.py | wc -l; ls src/*.py | wc -l; ls src/platforms/*.py | wc -l
ls src/gui_qt/*.py src/gui_qt/pages/*.py | wc -l

# 现有扩展导出面（与 .pyi 对账）
grep -n '#\[pyfunction\]\|#\[pymodule\]' rust/src/lib.rs
grep -n '^def ' src/_dlr_core.pyi

# 接线点（派发头）
grep -rn '_dlr_core_mod' main.py src/stream_select.py

# 安全判据的重复实现（P2 的证据）
grep -n 'def _aton_part\|def _ipv4_from_aton\|def _literal_address' src/stream_select.py
grep -n 'def _parse_ip_literal\|def _ipv4_from_aton' src/web_config.py

# 正则热点密度
grep -c 're\.' src/spider.py

# 并发孪生副本
wc -l scripts/douyin_live_recorder_standalone.py src/scheduler.py
```

### 8.2 实测原始输出（2026-12-20，Python 3.13.5）

```text
_tars 整帧解码:        2.9 µs/frame   (20000 次 timeit，3 字段帧)
generate_xbogus:      24.9 µs/call    (3000 次)
抖音三条回退正则:      0.26 / 0.28 / 0.27 ms  (393 KB 合成 HTML，合计 0.81 ms)
urlsplit(变长输入):    2.16 µs
ipaddress.ip_address:  1.26 µs
凭据掩码 re.sub:       3.18 µs/行  (代表性单条简化式；真实实现为 6 条串联)
```

> 解释器版本差异声明：仓库目标为 Python 3.14 / 3.15，上述数据取自沙箱 Python 3.13.5。
> 结论只使用「比例与数量级」（Python 纯计算 ≪ 一次网络等待），不依赖绝对值；若启动任一候选，
> 须按 Phase 1 §7 在 3.14 环境重做同机基线对比。

### 8.3 一句话结论

**只在「纯、小、语义封闭、且不依赖 CPython 版本语义」的叶子上做 Rust 下沉；安全防线的价值来自
「一份判据」而非「更快判据」，因此宁可收敛 Python 侧的重复实现，也不为加速去复刻 stdlib 语义。
调度、网络、编排、框架、签名脚本全部保留 Python。**
