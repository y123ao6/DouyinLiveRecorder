# DouyinLiveRecorder 全仓静态代码审查报告（2026-12-26）

> 审查执行时间：2026-12-26 17:04 ~ 17:45（本机时钟，Windows / x64）
> 审查对象工作区：`D:/DouyinLiveRecorder`，分支 `main`，HEAD = `faad46f`
> **声明：本次审查全程只读，未修改、未创建、未删除任何源文件；本报告是本次审查新增的唯一交付文件（`.workbuddy/` 为 gitignored 项目数据目录，不在源码范围内）。**
> 报告落盘路径说明：按仓库既有惯例（23 份历史报告均位于 `docs/worklog/`）放置；用户指定文件名 `CODE_REVIEW_2026-12-26.md`，当日无同名文件，无需 `_2` 后缀。

---

## 1. 审查概述与背景

### 1.1 触发背景

用户要求对当前工作区根目录下的全部源代码执行一次全面、系统的静态代码审查，**仅分析并记录发现，严禁修改任何源文件**。审查范围覆盖 Python、JavaScript、TypeScript、Node.js、Rust、VBS、Shell 及配置/CI 文件，排除第三方依赖与构建产物目录及锁文件、压缩产物。审查维度包括：代码质量、潜在缺陷、安全漏洞、逻辑错误与死代码；同类问题归类合并并举例，避免逐条重复罗列。输出为结构完整的 Markdown 报告，含逐文件记录、严重度分组、详细影响分析、修复优先级与后续行动项。

DouyinLiveRecorder 是支持 60+ 平台的直播录制工具，提供 CLI / GUI / Web 三入口，技术栈涉及 Python 3.14、PySide6、Starlette、httpx/requests、WebSocket、PyO3/Rust 扩展、Node.js 签名脚本与 ffmpeg 录制链。其安全边界集中在五处：**出站凭据（Cookie/签名头/代理凭据）不越权外带**、**选源 SSRF 与内网隔离**、**Web 面板鉴权与掩码写侧防线**、**发布路径运行时二进制 fail-closed 钉定**、**本地删除守卫与启动清理不越界**。本报告重点核验这五处防线的真实有效性，而非仅核对注释承诺。

### 1.2 本轮最重要的背景事实

以下事实先于逐文件结论成立，决定了后续分组与证据口径（实测时刻 2026-12-26 17:04，取数命令见 §8.3）：

| 事实 | 实测读数 | 判据 |
| --- | --- | --- |
| HEAD / 分支 | `faad46f` / `main` | `git rev-parse --short HEAD` |
| 工作区状态 | 干净：未提交改动 0、untracked 0、缺失跟踪文件 0 | `git status --porcelain \| wc -l` |
| HEAD 冲突块 | 0 / 0（HEAD 可作干净基线，无须取祖先提交） | `git grep -c '^<<<<<<< ' HEAD` |
| Python 语法 | 262 个 `.py` 全部 `ast.parse` 成功，broken 0 | `repo_review_snapshot.py snapshot` |
| 审查范围 | 133 个源/配置文件，66,408 行（另含 `tests/` 160 文件 74,559 行仅作模式扫描与门禁复核） | `review_scope.py` + `dlr_scope_files.tsv` |
| 刻意设计白名单 | 16 条，逐条可在 `AGENTS.md` / `CODE_WIKI` / 历史报告 / 测试锚点查证 | `.agents/skills/code-review-lifecycle/references/dlr-design-whitelist.md` |

### 1.3 本轮结论摘要

| 严重程度 | 数量（同族合并后） | 其中防线失效 / 凭据外带 / SSRF | 其中类型门禁转红 |
| --- | --- | --- | --- |
| 严重（S） | **3** | 3（S-01 首请求 Cookie 外带、S-02 独立副本 SSRF 尾点绕过、S-03 删除守卫通配绕过） | 0 |
| 中等（M） | **23** | 9（凭据脱敏、跨源剥头、STARTTLS、Web 掩码、构建主机门、Node TOFU、符号链接清理、配置排除等） | 1（M-19） |
| 轻微（L） | **6** | 0（结构度量、缓存/死代码、解析细节、小缺陷与 CI 备案） | 0 |

**总体判断**：代码整体工程纪律较强（ruff 0 错、格式 252 文件全绿、JS 哈希 5/5 一致、proto 存根 0 差异、前端 15 处 `innerHTML` 动态插值 0 处漏转义、CI 4 个 pytest job 依赖齐备），但存在 **3 条经主控独立复跑证实的安全防线失效**：其中 S-01 与 S-02 同属「不可信 URL → 凭据外带 / 内网触达」链路，S-03 是本地删除守卫的 fail-open。另有一条**本地 mypy 门禁转红**（M-19）需优先处置。上轮 13 项中 11 项仍存在或仅部分修复，说明「审查报告 → 整改落地」的闭环尚未形成，建议按 §7 优先级矩阵推进并补回归锁。

---

## 2. 审查范围与方法

### 2.1 范围（实测时刻 2026-12-26 17:04）

`review_scope.py --root .` 全量范围表（含被排除文档与测试，供对照）：

| 区域 | 文件数 | 行数 | 本轮审查方式 |
| --- | ---: | ---: | --- |
| 根目录入口与配置 | 26 | 17,520 | 逐行精读（排除 `.md`/`LICENSE`/`coverage.json`） |
| `src/` 顶层 | 43 | 28,333 | 逐行精读（按职责分 7 区） |
| `src/gui_qt/` | 17 | 4,969 | 逐行精读 |
| `src/platforms/` | 8 | 1,694 | 逐行精读 |
| `src/proto/` | 4 | 745 | 只核生成物与 `.proto`/`.pyi` 同步性 |
| `src/javascript/` | 5 | 1,928 | 精读 4 个手写 JS；`crypto-js.min.js` 仅核 SHA256 |
| `web/` | 4 | 3,244 | 逐行精读 |
| `scripts/` | 18 | 8,515 | 逐行精读 |
| `.github/` | 13 | 2,591 | 逐行精读 + 同源对账 |
| `rust/` | 4 | 1,756 | 逐行精读 `src/lib.rs` + Cargo 配置 |
| `config/` | 2 | 188 | 脱敏基线核对 |
| `tests/` | 160 | 74,559 | 模式扫描 + 收集闸门 + 门禁相关文件定点复核 |
| `docs/` | 46 | 34,236 | 仅历史报告遗留项与同源性核对，不评正文 |
| `.agents/` | 108 | 13,783 | 仅加载审查流程与白名单，不评正文 |
| `i18n/` | 5 | 5,859 | 键集合与四语一致性对账，不评正文 |
| 其他（`.venv`/产物/`uv.lock`/`egg-info` 等） | — | — | 排除 |

**实际逐行精读范围**：133 个源/配置文件，66,408 行（§6 逐文件索引全覆盖，含「无发现」行）。
**排除项与理由**：`node_modules`、`vendor`、`.venv`/`venv`、`dist`、`build`、`out`、`coverage*`、`*.egg-info`、`.git`、`.workbuddy`（第三方/构建产物/运行期缓存）；`uv.lock`、`*.pdb`、`*.ico`、`.mo`/`.po`（锁文件与二进制/翻译产物）；`src/javascript/crypto-js.min.js` 正文（第三方压缩库，仅核字节哈希）；`docs/**` 与 `*.md` 正文（文档，仅同源核对）；`i18n/` 正文（仅键集合抽样）；`LICENSE`、`coverage.json`、`.zcode/config.json`。以上与 `dlr.md` 默认排除清单一致。

### 2.2 方法

1. **基线自证**：`review_scope.py --root .` 与 `repo_review_snapshot.py snapshot` 生成系统临时目录 sha256 基线及冲突/AST/分区事实快照；收尾 `--check` 复核 0 漂移（§附录 A）。
2. **共享简报与白名单**：`%TEMP%/review-brief-2026-12-26.md` 固定只读硬约束、已实证仓库状态、16 条刻意设计白名单、严重度口径与回传格式；14 个分区审查代理均先读同一份简报，避免同一约定在不同区判定漂移。
3. **分区逐行精读**：14 个只读代理按 2k–11k 行/区划分（含 `src/spider.py` L1–L3600 / L3601–L7174 切分），每区回传「覆盖确认 + 最多 20 条发现 + 范围性卫生扫描结果」。
4. **结构预扫**：`ast_probe.py` 全量 262 个 `.py`（阈值：函数 ≥200 行、嵌套 ≥6 层、形参 ≥9 个、未用 `with` 的 `open()`、无 `timeout` 子进程、`except: pass` 邻近 ±4 行归因注释判定）。
5. **高危模式横向扫描**：`shell=True`、`eval/exec`、`pickle/marshal`、`yaml.load`、`verify=False/CERT_NONE`、裸 `except`、`0.0.0.0` 绑定、`innerHTML`、`TODO/FIXME`、硬编码凭据形态、无超时子进程、随机/弱哈希用法。
6. **同源性对账**：`pyproject.toml` ↔ `requirements.txt`（17/17 包名集合差 0）、i18n 四语键集合、5 个 JS 字节 SHA256 与 `_JS_SHA256_EXPECTED`、`PROTECTED_RUNTIME_DIRS` 与 ignore 文件、CI pytest job 依赖、proto 与 `.pyi` 存根、CI 第三方 action 钉 SHA 比例。
7. **只读静态门禁实跑**（真实 rc，不用管道后 `$?`）：`ruff check` / `ruff format --check` / `mypy` / `mypy --platform linux` / `ty check` / `pytest --collect-only` / `check_annotations.py --root <不存在路径>` / `check_skill_agents_consistency.py` / `check_runtime_pins.py`。
8. **主控独立复核**：所有 S/M 断言由主控回到源码实读或内联只读探针复跑；被推翻/降级的写入 §7.2，不静默删除。

### 2.3 工具版本口径

| 工具 | 本地版本 | 门禁结果 |
| --- | --- | --- |
| Python（`.venv`） | 3.14（AST 262/262 通过） | — |
| ruff | 0.17.8 | `check` rc=0；`format --check` rc=0（252 文件） |
| mypy | 2.5.0 | `mypy` rc=1、`mypy --platform linux` rc=1（同一处，M-19） |
| ty | 1.5.0 | `ty check` rc=0 |
| pytest | 9.2.0 | `--collect-only` rc=0，6658 tests collected |
| check_annotations.py | 仓库自带 | 空判定面 rc=2（fail-closed 成立） |
| check_skill_agents_consistency.py | 仓库自带 | rc=0（7 条目一致） |
| check_runtime_pins.py | 仓库自带 | rc=0（全槽位已钉定） |

**口径说明**：本机 venv 未安装 `black`（CI 使用 ruff 格式链，本机 `ruff format --check` 已绿）；未跑全量 pytest 运行轮与覆盖率门禁，属 §8 未执行项声明。上述版本为**本地口径，未经 CI 同版本验证**。

### 2.4 覆盖边界与诚实声明

- **逐行精读覆盖**：133 个源/配置文件、66,408 行，由 14 个分区代理全部读满（A1–A14 覆盖确认详见 §附录 A）。
- **模式扫描覆盖**：全量 262 个 `.py` AST 判据 + 全量跟踪文件高危正则 + 同源性对账。
- **未逐行精读**：`tests/` 正文（160 文件 74,559 行，仅模式扫描、收集闸门与 `test_danmaku_monitor.py` 定点）；`docs/`、`.agents/`、`i18n/` 正文；`src/javascript/crypto-js.min.js` 正文；`douyin_pb2.py` 第 18 行超长 descriptor 字面量与 4 条超长混淆 JS 行尾部（已改用运行期 DESCRIPTOR 与 grep 面核对）。
- **只读纪律披露**：A9 一次内联探针 `import main` 触发了 `main.py` 导入期的 ffmpeg 进程清理与 `logs/` 归档（属 gitignored 运行期目录，**未触碰任何跟踪源文件**）；此后探针改用 `sys.modules` 桩隔离。基线复核 0 漂移（§附录 A）。
- **并发改盘**：审查期内 `git status --porcelain` 恒为 0，起始与定稿均为 0 项未提交改动，无并发包修复项（§7.3 为「无」）。

---

## 3. 严重问题（S 组）

### S-01 首请求携带用户 Cookie 未校验目标主机（5 处；与 `async_req` 入口缺内网前置判定叠加）

- **位置**：`src/spider.py:2830-2836`（Bigo，主证）；同族 `src/spider.py:6338-6339`（Shopee）、`:5038`（LiveMe）、`:5297`（花椒）、`:6769`（京东）；放大面 `src/async_http.py:341-348`。
- **类型 / 严重度**：安全（凭据外泄 + SSRF）/ 严重。
- **证据**：`if cookies: headers["Cookie"] = cookies`（`:2830-2831`）→ `if "bigo.tv" not in url:`（`:2835`）→ `html_str = await async_req(url, ..., headers=headers)`（`:2836`）。`async_req` 入口 `:341` 仅调用 `utils.is_safe_http_url(url)`（scheme 白名单），不做 `_redirect_hop_rejection_reason` 前置判定；后置钩子 `:689-696` 在请求发出后才拒绝。
- **主控复核**：实读源码确认；A3 与 A4 的内存桩分别证实向 `https://evil.example.com/share/123` 发出 `Cookie: session=SECRET`，以及 `https://bigo.tv.evil.com/` 因子串命中被误当官方直链。
- **影响**：用户配置 Bigo/Shopee 等平台 Cookie 后，任意写入 `URL_config.ini` 的第三方分享落地页会在**任何 host 校验之前**收到完整 Cookie；若落地页为内网地址（如 `http://127.0.0.1:6379/`），`async_req` 会先把 Cookie 与请求体送达内网服务再由响应钩子拒绝，形成「凭据外带 + 内网副作用」复合风险。
- **修复建议**：① 首请求前用 `urlparse().hostname` 做精确/`.`后缀白名单 + `web_config._host_internal_reason` 判定，不可信落地页剥离 `Cookie`；② 字符串子串判断改为 host 后缀判定；③ `async_req` 入口在 `handle_proxy_addr` 后调用 `_redirect_hop_rejection_reason(url, effective_proxy)` 前置拒绝，与 `sync_req:416`、`get_response_status:762` 对齐。补 5 个平台的反向凭据用例。
- **修复成本**：中。

### S-02 独立发行副本 SSRF 离线主机名判据缺尾点归一与内部名清单

- **位置**：`scripts/douyin_live_recorder_standalone.py:376-381`（`_INTERNAL_HOST_EXACT`/`_INTERNAL_HOST_SUFFIXES`）、`:469-487`（`_untrusted_stream_target_reason`）；对照主线 `src/web_config.py:321-331`（`_strip_host_port` 末尾 `rstrip(".")`）。
- **类型 / 严重度**：安全（SSRF 防线失效）/ 严重。
- **证据**：`host = parts.hostname or ""`（`:478`）→ `lowered = host.lower()`（`:484`）→ `if lowered in _INTERNAL_HOST_EXACT or any(lowered.endswith(suffix) ...)`（`:485`），全程无 `.strip().rstrip(".")`。
- **主控复核**：内联只读探针实测：
  ```
  http://127.0.0.1./x.flv          -> None（放行）
  http://localhost./x.flv          -> None（放行）
  http://metadata.google.internal./x -> None（放行）
  http://127.0.0.1/x.flv           -> 回环地址(127.0.0.1)（拒绝）
  ```
  另缺主线 `.home.arpa/.invalid/.test/.onion/.i2p` 与 `ip6-localhost/ip6-loopback` 内部名。
- **影响**：独立发行副本的候选流地址在经探针与 ffmpeg `-i` 之前可绕过离线内网闸，触达本机回环或云元数据端点（DNS 重绑定窗口不在本层闭合，但尾点形态属零 DNS 可判定的确定性绕过）。
- **修复建议**：在 `_untrusted_stream_target_reason` 入口对 `host` 做 `.strip().rstrip(".").lower()` 后再做 IP 字面量与内部名判定，并同步主线 `_INTERNAL_NAME_EXACT`/`_INTERNAL_NAME_SUFFIXES`；补 3 条尾点反向用例与主线差分锁。
- **修复成本**：低。

### S-03 删除守卫可被通配符后缀绕过（fail-open）

- **位置**：`scripts/agent_hook_guard.py:103-105`（`_PROTECTED_TAIL_BOUNDARY`）、`:362-376`（`_protected_hit`）、`:432-441`（`_BARE_WIDE_TOKENS`）。
- **类型 / 严重度**：安全（安全防线失效）/ 严重。
- **证据**：`tail = statement[match.end() : match.end() + 1]`（`:369`）；`if tail and tail not in _PROTECTED_TAIL_BOUNDARY: continue`（`:370-371`）；`*` 不在边界集，`logs*` 不在裸通配集。
- **主控复核**：内联只读探针实测 `check_bash_command("rm -rf logs*")` 与 `("rm -rf downloads*")` 均返回 `None`（放行），而 `("rm -rf logs")`/`("rm -rf logs/")` 正确拦截并报 `R-CLEAN-SCOPE`。
- **影响**：`AGENTS.md` 钉死的「运行期产物目录（downloads/logs/backup_config/recordings）一律不动」守卫在最常见的通配符清理形态下失效，`rm -rf logs*` / `Remove-Item -Recurse -Force scripts*` 可不可逆删除用户录制产物与日志。
- **修复建议**：将 `*`/`?` 纳入 `_PROTECTED_TAIL_BOUNDARY`；更稳妥的是先对删除目标做 glob 展开再判是否命中受保护目录；补 `rm -rf logs*` / `downloads*` / `Remove-Item ... scripts*` 反向用例。
- **修复成本**：低。

---

## 4. 中等问题（M 组，同族已合并，共 23 项）

### 4.1 清单（按主题排序）

| 编号 | 位置（代表/含同族） | 类型 | 一句话问题 |
| --- | --- | --- | --- |
| M-01 | `main.py:3447-3455,4653-4662,4704-4713,4814-4816`；`src/{node_install,ffmpeg_install,ffmpeg_linux_download,ffmpeg_master_download,stream_select,ws_client,room,logger}.py` 共 60+ 处 | 安全·凭据泄露 | 异常文本 `e` 未过 `mask_credentials` 直接落轮转日志，异常链亦保留原文 |
| M-02 | `src/utils.py:1198-1208`；`src/async_http.py:601-606` | 安全·凭据 | `is_credential_key` 漏判 `X-Api-Key` 等连字符复合头，跨源剥头失效（潜伏） |
| M-03 | `src/sync_http.py:73-85` | 安全·凭据 | 同步通道跨源重定向未剥 Authorization/Cookie 等请求头（潜伏） |
| M-04 | `msg_push.py:358-371` | 安全·传输 | STARTTLS 失败仅告警后仍明文 `login()` 发送邮箱授权码 |
| M-05 | `src/web_api.py:1235-1255` | 安全·防线绕过 | 重复键配置下 strict ConfigParser 使掩码写侧唯一防线失效 |
| M-06 | `build_exe.py:1127-1128,1607-1611,1659` | 安全·SSRF | 签名文件 `sig_url` 绕过在线来源主机白名单门 |
| M-07 | `src/node_install.py:198-216,253-254,292-293,304-310,327` | 安全·完整性 | Node TOFU 判定 TOCTOU + zip 非独占落盘、无目录锁 |
| M-08 | `src/startup_cleanup.py:138-145,158-161,188-190` | 安全·越界删除 | `__pycache__` 清理未拒符号链接/目录联结点 |
| M-09 | `build_exe.py:1128,1614,1915`；`src/ffmpeg_linux_download.py:680-683` | 缺陷·资源 | 在线清单/签名响应与 tar.xz 解压均无体积上限 |
| M-10 | `src/web_config.py:454-458,879-883`；`src/web_api.py:829-856,1281-1298,1383-1398` | 缺陷·拒绝服务 | DNS 无超时、SSE 无并发上限、`web_port` 无范围校验、文件端点 NUL 未拒 |
| M-11 | `main.py:4877-4897`；`src/config_io.py:281-296`；`src/web_config.py:1181,1192`；`src/utils.py:740-754` | 并发·丢写 | `config.ini` 两把独立写锁并发读改写不互斥 |
| M-12 | `src/collector.py:141-144,211-231,255-258,264-267,494-498,633-635`；`src/ws_client.py:287-296` | 并发·竞态 | 生命周期标志无锁 check-then-set；`connect()` 吞 `CancelledError` |
| M-13 | `src/spider.py:1990-2012,3313-3322,3827-3831,4675-4686,5433-5472,5729,6206,6730-6731,6855`；`src/stream.py:967-975,1200,1313-1328`；`src/stream_select.py:1484-1519`；`main.py:2585`；`src/ui_scale.py:57-62`；`src/ui_theme.py:32-49`；`src/recorder_status.py:66`；`src/platforms/bilibili.py:378-388` | 缺陷·空值/类型 | 平台流地址解析空值/类型边界族与 `record_url` 兜底不一致 |
| M-14 | `src/spider.py:611-616,3076,3093,4631,5411-5412,6075-6112,6602,6793,6814,6832`；`main.py:1516-1535`；`src/stream.py:607-610`；`src/javascript/migu.js:139-140,317-324,378` | 安全/缺陷·注入 | JSON/URL/脚本参数手工拼接与参数走私族 |
| M-15 | `src/platforms/_tars.py:25-32,59-68,80-94,163-178,217-224`；`rust/src/lib.rs:555` | 缺陷·契约 | Tars 长度读绕过 `_need`；Rust `trim()` 与 Python `strip()` 差分漂移 |
| M-16 | `src/gui_qt/main_window.py:1042-1079,1095-1136,1192-1203,765-778`；`src/ui_icons.py:103-141,174-192` | 缺陷·数据/启动 | GUI 配置覆盖、启动期异常与 ICO 落盘前校验缺口 |
| M-17 | `web/app.js:243-259,2204-2215`；`src/web_tray.py:297-315,519-531`；`src/web_api.py:1486-1490`；`src/web_models.py:56-62`；`src/gui_qt/main_window.py:1042-1079`；`i18n.py:298-303` | 缺陷/逻辑·状态 | 前端超时与横幅、前后端状态/缓存一致性族 |
| M-18 | `.gitignore:7,218-219`；`.dockerignore:132-140`；`Dockerfile:178-179`；`docker-compose.yaml:12` | 安全·配置 | 凭据排除为两文件名黑名单，上传目录 `config/icons`、`config/fonts` 未排除 |
| M-19 | `tests/test_danmaku_monitor.py:122` | 门禁·类型 | `# type: ignore[return-value]` 未覆盖 mypy 2.5.0 的 `no-any-return`，门禁转红 |
| M-20 | `src/danmaku_monitor.py:50,109-120`；`src/platforms/twitch.py:35,38-49,114-116` | 缺陷·资源边界 | 弹幕轮转退避期无字节上限；Twitch 半行缓冲无上限且 `start()` 不重置 |
| M-21 | `StopRecording.vbs:437-445,453`；`src/http_config.py:36-45`；`build_exe.py:1547-1551,1598-1630`；`src/config_io.py:414-422`；`web.py:339-360,413-419`；`scripts/agent_hook_guard.py:95,312-321,407-430`；`scripts/douyin_live_recorder_standalone.py:1946-1953,1966-1986` | 逻辑/缺陷·契约 | 发布/运维脚本与配置写回死路径、契约失配族 |
| M-22 | `scripts/check_annotations.py:282-318,329-338,545-549` | 逻辑·门禁假绿 | JS/CSS 注释剥离不识别字符串字面量，等价性校验可假绿 |
| M-23 | `scripts/smoke_test.py:88-92,114-162,211-229,471-478` | 缺陷·契约 | 配置畸形校验漏 `url/path/method`，退出码 2 契约破口 |

### 4.2 详细说明与潜在影响分析

#### M-01 凭据与异常文本脱敏缺口族（60+ 处）
- **证据**：`main.py:3447-3455` 的 `except Exception as e: logger.warning(..., record_url=utils.mask_credentials(record_url), ..., e=e)` 是典型「只脱敏 URL、不脱敏异常对象」；同型分布于 `main.py:4653-4662,4704-4713,4814-4816`、`src/node_install.py:406`、`src/ffmpeg_install.py:863,867`、`src/ffmpeg_linux_download.py:451-459,626-665,756-762`、`src/ffmpeg_master_download.py:500,513-534,766`、`src/stream_select.py:786-808,887,1187`、`src/ws_client.py:261,387`。`src/room.py:180,351` 虽对消息文本脱敏，但 `raise RuntimeError(...) from e` 保留原始异常链，`src/spider.py:1065` 的 `logger.exception` 会打印完整 traceback。
- **影响**：httpx/requests 的连接/代理异常 `str(e)` 可内嵌 `http://user:pass@proxy` 或带签名的原始 URL，写入 `logs/` 长期轮转留存（300KB/份、保留多份）。`tests/test_exception_log_masking.py` 的棘轮只扫含出站标记的函数体，未覆盖调度/包装层。
- **建议**：在 `src/logger.py` 的 patcher 层统一对所有日志消息过 `utils.mask_credentials`（治本），并逐点把 `e=e` 改为 `e=utils.mask_credentials(str(e))`；`src/room.py:180,351` 改 `from None`。成本：中。

#### M-02 / M-03 跨源剥头覆盖不足与同步通道缺口
- **证据**：`src/utils.py:1206-1208` 的 `bare = lowered.lstrip("x-_")` 与 `candidate.startswith(key)` 使 `X-Api-Key` 归一化后为 `api-key`，不匹配 `_SECRET_KEYS` 中的 `apikey`；A7 用 MockTransport 实测 302 跨源后 `x-api-key=LEAKME` 到达落地跳。`src/sync_http.py:82-85` 的 `redirect_request` 只复检内网，CPython 3.14 stdlib 仅剔除 `content-length/content-type`，Authorization/Cookie 全量复制。
- **影响**：当前全仓 grep `X-Api-Key` 等头 0 处调用点，属**潜伏防线缺口**；一旦新增平台或自定义头即触发跨源凭据外带。`sync_http.py` 当前无生产 importer（`:120-123` 已登记），风险同样潜伏。
- **建议**：`is_credential_key` 归一化补 `lower().replace("-", "").replace("_", "")` 后匹配（保留反向见证 `X-Api-Version`）；同步通道 `redirect_request` 复用 `strip_cross_origin_credentials` 同款剥头。成本：低。

#### M-04 SMTP STARTTLS 失败仍明文登录
- **证据**：`msg_push.py:358-371`：`except smtplib.SMTPException` 仅 `logger.warning("SMTP 服务器不支持 STARTTLS，本次将以明文发送邮箱授权码...")`，随后**无中止逻辑**直接 `smtp_obj.login(login_email, email_pass)`。
- **影响**：非 SSL 分支下，中间人可选择性剥离 STARTTLS 响应，客户端仅打 warning 即明文 SMTP AUTH 发送邮箱授权码（等同邮箱口令）。上轮 M10 已登记，至今未修。
- **建议**：升级失败即返回 `{"success": [], "error": receivers}` 中止；确需兼容老旧服务器时引入显式 `require_starttls=false` opt-in。成本：中。

#### M-05 Web 掩码写侧守卫在重复键配置上失效
- **证据**：`src/web_api.py:1235-1255` 用 `configparser.ConfigParser(interpolation=None)`（默认 `strict=True`）读 `old_value`，而读侧 `src/web_config.py:42` 与 `src/config_read.py:38` 均用 `strict=False`；任一节出现重复键即抛 `DuplicateOptionError` → `except Exception: old_value = ""`，使 `_looks_like_secret_value(old_value)` 失效。A5 用 TestClient 实测：另节存在重复键时，GET 回显 `{'mywebhook': '***'}`，PUT `'***'` 返回 200 并把真实凭据覆盖为字面 `***`。
- **影响**：`AGENTS.md` 钉死的「`'***'` 掩码跳过是写入侧唯一防线」失效，任何直打 `PUT /api/config` 的调用方（或前端跳过逻辑失效时）都能静默破坏凭据配置。
- **建议**：`old_value` 改用同款 `_tolerant_config_parser()`；降级空串不得放宽掩码守卫，并补「另节重复键 + 值型凭据 `'***'` 提交」反向用例。成本：低。

#### M-06 发布构建 sig_url 绕过在线主机白名单门
- **证据**：`build_exe.py:1607-1611` 对清单 `url` 调 `_pin_source_url_allowed` 并注释为「在线层唯一的取数咽喉」；但 `:1659` 直接把 `_format_pin_url(entry.get("sig_url",""), slot)` 传入 `:1127` 的 `urllib.request.urlopen(sig_url, timeout=60)` + `resp.read()`（无大小上限）。
- **影响**：静态 `_RUNTIME_GPG_SIGNATURES` 表被改坏/注入内网或云元数据地址时，纵深防御失效，构建机可被 SSRF 并无上限读响应进内存。
- **建议**：`sig_url` 同样过 `_pin_source_url_allowed` 并限制响应字节上限；注释口径与实现对齐。成本：低。

#### M-07 Node 安装 TOFU TOCTOU 与 zip 非独占落地
- **证据**：`src/node_install.py:199` `has_baseline = hash_file.exists()`，`:200` 据此放行，`:216` 再次 `if hash_file.exists():` 否则 `:253` `_record_zip_sha256(...); return True`；`:292-293` 用可预测文件名 `Path(execute_dir) / full_file_name`、`:304-310` `open(zip_path, "wb")` 非独占且无目录锁，对照 ffmpeg 三链的 `install_lock + open_exclusive`。
- **影响**：基准在两次 `exists()` 之间被删除时，未设 `DLR_NODE_ALLOW_TOFU` 也会首次记账并解压执行未校验二进制；两实例并发下载同版本可互删共享 zip/哈希文件，悬空符号链接占位时 `open(...,"wb")` 可写任意目标。
- **建议**：一次读取结果驱动分支（或复查 `allow_tofu`）；复用 `install_lock` + `open_exclusive` 并拒绝符号链接缓存路径。成本：中。

#### M-08 启动期 `__pycache__` 清理未拒符号链接/联结点
- **证据**：`src/startup_cleanup.py:188` 仅 `if not cache.is_dir(): continue`，`:138-145` `for entry in sorted(cache.glob("*")): ... entry.unlink()`，全程无 `is_symlink()` 检查。
- **影响**：A8 用 `%TEMP%` 目录联结点探针实证目标目录内 `user.pyc` 被删除，违反模块头「不越界」承诺；在共享目录/多用户环境下可造成越界删除。
- **建议**：`cache.is_symlink()` 为真即跳过并告警；删除前确认 entry 非链接。成本：低。

#### M-09 在线响应与 tar.xz 解压无体积上限
- **证据**：`build_exe.py:1128`（`sig_path.write_bytes(resp.read())`）、`:1614`（`raw = resp.read()`）、`:1915`（`json.loads(resp.read())`）；`src/ffmpeg_linux_download.py:680-683` `tf.extractall(tmp, filter="data")` 仅防路径穿越，不限制解压后字节数（zip 链已有 `utils.unzip_file` 的 4GB/8GB/100x 上限）。
- **影响**：上游或劫持端返回超大清单/高压缩比归档可耗尽构建机内存或写满应用所在卷。
- **建议**：统一分块限长读取（数 MB）；tar 逐成员累计解压字节与压缩比并复用 `unzip_file` 判据。成本：中。

#### M-10 Web 端点资源与输入边界（4 子项）
- **证据**：`src/web_config.py:457` `socket.getaddrinfo(...)` 无超时且全仓 `setdefaulttimeout` 实测 0 处（可被挂满 anyio 默认 40 worker）；`src/web_api.py:829-856` SSE 仅有断开检测与连续错误上限，无全局并发连接上限且不在 `_PUBLIC_BUDGET_PATHS`（`:288`）；`src/web_config.py:879-883` 与 `src/web_api.py:1281-1298` 对 `web_port` 无 1..65535 校验（A5 实测写入 `999999` 返回 200，`web.py:283` 直接交 uvicorn 导致面板起不来）；`src/web_api.py:1383-1398` 文件端点未拒 NUL/控制字符，POSIX `realpath` 触发 `ValueError` 未捕获 → 500，`os.stat` 无 `OSError` 容错。
- **影响**：默认无认证部署下，LAN 侧可通过慢 DNS 或大量 SSE 连接耗尽线程池/连接资源；一次配置写错可致下次面板无法启动。
- **建议**：DNS 有界超时并失败按 `DNS_UNRESOLVABLE_REASON_PREFIX` 拒绝；SSE 全局并发上限或纳入 IP 预算；`web_port` 夹取/拒收；入口拒 NUL/控制字符并统一包 `OSError/ValueError`。成本：中。

#### M-11 `config.ini` 双写锁不互斥
- **证据**：`main.file_update_lock`（`main.py:303`）被 `utils.update_config`（`src/utils.py:740-754`）与 `src/config_io.py:281-296` 持有；`src/web_config.py:1181,1192` 的独立 `_config_write_lock` 被 `update_config_line` 持有，`main.py:4888` 的 `_sync_ssl_disable_platforms` 与 `src/gui_qt/main_window.py:589` 仅取后者。两把锁都对 `config/config.ini` 做读改写。
- **影响**：Cookie/token 回写与 SSL 平台追加、GUI/Web 行级改配置并发交错时，后写者基于旧快照覆盖对方单键改动（丢 Cookie 或丢 SSL 豁免项）。
- **建议**：统一单一写锁事实源，或固定锁序 `file_update_lock → _config_write_lock` 并在所有 config.ini 写路径同时取两锁。成本：中。

#### M-12 生命周期标志竞态与取消语义破坏
- **证据**：`src/collector.py:264-267,494-498,633-635` 三处 `if not self._room_closed_reported: ...; self._room_closed_reported = True` 分处 stop 线程、`_run` 线程与事件循环线程，无锁；`:141-144,211-231,255-258` `_stop_called` 在 `_rollback_start` 中未复位；`src/ws_client.py:287-296` `except asyncio.CancelledError:` 清理 `self._ws = None` 后 `break` 而非 `raise`。
- **影响**：意外掉线与 stop() 并发时 `room_closed` 事件双投、面板计数虚增；启动回滚后重试 start 再 stop 会早退导致采集线程/SRT 句柄泄漏；`asyncio.wait_for(ws.connect(), ...)` 拿不到 `TimeoutError`，破坏结构化取消语义。
- **建议**：用同一把 `threading.Lock` 包住 check-and-set；`_rollback_start` 复位 `_stop_called`；`CancelledError` 清理后 `raise`。成本：中。

#### M-13 平台流地址解析空值/类型与 `record_url` 兜底缺陷族
- **代表位置与证据**：
  - `src/spider.py:3313-3322` SOOP：`cast(str, _view_url_data.get("view_url", ""))` 后直接拼 `?aid=` 并置 `is_live=True`，CDN 失败时产出 `'?aid=KEY'` 假地址；
  - `src/spider.py:1990-2012` B站：`durl` 为 `null`/非列表时跳过 v2 `getRoomPlayInfo` 主回退；
  - `src/spider.py:5729,6206,6855` 映客/浪Live/京东：`record_url = m3u8_url` 使纯 FLV 房间 `record_url` 为空（与「两路皆空才判无源」矛盾）；
  - `src/spider.py:5433-5472` ShowRoom：`if json_str:` 无 else，空响应时 `is_live=True` 未收回；
  - `src/spider.py:3827-3831` Flextv `cast(str, ...)`、`src/spider.py:6730-6731` 淘宝 `sorted(None)`、`src/spider.py:4675-4686` 百度空流 ID 拼坏地址；
  - `src/stream.py:967-975,1200` 虎牙/B站容器元素未判型，`src/stream.py:1313-1328` `spec=True`/`url_type="all"` 下 `record_url` 兜底不一致；
  - `src/stream_select.py:1484-1519` h265 过滤被 `record_url` 通道绕过；
  - `main.py:2585` `if "play_url_list" in json_data:` 缺 None 短路（上轮 M1）；
  - `src/ui_scale.py:57-62` `int(float(text))` 漏捕 `OverflowError`（上轮 M3，坏配置 `inf`/`1e999` 致 GUI 起不来）；`src/ui_theme.py:32-49` 系统外观探测仅捕 `OSError`；`src/recorder_status.py:66` 锁块仅捕 `(RuntimeError, IndexError)`；`src/platforms/bilibili.py:378-388` `user_info: null` 触发 `AttributeError`。
- **影响**：约 15 处独立边界缺陷，典型后果是「在播房间被误判离线且因静默契约无任何日志」或「坏 URL 进入探针/ffmpeg 空转」，直接损害录制可靠性。
- **建议**：统一用 `_dig_str`/`_dig_list` 与 `isinstance` 判型；`record_url` 一律按 `m3u8_url or flv_url` 计算；`except (ValueError, OverflowError)` 与 `main.py:2585` 补 None 短路；逐项补畸形响应反向用例。成本：中（可通过一个通用安全取值 helper 收敛）。

#### M-14 URL/JSON/脚本参数手工拼接与参数走私族
- **证据**：`src/spider.py:4631,6602,6793,6814,6832` 将 `room_id`/`live_id`/`author_id` 裸拼进 JSON 字符串；`:5411-5412` `room_id = url.split("room_id=")[-1]` 未截断 `&foo=bar`；`:6075-6112` 等 8 处未编码 ID/`anchor_name` 拼路径与查询串；`:3076,3093` SOOP `bj_id` 未编码；`:611-616` 与 `src/stream.py:607-610` 硬编码 `&codec=`；`main.py:1516-1535` `f'--record_name "{record_name}"'` + `"python" in script_command` 子串判据（上轮 M6）；`src/javascript/migu.js:139-140,317-324,378` 签名 URL 追加未编码且 `malloc` 未判 0。
- **影响**：含 `"` 的房间号破坏 JSON 结构或注入额外键；含 `&`/`#`/`../` 的 ID 造成参数走私与 CDN 路径改写；含 `"` 或反斜杠的保存路径经 `shlex.split` 损坏参数，录后脚本静默失效。主控复核确认录后脚本**不是命令注入**（全程 argv 列表、无 `shell=True`）。
- **建议**：`json.dumps` 构造 JSON body；`urllib.parse.quote(..., safe="")` / `urlencode` / `URL.searchParams.set`；查询分隔符按 `urlsplit().query` 判定；`shlex.join` 逐个转义参数；Python 解释器判据改按首 token 精确匹配。成本：低～中。

#### M-15 Tars 协议边界契约与 Rust/Python 差分漂移
- **证据**：`src/platforms/_tars.py:25-32` 模块头承诺「每个长度经 `_need` 消费、畸形帧降为 ValueError」，但 `:60,66` `_take_head` 直接下标、`:81` `_skip` 直接读 `self._data[self._pos]`、`:87` `struct.unpack_from`、`:164-178` 数值读取均未过 `_need`；`rust/src/lib.rs:555` `input_text.trim()` 与 Python `str.strip()` 在 `\x1c-\x1f` 上语义不一致（A11 实测 10,000 条随机串 49 处差异，如 `"\x1f CON"` Rust 得 `"CON_"`、Python 得 `"CON"`）。
- **影响**：截断虎牙 Tars 帧抛 `IndexError`/`struct.error` 而非约定 `ValueError`，防线注释制造「已统一收口」错觉；Rust 扩展与纯 Python 回退在文件名清洗上产生不同结果，违反「语义唯一基准 = Python」。
- **建议**：头与长度读取统一经 `_need`、拒负容器 size、为 `_skip` 加深度上限（对齐 Rust `TARS_MAX_DEPTH=256`）；Rust 改 `input_text.trim_matches(py_isspace)` 并补差分用例。成本：中。

#### M-16 GUI 配置覆盖与启动健壮性族
- **证据**：`src/gui_qt/main_window.py:1122` 只拦 `config_change_verdict(...) == "conflict"`，而 `src/gui_qt/shared.py:399` 定义 `"reload"` 为「磁盘被改过但编辑器无改动：静默跟随磁盘」，`:1136` 却照写旧 `editor_text`；`:1096-1098` `os.makedirs`/`open(..., "w")` 在 `:1100` `try` 外；`:1110` 早退未同步 `_config_baseline`；`:1201-1202` `except OSError: return True` fail-open；`src/ui_icons.py:103-141` `probe_ico_sizes` 只查目录头尺寸不查 `bytes_in_res`/`image_offset`，A10 实测 38 字节无图像负载 ICO 返回 `ok=True`；`:181` 与 `main_window.py:767` 在 512KB 上限判定前全量 `read_bytes()`/`f.read()`。
- **影响**：录制子进程回写 `URL_config.ini` 后点保存会用旧文本覆盖外部改动；只读配置目录/占用文件导致 GUI 启动即崩；`has_room_config` fail-open 可复现 `input()` 无输出挂起；坏 ICO 落盘后才被 `QIcon.isNull()` 拒收，大文件可先撑爆内存。
- **建议**：`"reload"` 分支先 `load_url_config()` 再返回；把建目录/建空文件纳入 try；早退前同步基线；`has_room_config` OSError 返回 False；ICO 校验 `bytes_in_res>0` 且偏移范围合法；GUI 侧先 `os.path.getsize` 再单次读取调用 `install_icon_bytes`。成本：中。

#### M-17 前端/后端状态一致性与配置生效缺陷
- **证据**：`web/app.js:243-259` `api()` 在 `fetch` 返回响应头后即于 `finally` 清除 abort 定时器，随后 `:259` `await resp.text()` 无超时保护；`:2204-2215` 无认证风险横幅仅在初始化调用一次，开启认证后不撤销；`src/web_tray.py:519-531` `_poll` 在 `stop_when is None` 时立即 return，与 `:300` 注释「定时器是 Ctrl+C 唯一落地点」矛盾；`src/web_api.py:1486-1490` 图标上传回显绝对路径且 `src/ui_fonts.py:133-134` 空清洗名回落 `custom_font.ttf`；`src/web_models.py:56-62` 注释高估 `_read_json_body` 校验范围；`src/scheduler.py:159,175,180,203` `_probe_seq` 生产侧只增不读；`src/gui_qt/main_window.py:1054` 状态栏文案按 mtime 缓存未按语言失效；`i18n.py:298-303` `set_language` 非原子切换 `_current_language` 与 `_tr`。
- **影响**：响应头到但 body 卡住时前端轮询链永久冻结；认证已开启但横幅仍提示「未启用认证」；语言切换、托盘 API 契约与配置提示出现状态不一致；绝对路径回显与对外不回显绝对路径口径冲突。
- **建议**：把 `clearTimeout` 移到 `resp.text()` 完成后；保存认证成功/`showLogin()` 时移除横幅；无 `stop_when` 时不起定时器并纠正注释；响应只回文件名；缓存键并入语言码；`set_language` 先构 translator 再在同一锁内替换两个全局。成本：低～中。

#### M-18 凭据/上传目录排除为文件名黑名单
- **证据**：`.gitignore:7` 注「config/*.ini 含凭据信息需忽略」，但 `:218-219` 与 `.dockerignore:133-134` 仅列 `config/config.ini`、`config/URL_config.ini`；`Dockerfile:178-179` 注释承诺排除 `config/*.ini` 却整树 `COPY`；A14 实测 `git check-ignore --no-index -v config/foo.ini` 不命中；`config.ini:158-159,169-171` 面板导入图标/字体写入 `config/icons/`、`config/fonts/`，两侧 ignore 均未排除。
- **影响**：新增任意 `config/*.ini` 凭据文件会误入库并烘焙进对外镜像；宿主机上传的 `.ico`/字体随 `docker build` 固化进镜像。当前 `config/` 无此类文件，属**潜在风险 + 文档承诺与实现不符**（按白名单规则，文档与代码矛盾须按缺陷计）。上轮 M12 遗留。
- **建议**：两侧改 `config/*.ini`、`config/icons/`、`config/fonts/` 通配排除，并补机检锁钉住规则形态与 `Dockerfile` 注释同源。成本：低。

#### M-19 mypy 类型门禁转红
- **证据**：`tests/test_danmaku_monitor.py:122` `return next(r for r in hub.snapshot(0)["rooms"] if r["name"] == "房间A")  # type: ignore[return-value]`；本地 `mypy 2.5.0` 与 `mypy --platform linux` 均报 `error: Returning Any from function declared to return "dict[str, Any]" [no-any-return]`（rc=1）。
- **影响**：`run_gates.py` / CI typecheck 在本机口径下转红，掩盖真实类型回归；`type: ignore` 精确码与 mypy 版本升级不同步。
- **建议**：改为 `# type: ignore[no-any-return]` 或用 `cast("dict[str, Any]", next(...))` 消除忽略，并核对 CI mypy 版本。成本：极低。

#### M-20 弹幕边车轮转退避期与 IRC 半行缓冲无上限
- **证据**：`src/danmaku_monitor.py:50,109-120` `_ROTATE_RETRY_BACKOFF_SECONDS = 300.0`，退避期内 `if fh.tell() >= _ROTATE_BYTES and not _rotate_in_backoff(path):` 跳过轮转但照常追加，无累计硬顶；`src/platforms/twitch.py:35,114-116` `self._line_buf = _parts.pop()` 无上限且 `start()` 未清 `_line_buf`。上轮 L1/L2 遗留。
- **影响**：`.1` 备份长期被占用时，按 80 房×10 条/秒估算 300s 内 JSONL 可涨至约 36MB；IRC 连续无 `\n` 帧（单帧上限 8MiB）可无限累积 `_line_buf`，重连后残留半行拼到新连接首行致首条弹幕误解析。
- **建议**：退避期累计超 `2 × _ROTATE_BYTES` 强制落新路径或停写告警；`start()` 清零 `_line_buf` 并设长度上限（如 64KB）。成本：低。

#### M-21 发布/运维脚本与配置写回死路径、契约失配族
- **证据与影响**：
  - `StopRecording.vbs:441,453` killTree 主分支与 WMI 回退补刀均硬编码 `ProcessIdentityStillMatches(pid, PROCESS_FFMPEG)`，而 `:193-199` 的 `recorderList` 只收主进程，导致补刀恒不触发（上轮 M11 遗留）；
  - `src/http_config.py:36-45` `set_https_recording` 仍保留 `set_stream_ssl_verify(not value)` 联动，主线热更新不调用但未来误传 `True` 会关掉全部拉流证书校验（上轮 M13 遗留，风险受控）；
  - `build_exe.py:1547-1551,1598-1630` 月末解析 `for asset in release.get("assets", [])` 未判类型，GitHub API 返回 `assets: null` 时 `TypeError` 穿透 adopt 回退直接中断构建（A2 实测）；
  - `src/config_io.py:414-422` `_redact_ini_secrets` 逐键重写丢缩进，多行值续行变成顶格独立键（A9 探针实测）；
  - `web.py:339-360,413-419` `recorder_thread.start()` 早于 `try:` 起点，L350-395 抛异常时 finally 清理不执行；
  - `scripts/agent_hook_guard.py:95,312-321,330,407-430` `:314` 注释承诺 `git checkout -- 具体文件` 不拦，实测仍命中 R-CLEAN-SCOPE（与放行面承诺矛盾，诱导加 `|| true` 绕过）；
  - `scripts/douyin_live_recorder_standalone.py:1946-1953,1966-1986` 写 `q`/`flush()` 无超时且位于 `terminate()` 之前，注释声称的三级兜底在管道满时不可达。
- **建议**：逐项按「传入实际进程名 / 拆开 SSL setter / 校验 `assets` 为 list / 逐行脱敏保留结构 / 前移 try / 只对宽范围 git discard 进删除面 / 写 q 放带预算守护线程」修复；涉及 VBS（UTF-16）与 Hook 的改动须补反向用例。成本：中。

#### M-22 JS/CSS 注释剥离不识别字符串字面量，等价性门禁可假绿
- **证据**：`scripts/check_annotations.py:282-318,329-338,545-549` 逐字符扫描 `//` 与 `/*`，不识别字符串/模板/正则状态；A13 探针 `const u = "https://cdn.example/a"; render();` 与 `render2();` 均得签名 `['const u = "https:']`，等价性判据宣布「只改了注释」而实际改了逻辑。
- **影响**：`check_annotations.py --baseline` 是纯注释重构的核心门禁，对 JS/CSS 可产生假绿，掩盖逻辑误改。
- **建议**：改用感知字符串/模板/正则状态的词法器剥离注释，或限定该门禁只对 `.py` 生效并对 JS/CSS 明确声明不覆盖；补「URL 字符串含 `//` + 同行改逻辑」的反向用例。成本：中。

#### M-23 `smoke_test.py` 配置畸形校验漏 `url/path/method`
- **证据**：`scripts/smoke_test.py:88-92,114-162,211-229,471-478` `_SHAPE_REQUIREMENTS` 只校验 `headers/expect_json/expect_contains`，`_resolve_url` 直接 `raw.startswith("http://")`、`method_raw.upper()`；A13 探针 `[{"url":123}]`、`[{"url":"/","method":123}]` 抛裸 `AttributeError` rc=1。
- **影响**：与文件头「任意形态畸形前置拒绝 rc=2」契约不符；`_ci_web_smoke.sh` 与 retry action 会把配置错误读成面板故障并重试（浪费 CI 时间与误判故障源）。
- **建议**：在 `_validate_check_item` 前置校验 `url/path/method` 为 JSON string（显式 `null` 按缺省处理），失败统一 rc=2；补畸形用例。成本：低。

---

## 5. 轻微问题（L 组，同族已合并，共 6 项）

### L-01 结构度量与异常吞噬备案（线索，不逐条判缺陷）
- **位置**：全仓 AST 扫描（`ast_probe.py` 阈值：函数 ≥200 行 / 嵌套 ≥6 层 / 形参 ≥9 个 / `except: pass` ±4 行无归因注释 / `open()` 未用 `with` / 无 timeout 子进程）。
- **实测读数**（源码范围，排除 `.agents/`、`tests/`）：长函数 12（最长 `main.py:4973 main` 898 行、`main.py:3915 start_record` 806 行、`main.py:1105 check_subprocess` 494 行）；深嵌套 24（最深 `main.py:3915` 13 层）；多形参 9（`src/ws_client.py:143 __init__` 14 个）；`except: pass` 无邻近归因注释 31 处；`open()` 未用 `with` 8 处；无 timeout 子进程 13 处；疑似未用 import 4 处（`main.py:136,139,157` 为注释锁定的测试 patch 导出，`src/spider.py:12` 为死导入，见 L-03）。
- **影响**：可维护性债务；多数有归因注释与回归锁支撑，不单独造大 diff。建议随功能重构逐步消化，并把 `src/spider.py:12` 死导入纳入清理。

### L-02 无界缓存、共享引用与同步细节
- **位置/证据**：`main.py:2052,2243` `_HY_FAN_ROOM_CACHE`/`_B23_TV_ROOM_CACHE` 无淘汰上限；`src/cookie_cache.py:223,250,504` 返回缓存 dict 与等待者共享同一对象引用（当前生产调用点只读）；`src/async_http.py:36-40,80-89` 客户端缓存键不含环境代理解析结果（代理变更时复用旧 client，SSRF 口径滞留旧值）；`src/scheduler.py:391-397,499-506` `_recording_limit`/`dynamic_mode` 无锁读写（已有 `self._lock`）；`rust/src/lib.rs:531-545` `RSTR_RE_CACHE` 对任意 `rstr` 永久 `Box::leak`（生产恒为 1 键，公开 PyO3 函数理论无界）。
- **建议**：改有界 LRU / 返回 `dict(entry[0])` 副本 / 把 `effective_proxy` 纳入缓存键 / 统一在 `self._lock` 内读写 / 改 `OnceLock<Regex>` 或限制 `rstr` 仅接受生产常量。

### L-03 重复实现、死代码与注释失实族
- **位置/证据**：`src/spider.py:543-589,3180-3202,3271-3286` m3u8 带宽排序三处分叉；`:12,212-241` 死导入与零生产调用方的失效钩子；`:912-916,928-931,2882-2884` 死防御分支与冗余赋值；`:5641-5659` 两处 `get_live_domain` 约 40 行逐字重复；`src/cookie_cache.py:174-192,350-362` `_deliver` 与 `_deliver_generic` 重复；`src/video_postprocess.py:210,220-259` 死赋值与刻意死代码 `segment_video`；`src/gui_qt/pages/dashboard.py:24` `INFO_KEYS` 死常量；`src/gui_qt/settings_dialog.py:120,141-144` 冗余局部 import 与不可达分支；`src/gui_qt/recorder.py:349-385` 停止线程结束未清 `_stop_inflight`；`src/gui_qt/pages/danmaku.py:249-262` 筛选重置未重绘；`src/javascript/liveme.js:317,332,377,387,412,419` 与 `x-bogus.js:9,455,458,481` 隐式全局与死代码；`scripts/check_skill_agents_consistency.py:184,235,253-265` `warnings` 零写入导致「告警即失败」分支不可达且注释与实现不符；`scripts/douyin_live_recorder_standalone.py:2741,1516` 死 CLI 参数 `--loop` 与内层探针超时不一致、`:119-121,1932-1936` 陈旧注释与实现矛盾。
- **建议**：抽公共 helper、删死代码/空规则并修正注释；JS 改动须同步 `_JS_SHA256_EXPECTED` 钉定表。

### L-04 正则、解析与边界细节族
- **位置/证据**：`src/spider.py:4184-4186,7111-7114` 正则 lookahead 漏 `#`；`:4392-4402` `L0001` 重试未复查 `statusCd`；`:4718,5188,5850` 先子串判断再剥 query 致 `split()[1]` 越界；`:4613-4631` 百度随机 `uid` 与固定 `device_id` 不一致；`:7059-7060` `replace("?", ...)` 全局替换所有问号；`:6010-6030` 命名与结构小问题；`src/utils.py:1141-1151,1190` 头部值在逗号处截断导致凭据尾部残留；`src/proxy.py:162-163` `ProxyInfo` 含冒号即放行，缺 IPv6 语法校验；`src/stream.py:763` 快手仅 m3u8 未设 `record_url`；`src/ffmpeg_proc.py:101-103,109,264` `_stage_budget` 1s 保底使预算偏紧、默认 timeout 导入期固化；`src/stream_select.py:750-758,223` 分片行解析顺序偏松、同 host 探针排队等待无上限；`src/ffmpeg_install.py:219-223` 等 3 处 `install_lock` 重入分支跨 `yield` 持 `_HELD_LOCKS_GUARD`；`src/ffmpeg_linux_download.py:422-426,447-450` GitHub API `requests.get` 未用 `with`；4 处 TOFU 哈希基准非原子写（`src/ffmpeg_install.py:544-546` 等）；`src/logger.py:22-31,168` `__all__` 漏 `script_path`；`src/__init__.py:36` 环境变量布尔判定未走 `parse_config_bool`；`src/web_api.py:1390-1398 vs 1413-1421` 单文件/目录分支路径归一化不一致；`src/web_config.py:522-563` `urlparse` 与 WHATWG 对 `\` 解析分歧（待确认实际消费端行为）；`scripts/check_coverage.py:560-577` `_percent` 对非 dict summary 抛 AttributeError rc=1 而非契约 rc=2。
- **建议**：按单项补正则终止符、类型/边界校验、原子写与统一解析口径；同类 `rstrip(".")` 等归一逻辑与主线对齐。

### L-05 CLI/入口与前端小缺陷族
- **位置/证据**：`main.py:623-627` 导入期注册全局 SIGINT/SIGTERM/SIGBREAK 处理器（含 `sys.exit(0)`），与「import main 不应产生进程级副作用」矛盾且 `web.py:261` 先装的处理器被覆盖；`index.html:164-169` `httpToHttps` 全局替换会改写 query 中的 `http://` 参数；`web.py:249-261,414-416` SIGINT 处理器安装后未保存/恢复；`build_exe.py:1945-1951` Windows node zip 解包与其他分支防御口径不齐（无成员白名单/解压上限）；`StopRecording.vbs:194,198,150-156` `Dictionary.Add` 无 `Exists` 守卫、`:526-538` taskkill 返回码丢弃即报成功；`web/app.js:1749,1667` 掩码跳过未按 `data-masked` 限定；`:1351-1360,1448-1458` `loadQualityOptions` 缺代次防护；`:673-687,1389-1445,1597-1617,1311` 语言切换未刷新动态 `t()` 文案；`:1928-1935` ObjectURL 同步释放（待确认）；`:1811-1813,1829-1833,1624-1628` 两处不可达 catch 与保存可重入；`:954-966,892,901` 状态轮询失败覆盖弹幕流节点；`:792,1095-1107` 首次 `loadLogs` 无代次判据；`scripts/douyin_live_recorder_standalone.py:2072` `proc.wait()` 无 timeout（上轮 L3，主等待路径按设计可接受，需登记孪生差异）。
- **建议**：信号注册移入显式入口/恢复旧 handler；字符串前缀替换改 `"https://" + url.slice(7)`；前端补齐代次判据与语言重渲染；按 §8.2 加一条「前端代次链全覆盖」静态检查。

### L-06 CI/部署与供应链备案族
- **位置/证据**：`.pre-commit-config.yaml:20-24` `trailing-whitespace`/`end-of-file-fixer` 未排除 `.gitattributes:16` 钉为 `-text` 的 `src/javascript/*.js`，一旦钩子改写字节即破坏 `_JS_SHA256_EXPECTED` 钉定（当前 5 个 JS 干净，尚未触发）；`.github/workflows/*.yml` 49 处第三方 `uses` 仅 1 处钉 40 位 SHA（48 处浮动标签，`docker-publish.yml:17-25` 已登记 MIN-17 既定口径）；`issue-translator.yml:27-36` 浮动动作 + `issues: write` + 缺 `timeout-minutes`（已 QUARANTINED 手动触发）；`build-release.yml:262-265` 仅构建路径仍授 `contents: write`（已注释备案）；`ci.yml:578-587,828-841` 两道 warnings summary 闸门各整轮重跑 pytest 且 `2>/dev/null` 丢 stderr；`ci.yml:366-367` 注释「18 条」与实测 17 条不符；`.github/actions/retry/action.yml:118-121` 末次失败后仍 sleep；`.gitignore:72-75,78,236,243` 与 `.dockerignore:160-174` 临时文件族单向漂移且含空规则 `i18n/**/compile_po.py`；`web/index.html:47` / `web/app.js:1606-1612` 口令与配置行缺 label/aria-label 关联；`web/motion.js:111,190-193` rAF 回退 0ms 忙循环且不可取消。
- **建议**：pre-commit 两处 exclude 追加 `src/javascript/`；供应链提升时统一钉 SHA + Dependabot；复用首次 pytest 输出做告警判定；同步 ignore 清单并删空规则；补无障碍标签与 rAF 回退间隔。

---

## 6. 逐文件问题索引

> 下表覆盖本轮逐行精读的全部 133 个源/配置文件，按文件映射到 §3–§5 的问题编号；各编号条目内已给出**精确行号或行号范围、问题类型、严重程度与修复建议**，此处不重复罗列。「无发现」表示按 §2 方法已覆盖该行数的通读与扫描，未记录到问题。表外另列 1 个门禁相关测试文件。

| 文件 | 对应问题编号 | 一句话结论 |
| --- | --- | --- |
| `.coveragerc-concurrency` | — | 无发现（已覆盖 69 行） |
| `.dockerignore` | M-18, L-06 | 见上文对应条目 |
| `.gitattributes` | — | 无发现（已覆盖 21 行） |
| `.github/ISSUE_TEMPLATE/bug.yml` | — | 无发现（已覆盖 89 行） |
| `.github/ISSUE_TEMPLATE/bug_en.yml` | — | 无发现（已覆盖 89 行） |
| `.github/ISSUE_TEMPLATE/feature.yml` | — | 无发现（已覆盖 38 行） |
| `.github/ISSUE_TEMPLATE/feature_en.yml` | — | 无发现（已覆盖 37 行） |
| `.github/ISSUE_TEMPLATE/question.yml` | — | 无发现（已覆盖 61 行） |
| `.github/ISSUE_TEMPLATE/question_en.yml` | — | 无发现（已覆盖 61 行） |
| `.github/actions/retry/action.yml` | L-06 | 见上文对应条目 |
| `.github/workflows/build-release.yml` | — | 无发现（已覆盖 617 行） |
| `.github/workflows/ci.yml` | M-19, L-06 | 见上文对应条目 |
| `.github/workflows/docker-publish.yml` | — | 无发现（已覆盖 210 行） |
| `.github/workflows/issue-translator.yml` | L-06 | 见上文对应条目 |
| `.github/workflows/trivy.yml` | — | 无发现（已覆盖 90 行） |
| `.gitignore` | M-18, L-06 | 见上文对应条目 |
| `.pre-commit-config.yaml` | L-06 | 见上文对应条目 |
| `Dockerfile` | M-18 | 见上文对应条目 |
| `StopRecording.vbs` | M-21, L-05 | 见上文对应条目 |
| `build_exe.py` | M-06, M-09, M-21, L-01, L-05 | 见上文对应条目 |
| `config/URL_config.ini` | — | 无发现（已覆盖 15 行） |
| `config/config.ini` | — | 无发现（已覆盖 173 行） |
| `docker-compose.yaml` | M-18 | 见上文对应条目 |
| `gui.py` | L-01 | 见上文对应条目 |
| `i18n.py` | M-17, L-05 | 见上文对应条目 |
| `index.html` | L-05 | 见上文对应条目 |
| `main.py` | S-01, M-01, M-11, M-14, M-21, L-05 | 见上文对应条目 |
| `msg_push.py` | M-04 | 见上文对应条目 |
| `pyproject.toml` | — | 无发现（已覆盖 322 行） |
| `pyrightconfig.json` | — | 无发现（已覆盖 62 行） |
| `requirements.txt` | — | 无发现（已覆盖 40 行） |
| `rust/Cargo.toml` | — | 无发现（已覆盖 46 行） |
| `rust/rust-toolchain.toml` | — | 无发现（已覆盖 6 行） |
| `rust/src/lib.rs` | M-15, L-02, L-03 | 见上文对应条目 |
| `scripts/_ci_web_smoke.sh` | — | 无发现（已覆盖 120 行） |
| `scripts/agent_hook_guard.py` | S-03, M-21 | 见上文对应条目 |
| `scripts/check_annotations.py` | M-22, L-01 | 见上文对应条目 |
| `scripts/check_coverage.py` | L-04 | 见上文对应条目 |
| `scripts/check_runtime_pins.py` | — | 无发现（已覆盖 348 行） |
| `scripts/check_skill_agents_consistency.py` | L-03 | 见上文对应条目 |
| `scripts/check_version.py` | — | 无发现（已覆盖 226 行） |
| `scripts/check_workflow_constants.py` | — | 无发现（已覆盖 84 行） |
| `scripts/compile_po.py` | — | 无发现（已覆盖 185 行） |
| `scripts/douyin_live_recorder_standalone.py` | S-02, M-21, L-03, L-04, L-05 | 见上文对应条目 |
| `scripts/extract_i18n_strings.py` | — | 无发现（已覆盖 218 行） |
| `scripts/report_bundle_size.py` | — | 无发现（已覆盖 252 行） |
| `scripts/run_gates.py` | — | 无发现（已覆盖 716 行） |
| `scripts/smoke_test.py` | M-23 | 见上文对应条目 |
| `scripts/smoke_web.json` | — | 无发现（已覆盖 18 行） |
| `scripts/spike_arm64_static_ffmpeg.sh` | — | 无发现（已覆盖 325 行） |
| `scripts/sync_metadata.py` | — | 无发现（已覆盖 295 行） |
| `scripts/sync_version.py` | — | 无发现（已覆盖 168 行） |
| `src/__init__.py` | L-04 | 见上文对应条目 |
| `src/_dlr_core.pyi` | — | 无发现（已覆盖 50 行） |
| `src/async_http.py` | S-01, M-02, L-02 | 见上文对应条目 |
| `src/base.py` | — | 无发现（已覆盖 114 行） |
| `src/collector.py` | M-12 | 见上文对应条目 |
| `src/config_bool.py` | — | 无发现（已覆盖 50 行） |
| `src/config_io.py` | M-11, M-21 | 见上文对应条目 |
| `src/config_read.py` | — | 无发现（已覆盖 124 行） |
| `src/cookie_cache.py` | L-02, L-03 | 见上文对应条目 |
| `src/danmaku_monitor.py` | M-20 | 见上文对应条目 |
| `src/ffmpeg_install.py` | M-01, L-04 | 见上文对应条目 |
| `src/ffmpeg_linux_download.py` | M-01, M-09, L-04 | 见上文对应条目 |
| `src/ffmpeg_master_download.py` | M-01, M-13, L-04 | 见上文对应条目 |
| `src/ffmpeg_proc.py` | L-04 | 见上文对应条目 |
| `src/gui_qt/__init__.py` | — | 无发现（已覆盖 13 行） |
| `src/gui_qt/app.py` | — | 无发现（已覆盖 127 行） |
| `src/gui_qt/danmaku_monitor.py` | — | 无发现（已覆盖 225 行） |
| `src/gui_qt/main_window.py` | M-13, M-16, M-17, L-03 | 见上文对应条目 |
| `src/gui_qt/pages/__init__.py` | — | 无发现（已覆盖 10 行） |
| `src/gui_qt/pages/config.py` | — | 无发现（已覆盖 92 行） |
| `src/gui_qt/pages/danmaku.py` | L-03 | 见上文对应条目 |
| `src/gui_qt/pages/dashboard.py` | L-03 | 见上文对应条目 |
| `src/gui_qt/pages/quality.py` | — | 无发现（已覆盖 199 行） |
| `src/gui_qt/pages/runlog.py` | — | 无发现（已覆盖 67 行） |
| `src/gui_qt/quality_monitor.py` | — | 无发现（已覆盖 109 行） |
| `src/gui_qt/recorder.py` | L-03 | 见上文对应条目 |
| `src/gui_qt/settings_dialog.py` | L-03 | 见上文对应条目 |
| `src/gui_qt/shared.py` | M-16 | 见上文对应条目 |
| `src/gui_qt/theme.py` | — | 无发现（已覆盖 505 行） |
| `src/gui_qt/tray.py` | — | 无发现（已覆盖 154 行） |
| `src/gui_qt/widgets.py` | — | 无发现（已覆盖 398 行） |
| `src/http_config.py` | M-21 | 见上文对应条目 |
| `src/javascript/crypto-js.min.js` | — | 无发现（已覆盖 1 行） |
| `src/javascript/haixiu.js` | — | 无发现（已覆盖 541 行） |
| `src/javascript/liveme.js` | L-03 | 见上文对应条目 |
| `src/javascript/migu.js` | M-14 | 见上文对应条目 |
| `src/javascript/x-bogus.js` | L-03 | 见上文对应条目 |
| `src/log_archive.py` | — | 无发现（已覆盖 416 行） |
| `src/logger.py` | M-01, L-04 | 见上文对应条目 |
| `src/node_install.py` | M-01, M-07, L-04 | 见上文对应条目 |
| `src/notify.py` | M-14 | 见上文对应条目 |
| `src/platforms/__init__.py` | — | 无发现（已覆盖 9 行） |
| `src/platforms/_tars.py` | M-15 | 见上文对应条目 |
| `src/platforms/_xbogus.py` | — | 无发现（已覆盖 151 行） |
| `src/platforms/bilibili.py` | M-13 | 见上文对应条目 |
| `src/platforms/douyin.py` | — | 无发现（已覆盖 273 行） |
| `src/platforms/douyu.py` | — | 无发现（已覆盖 188 行） |
| `src/platforms/huya.py` | — | 无发现（已覆盖 215 行） |
| `src/platforms/twitch.py` | M-20 | 见上文对应条目 |
| `src/proto/__init__.py` | — | 无发现（已覆盖 2 行） |
| `src/proto/douyin.proto` | — | 无发现（已覆盖 580 行） |
| `src/proto/douyin_pb2.py` | — | 无发现（已覆盖 130 行） |
| `src/proto/douyin_pb2.pyi` | — | 无发现（已覆盖 33 行） |
| `src/proxy.py` | L-04 | 见上文对应条目 |
| `src/recorder_status.py` | M-13 | 见上文对应条目 |
| `src/room.py` | M-01 | 见上文对应条目 |
| `src/scheduler.py` | L-02, M-17 | 见上文对应条目 |
| `src/spider.py` | S-01, M-13, M-14, L-03, L-04 | 见上文对应条目 |
| `src/srt_writer.py` | — | 无发现（已覆盖 267 行） |
| `src/startup_cleanup.py` | M-08 | 见上文对应条目 |
| `src/stream.py` | M-13, M-14, L-04 | 见上文对应条目 |
| `src/stream_select.py` | M-01, M-13, L-04 | 见上文对应条目 |
| `src/sync_http.py` | M-03 | 见上文对应条目 |
| `src/ttwid.py` | — | 无发现（已覆盖 222 行） |
| `src/ui_fonts.py` | M-17 | 见上文对应条目 |
| `src/ui_i18n.py` | — | 无发现（已覆盖 100 行） |
| `src/ui_icons.py` | M-16 | 见上文对应条目 |
| `src/ui_scale.py` | M-13 | 见上文对应条目 |
| `src/ui_theme.py` | M-13 | 见上文对应条目 |
| `src/utils.py` | M-02, M-11, L-02, L-04 | 见上文对应条目 |
| `src/video_postprocess.py` | L-03 | 见上文对应条目 |
| `src/web_api.py` | M-05, M-10, M-17, L-04, L-05 | 见上文对应条目 |
| `src/web_config.py` | M-10, M-11, M-17, L-04 | 见上文对应条目 |
| `src/web_models.py` | M-17 | 见上文对应条目 |
| `src/web_tray.py` | M-17 | 见上文对应条目 |
| `src/ws_client.py` | M-01, M-12 | 见上文对应条目 |
| `web.py` | M-21, L-05 | 见上文对应条目 |
| `web/app.js` | M-17, L-05 | 见上文对应条目 |
| `web/index.html` | L-06 | 见上文对应条目 |
| `web/motion.js` | L-06 | 见上文对应条目 |
| `web/style.css` | — | 无发现（已覆盖 596 行） |


| `tests/test_danmaku_monitor.py`（范围外，门禁复核） | M-19 | `# type: ignore[return-value]` 未覆盖 mypy 2.5.0 `no-any-return` |

---

## 7. 结论性核对

### 7.1 上一轮遗留项核对（基准 `CODE_REVIEW_2026-11-16.md`）

| 上轮编号 | 当前真实状态 | 依据 |
| --- | --- | --- |
| M1 `main.py` `in json_data` | **仍存在**（本轮 M-13） | `main.py:2585` |
| M2 Tars 边界 | **仍存在**（本轮 M-15） | `src/platforms/_tars.py:60,66,81,87,164-178` |
| M3 `ui_scale.py` OverflowError | **仍存在**（本轮 M-13） | `src/ui_scale.py:57-62` |
| M4 B站弹幕 host 控制字符 | **已修** | `src/platforms/bilibili.py:43-51` 补 `strip()` 与 `?/#/@/\` 过滤 |
| M5 `collector.py` 标志位竞态 | **仍存在**（本轮 M-12） | `src/collector.py:264-267,494-498,633-635` |
| M6 录后脚本参数拼接 | **仍存在**（本轮 M-14） | `main.py:1516-1535`（主控复核非命令注入） |
| M7 `is_credential_key` X-Api-Key | **仍存在**（本轮 M-02） | `src/utils.py:1206-1208` + A7 MockTransport 实测 |
| M8 空代理语义与 pytest 转红 | **已修** | `tests/test_stream_select.py:1865-1884` 显式 patch `resolve_environment_proxy` 隔离环境噪声 |
| M9 Linux ffmpeg 临时目录 | **仍存在**（本轮 M-21 关联，A2 [4]） | `build_exe.py:2111` + `:1865` 残留清单未覆盖 `tmp*` |
| M10 STARTTLS 失败明文登录 | **仍存在**（本轮 M-04） | `msg_push.py:358-371` |
| M11 VBS 补刀死路径 | **仍存在**（本轮 M-21） | `StopRecording.vbs:441,453` |
| M12 config 凭据黑名单 | **仍存在**（本轮 M-18） | `.gitignore:218-219` / `.dockerignore:133-134` / `Dockerfile:178` |
| M13 `set_https_recording` 联动 | **仍存在**（本轮 M-21，风险受控） | `src/http_config.py:41-45` |
| L1 边车轮转字节上限 | **仍存在**（本轮 M-20） | `src/danmaku_monitor.py:50,109-120` |
| L2 Twitch 半行缓冲 | **仍存在**（本轮 M-20） | `src/platforms/twitch.py:35,114-116` + `start()` 不重置 |
| L3 standalone `proc.wait()` | **仍存在**（本轮 L-05） | `scripts/douyin_live_recorder_standalone.py:2072` |
| L4 结构度量族 | **仍存在**（本轮 L-01） | `ast_probe.py` 实测读数见 L-01 |
| L5 adopt 注释措辞张力 | **仍存在（轻微备案）** | `build_exe.py:1702` 注释仍写「永不被在线值静默覆盖」 |

### 7.2 子代理断言被主控推翻/降级（方法学透明）

| 子代理断言 | 主控复核实测 | 处理与去向 |
| --- | --- | --- |
| A1 [1] `msg_push.py:358-371` 定为**严重** | 仅非 SSL 分支、已显式告警、且需 MITM 剥离 STARTTLS；上轮 M10 定为中等 | **降级为中等 M-04**，理由写入正文，不静默删除 |
| A7 [1] `is_credential_key` 定为**严重** | A7 MockTransport 属实，但全仓 grep `X-Api-Key` 等 0 处生产调用点，属潜伏防线缺口 | **降级为中等 M-02**，保留「新增调用点即升级」的触发条件 |
| A10 [1] `ui_scale.py` 定为**严重** | 需损坏配置值 `inf`/`1e999` 且仅影响 GUI 入口，CLI/Web 不受影响；上轮 M3 定为中等 | **降级为中等 M-13**，纳入空值/类型族 |
| A1 [6] `_sync_ssl_disable_platforms` 仅持 `_config_write_lock` 判「待确认」 | 实读 `src/web_config.py:1181,1192` 确认 `update_config_line` 持 `_config_write_lock`，而 `utils.update_config`/`config_io` 持 `main.file_update_lock`——**两把锁确实独立**，对同一 `config.ini` 读改写可丢写 | **采纳并升级为已实证 M-11**（缺真实并发复现，按静态控制流判据确认） |
| A9 [1] 提出「config_io 缺键补写只持 file_update_lock」 | 与 A1 [6] 归属同一双写锁根因，非独立缺陷 | **与 A1 [6] 合并为 M-11**，避免重复计数 |
| A5 [10] `urlparse` 与 WHATWG `\` 差异判「安全·轻微/待确认」 | 本仓 ffmpeg/urllib 与推送解析均按最后一个 `@` 取 host，实际 SSRF 成立条件未证 | **降级为轻微 L-04（待确认）**，不列为安全中等 |
| A14 [6] 第三方 action 48/49 未钉 SHA | 主控复核 49 处 `uses`、1 处 SHA 属实，但 `docker-publish.yml:17-25` 与文件头已登记 MIN-17 既定口径 | **按白名单降为轻微备案 L-06**，不作为缺陷 |
| A2 [7] `web.py` 线程启动早于异常收尾区判「待确认」 | 实读 `web.py:339-360,413-419` 与 `main.py:632` atexit 注册，atexit 覆盖部分兜底但 `tray.stop()` 不执行 | **采纳为中等 M-21 子项**，标注 atexit 部分缓解 |

### 7.3 审查期内被并发工作包修复的项

**无。** 审查起点与定稿 `git status --porcelain` 均为 0，跟踪文件 sha256 基线 0 漂移；无并发修复项需要单列。

### 7.4 全仓健康度横向结论

| 面 | 实测读数与判据 | 结论 |
| --- | --- | --- |
| 注入面 | `shell=True` 实调 0 处；`eval/exec` 仅 `x-bogus.js:375-376`（白名单）与 Qt `app.exec()`；`pickle/yaml.load` 0；`web/app.js` 15 处 `innerHTML` 动态插值 0 处漏转义 | 命令注入与 XSS 防线成立；参数/JSON 手工拼接是主要残留面（M-14） |
| 凭据面 | `mask_credentials` 在 `main.py` 29 处、`src/utils.py` 50k 字符 ~22ms 无 ReDoS；但异常文本脱敏漏 60+ 处（M-01）、首请求 Cookie 外带 5 处（S-01）、Web 掩码守卫 1 处失效（M-05）、同步剥头 1 处缺失（M-03） | **不健康**：全局 patcher 治本缺位，需优先收口 |
| SSRF / 内网 | `src/stream_select.py` 4 文件危险 URL 过滤 0 遗漏、`_probe_client` 单点构造、逐跳钩子同源；但 `async_req` 入口无前置内网判定（S-01）、独立副本尾点绕过（S-02）、`sig_url` 绕过主机门（M-06） | **不健康**：入口/落地口径不一致，独立副本差分未锁 |
| 反序列化 | `pickle.loads`/`marshal.loads`/`yaml.load(` 均 0；`json.loads` 裸调 1 处已登记豁免 | 健康 |
| 并发与资源 | 锁跨 await 0 处、模块级 `asyncio.Lock` 0 处；但 config.ini 双写锁不互斥（M-11）、标志位无锁（M-12）、DNS 无超时与 SSE 无上限（M-10）、边车/缓冲无上限（M-20） | 中等风险，集中于配置写与长驻服务资源边界 |
| 静态门禁 | `ruff check` / `ruff format --check` / `ty` / `pytest --collect-only` / `check_annotations --root <不存在>` / `check_skill_agents_consistency` / `check_runtime_pins` 全绿；`mypy` 双平台 rc=1（M-19）；`check_annotations.py` JS/CSS 等价性可假绿（M-22） | 基本健康，1 项转红 + 1 项假绿需修 |
| 文档同源性 | 依赖 17/17 集合差 0、JS 哈希 5/5 一致、proto 存根 0 差异、四语键 913/913 一致、`PROTECTED_RUNTIME_DIRS` 4/4 同源；但 `Dockerfile:178` 与 ignore 规则矛盾（M-18）、`ci.yml:366` 注释 18 vs 17（L-06） | 主体一致，配置排除面存在文档说谎 |

---

## 8. 改进建议与修复优先级

### 8.1 优先级矩阵（按「风险 × 修复成本」排序）

| 优先级 | 项 | 风险若不动 | 修复成本 | 说明 |
| --- | --- | --- | --- | --- |
| **P0** | **S-03** 删除守卫通配绕过 | 可不可逆删除运行期录制产物/日志 | 极低 | 2 行补 `*` / `?` 边界 + 反向用例 |
| **P0** | **S-02** 独立副本 SSRF 尾点绕过 | 可触达本机/云元数据 | 低 | 1 行 `rstrip(".")` + 同步内部名清单 |
| **P0** | **S-01** 首请求 Cookie 外带 + `async_req` 入口前置 | 用户凭据外泄至第三方/内网 | 中 | 5 处 host 校验 + 1 处入口前置，建议同步落回归锁 |
| **P0** | **M-19** mypy 门禁转红 | 门禁长期红，掩盖真实类型回归 | 极低 | 1 行 ignore 码修正 |
| **P1** | **M-05** Web 掩码守卫、**M-06** sig_url 主机门、**M-08** pycache 链接、**M-18** 凭据通配排除 | 安全防线在特定配置下失效或可绕过 | 低 | 均为小改动高收益，逐项补反向用例 |
| **P1** | **M-01** 异常文本脱敏治本 | 代理凭据长期落盘日志 | 中 | 在 `logger.py` patcher 统一过码 + 逐点修正 |
| **P1** | **M-22** JS/CSS 注释剥离假绿 | 纯注释重构门禁放跑逻辑改动 | 中 | 换词法器或限定 `.py` 范围 |
| **P2** | **M-04** STARTTLS、**M-02/M-03** 跨源剥头、**M-07** Node TOFU、**M-09** 体积上限、**M-10** Web 资源边界 | 凭据传输/完整性/拒绝服务风险 | 中 | 需小范围设计（opt-in 开关、锁序、限长） |
| **P2** | **M-11** 双写锁、**M-12** 标志竞态、**M-13** 空值族、**M-14** 参数拼接、**M-15** Tars/Rust 差分、**M-16** GUI 覆盖、**M-17** 状态一致、**M-20** 缓冲上限、**M-21** 脚本死路径、**M-23** smoke rc | 特定条件功能失效、数据丢失或维护误导 | 中 | 建议按子系统分 PR，每 PR 带回归锁 |
| **P3** | **L-01 ~ L-06** | 可维护性债务、CI 效率与备案项 | 低～中 | 随功能重构消化，不单造大 diff |

### 8.2 流程性建议（可落地为门禁/脚本）

1. **独立副本差分锁**：把 `scripts/douyin_live_recorder_standalone.py` 的 SSRF 判据、脱敏与子进程超时与主线做 AST/行为差分校验，防止主线修复未回灌（可复用 `tests/test_differential_rust_core.py` 的差分模式）。
2. **删除守卫反向用例集**：将 `rm -rf logs*`、`downloads*`、`Remove-Item -Recurse -Force scripts*`、`git checkout -- <具体文件>` 纳入 `tests/test_agent_hook_guard.py` 硬集合，保证 fail-closed。
3. **日志脱敏全局化**：在 `src/logger.py` 的 patcher 统一对所有 `record["message"]` 过 `utils.mask_credentials`，并把 `tests/test_exception_log_masking.py` 的棘轮扫描从「含出站标记的函数」扩大到全仓 `logger.*` 调用点。
4. **入口与逐跳内网判定同源校验**：用 AST 结构锁断言 `async_req` 入口、同步探针与 `select_source_url` 三处均调用 `_redirect_hop_rejection_reason`/`_internal_stream_target_reason` 且 `effective_proxy` 口径一致。
5. **配置目录通配排除机检**：把 `.gitignore`/`.dockerignore` 对 `config/*.ini`、`config/icons/`、`config/fonts/` 的排除与 `Dockerfile` 注释纳入 `tests/test_ci_pytest_env_parity.py` 同类同源锁。
6. **pre-commit 与字节钉定协调**：`trailing-whitespace`/`end-of-file-fixer` 排除 `src/javascript/`，避免钩子改写 SHA256 钉定字节；加一条「5 个 JS 哈希与 `_JS_SHA256_EXPECTED` 一致」的 pre-commit 钩子。
7. **前端代次与认证横幅锁**：把 `makePollChain`/代次判据覆盖检查与「认证开启后横幅必须移除」纳入 `tests/frontend/test_quality_ui.mjs`。

### 8.3 可复跑判据清单（供开发与运维复核）

```bash
# 基线自证（期望 changed=0 added=0 removed=0；当前实测 clean）
cd /d/DouyinLiveRecorder && ./.venv/Scripts/python.exe -B .agents/skills/code-review-lifecycle/scripts/review_scope.py --check "C:/Users/58421/AppData/Local/Temp/review-baseline-20261226-170426.json"

# S-02 独立副本 SSRF 尾点（期望三条均非 None；当前实测均 None）
./.venv/Scripts/python.exe -B -c "import importlib.util,sys; s=importlib.util.spec_from_file_location('sa','scripts/douyin_live_recorder_standalone.py'); m=importlib.util.module_from_spec(s); sys.modules['sa']=m; s.loader.exec_module(m); print([m._untrusted_stream_target_reason(u) for u in ('http://127.0.0.1./x.flv','http://localhost./x.flv','http://metadata.google.internal./x')])"

# S-03 删除守卫通配（期望三条均报 R-CLEAN-SCOPE；当前实测均 None）
./.venv/Scripts/python.exe -B -c "import scripts.agent_hook_guard as g; print([g.check_bash_command(c) for c in ('rm -rf logs*','rm -rf downloads*','rm -rf logs')])"

# M-19 mypy 门禁（期望 rc=0；当前实测 rc=1，1 错误）
./.venv/Scripts/python.exe -B -m mypy --cache-dir "C:/Users/58421/AppData/Local/Temp/dlr_mypy_cache"

# M-18 凭据通配排除（期望命中 config/*.ini；当前实测不命中）
git check-ignore --no-index -v config/foo.ini

# M-02 跨源剥头键名（期望 True；当前实测 False）
./.venv/Scripts/python.exe -B -c "from src.utils import is_credential_key; print(is_credential_key('X-Api-Key'))"

# 静态门禁与同源（期望全 rc=0；当前 ruff/ty/collect/annotations/skills/pins 均 0，mypy 1）
./.venv/Scripts/python.exe -B -m ruff check . --no-cache
./.venv/Scripts/python.exe -B -m ruff format --check . --no-cache
./.venv/Scripts/python.exe -B -m ty check
./.venv/Scripts/python.exe -B -m pytest --collect-only -q -p no:cacheprovider
./.venv/Scripts/python.exe -B scripts/check_annotations.py --root "C:/Users/58421/AppData/Local/Temp/dlr_nonexistent_root"
./.venv/Scripts/python.exe -B scripts/check_skill_agents_consistency.py
./.venv/Scripts/python.exe -B scripts/check_runtime_pins.py

# 依赖与 JS 钉定同源（期望差集 0 / 5/5 match；当前实测一致）
./.venv/Scripts/python.exe -B -c "import re,tomllib,hashlib,pathlib; p=tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8')); n=lambda s: re.split(r'[<>=!~;\[ ]',s.strip())[0].lower().replace('_','-'); d={n(x) for x in p['project']['dependencies']}; r={n(x) for x in pathlib.Path('requirements.txt').read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#')}; print('deps diff',d^r)"
```

---

## 9. 总结与后续行动项

**结论**：本轮全仓静态审查（133 个源/配置文件、66,408 行逐行精读 + 全量结构扫描）共记录 **3 项严重、23 项中等、6 项轻微**（同族合并后）。风险集中在三条主线：**不可信 URL 在校验前携带凭据或绕过内网闸（S-01/S-02/M-06）**、**安全守卫与脱敏防线的 fail-open（S-03/M-01/M-05/M-22）**、**长驻进程与配置写的边界/并发缺口（M-10/M-11/M-12/M-20）**。另有 1 条本地 mypy 门禁转红（M-19）。工程基础（格式化、依赖同源、JS 钉定、proto 存根、前端 XSS 转义）扎实，但上轮遗留整改率偏低，需以「修复 + 回归锁」方式收口。

**行动项（建议按序执行）**
1. 【P0】修复 S-03、S-02、S-01、M-19，并逐条补反向回归锁；完成后复跑 §8.3 对应判据。
2. 【P1】收口 M-05、M-06、M-08、M-18 与 M-01（日志脱敏全局化），把「配置/守卫防线」恢复为 fail-closed。
3. 【P2】按子系统分 PR 处置 M-02~M-04、M-07、M-09~M-17、M-20~M-23；每个 PR 附可复跑判据与测试隔离。
4. 【P3】将 L-01~L-06 纳入常规重构与 CI 效率优化，重点先补 pre-commit 对 `src/javascript/` 的排除与独立副本差分锁。
5. 【未执行项声明】
   - **未跑全量 pytest 运行轮与覆盖率门禁**：静态审查只读边界禁止 `pytest --cov` 与写缓存；仅执行 `--collect-only`（6658 tests collected, rc=0）。这是所有修复项合入前必须补跑的验收前置动作。
   - **未做真机录制/网络故障注入**：代理凭据是否实际出现在异常文本、DNS 挂起、SSE 耗尽、满管道写 q、POSIX NUL 路径 500 等依赖运行环境，报告已按「静态实证 + 条件说明」标注，整改验收需在真机/受控环境复现。
   - **未联网核对 CI 同版本工具链**：本地 `ruff 0.17.8` / `mypy 2.5.0` / `pytest 9.2.0` 为本地口径；M-19 需以 CI 实际 mypy 版本复核 ignore 码。
   - **未逐行精读 `tests/` 正文、文档正文与第三方压缩库**：仅作模式扫描、收集闸门与同源性对账，见 §2.4 与附录 A。

---

## 附录 A：方法与覆盖的诚实边界

### A.1 逐行精读覆盖（14 个分区代理，全部完成）

| 代理 | 覆盖范围 | 行数 | 回传条目 |
| --- | --- | ---: | ---: |
| A1 | `main.py`, `gui.py`, `i18n.py`, `msg_push.py`, `index.html` | 7,303 | 9 |
| A2 | `build_exe.py`, `web.py`, `StopRecording.vbs` | 3,882 | 10 |
| A3 | `src/spider.py` L1–L3600 | 3,600 | 10 |
| A4 | `src/spider.py` L3601–L7174 | 3,574 | 20 |
| A5 | `src/web_api.py`, `web_config.py`, `web_models.py`, `web_tray.py` | 3,839 | 10 |
| A6 | `src/stream_select.py`, `stream.py`, `ffmpeg_proc.py`, `video_postprocess.py` | 3,690 | 14 |
| A7 | `src/utils.py`, `async_http.py`, `sync_http.py`, `http_config.py`, `proxy.py`, `ws_client.py`, `cookie_cache.py` | 4,028 | 10 |
| A8 | `src/ffmpeg_install.py`, `ffmpeg_linux_download.py`, `ffmpeg_master_download.py`, `node_install.py`, `startup_cleanup.py`, `log_archive.py`, `logger.py` | 4,364 | 10 |
| A9 | `src/collector.py`, `scheduler.py`, `room.py`, `recorder_status.py`, `danmaku_monitor.py`, `srt_writer.py`, `config_io.py`, `config_read.py`, `config_bool.py`, `base.py`, `__init__.py`, `notify.py` | 4,303 | 10 |
| A10 | `src/gui_qt/` 17 文件 + `src/ui_*.py` 5 文件 | 5,632 | 13 |
| A11 | `src/platforms/` 8 文件 + 4 手写 JS + `src/proto/` + `rust/src/lib.rs` | 5,877 | 7 |
| A12 | `web/app.js`, `index.html`, `motion.js`, `style.css` | 3,244 | 11 |
| A13 | `scripts/` 18 文件 | 8,515 | 10 |
| A14 | `.github/**`, `Dockerfile`, `docker-compose.yaml`, ignore/attributes, `pyproject.toml`, `requirements.txt`, `config/*.ini` 等 | ~2,900 | 10 |
| 合计 | 133 个文件（含分区间边界重叠核证） | **66,408** | **154 条原始发现 → 合并为 32 条** |

### A.2 模式扫描覆盖与未逐行精读

- 全量 262 个 `.py` AST 判据扫描（`ast_probe.py`）；全量 477 个跟踪文件高危正则与同名对账。
- 未逐行精读：`tests/` 160 文件 74,559 行、`docs/` 46 文件 34,236 行、`.agents/` 108 文件 13,783 行、`i18n/` 5 文件 5,859 行、`src/javascript/crypto-js.min.js` 正文、4 条超长混淆 JS 行尾部与 `douyin_pb2.py` 第 18 行超长字面量；对应结论以键集合/SHA256/运行期 DESCRIPTOR/模式扫描替代，不宣称「已逐行覆盖」。
- **工具层局限**：A11 对 4 条超长混淆 JS 行仅核可见段；A12 前端超时与 ObjectURL 释放未做浏览器实测；A5 POSIX NUL 路径 500 与 A14 部分 CI 行为仅静态核证，均在正文标注「待确认」。

### A.3 只读性自证

```text
起始基线（2026-12-26 17:04:26）：head=faad46f dirty_files=0 binary=4 missing_on_disk=0
基线复核（2026-12-26 17:34:25）：changed=0 added=0 removed=0 RESULT: clean
定稿复核（见 §8.3 首条命令）：期望 0 漂移
```

临时基线、简报、AST JSON、范围表与索引表均落在系统临时目录 `C:/Users/58421/AppData/Local/Temp/`；收尾已删除 28 项临时探针/简报/缓存（`review-brief-2026-12-26.md`、`dlr-review-snapshot-*`、`dlr_*` 等），仅保留 `review-baseline-20261226-170426.json` 供 §8.3 首条命令复跑。审查期间 A9/主控的 `import main` 与 `pytest --collect-only` 触发了 gitignored `logs/` 下的进程清理/归档日志（§2.4 已披露），未触碰任何跟踪源文件。

---

> 本轮为**只读审查**，若后续需要按报告逐条整改，请按 `.agents/skills/code-review-lifecycle/references/code-review-remediation/SKILL.md` 的流程执行，并在修复后回写 §3/§4/§5 的「处置状态」而非删除原结论。
