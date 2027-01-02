> 本文件是项目**每次会话必守约束**的唯一事实源（核心事实、安全红线、门禁命令）。详情在 `.agents/skills/dlr-dev-playbook/references/`，参考长段在 `docs/agent-reference/`，更新日志正文在 `docs/changelog/`。新增长期约定写回对应章节，不设第二份事实源。
>
> **阅读顺序**：「风险控制（前置）」→ 跑门禁读「格式化命令」→ 动手前读所在主题的 Skill 参考文档。

## 项目概览

- **名称 / 版本**: DouyinLiveRecorder 5.0.0（版本事实源 `pyproject.toml` 的 `version`，动态读取见「关键约定」#1）
- **描述**: 支持抖音、TikTok、YouTube、快手等 51 个平台的直播录制工具
- **许可证**: MITNC-1.1

## 风险控制（前置）

### 必须停下来交回用户的情形

- **批量重装 venv 依赖**: 必须由用户在普通终端执行（沙箱在 pip 卸载后才拦截，会清空包目录）；分级流程见 dlr-dev-playbook `references/ci-workflow.md`「venv 依赖修复分级处置」。
- **清理范围越界**: 收尾只删本次任务的一次性脚本与 `tests/` 临时输出；运行期产物目录（downloads/recordings/logs/backup_config/）与 `scripts/` 下正式维护脚本一律不动（命令见「测试收尾清理临时脚本」）。**括号枚举是唯一事实源**，与 `scripts/agent_hook_guard.py::PROTECTED_RUNTIME_DIRS`、`.gitignore`/`.dockerignore` 同源（`tests/test_agent_hook_guard.py` 正则比对），**不得改动括号形态**。
- **删除被 harness safe-delete 拦截**: 记下路径按同节口径逐文件重试；仍删不净在回复中列出残留路径交回用户，**不得静默跳过**。
- **治理式流程技能（vibe 等）**: 仅用户显式要求且先确认 run 范围与 artifact root 才可加载（边界见「流程编排技能的使用边界」）。

### 凭据与敏感配置红线

- **不得提交 / 外传运行时凭据**: 已跟踪的 `config/config.ini` 是脱敏基线（`.gitignore` 对已跟踪文件无效），填入 Cookie / 代理 / Web 密码后禁提交；`config/URL_config.ini` 及同类运行时文件须保持 gitignore 并经 `.dockerignore` 排除、不进镜像。
- **写入配置或日志前必须脱敏**: URL / 代理一律经 `utils.mask_credentials()`；Web 敏感键走「节白名单 + 键名正则」双判，写入侧唯一防线是跳过 `'***'` 掩码（见 dlr-dev-playbook `references/known-pitfalls.md`「凭据与敏感配置脱敏」）。
- **文档与审查记录不得出现真实凭据**: `CODE_REVIEW_*.md` / `DIAGNOSIS_*.md` 类根目录文档只写脱敏样例值。

## Python 版本

- **最低要求 / 目标 / mypy 检查版本**: Python >= 3.14（`requires-python = ">=3.14"`），兼容 3.15（范围事实源 `pyproject.toml [tool.douyin-live-recorder]`，回归锁 `tests/test_runtime_version_compat.py`）。
- **兼容范围**：Python 3.14 / 3.15，Node.js 24.22.2 / 26.14.0。CI `test` 跑 py3.14/3.15 × node24/26 四组合全量 pytest，`integration-verify` 按 node24/26 双线验 `check_nodejs_installed()`；Docker 用 `PYTHON_VERSION`（默认 3.14）/ `NODE_MAJOR`（默认 24）切换，NodeSource 脚本均钉 SHA256、未登记主版本 fail-closed。
- **最低线不抬**：mypy / basedpyright / pyrightconfig / ty 按 `3.14` 裁决（保旧版类型语义面），3.15 由 CI 追加 mypy 复核；Ruff 按 py314 最低公共特性集排版。
- **3.14 破坏性变更**: `asyncio.get_event_loop()` 不再隐式创建事件循环（见 dlr-dev-playbook `references/concurrency-model.md`）；`pkg_resources` 与 PEP 594 亡故模块已移除；新代码统一用 `ctypes.WinDLL`（对齐 web.py，不用 `ctypes.windll`）。
- 语法/编译检查一律用项目 venv Python（3.13 跑 `compileall`/`py_compile` 会误报 PEP 758，见 dlr-dev-playbook `references/known-pitfalls.md`）。

## 代码风格

> 摘录自 `pyproject.toml [tool.*]`，以配置本体为事实源；门禁命令见「格式化命令」。

- **Ruff（格式 + 导入序）**: `line-length = 120`、`target-version = "py314"`、`include = ["*.py", "*.pyi"]`（Markdown 代码块不参与）；lint 仅收 `E9`/`F821`/`F811`/`I`（其余规则与既有风格冲突，见 pyproject 注释）；排除清单与 mypy/basedpyright 同源（见配置本体）。
- **ty（类型补充门禁）**: `[tool.ty.rules]` 仅全局 ignore 三类已实证冲突项，其余逐行 `# ty: ignore[规则] - 理由` 抑制，禁止整规则 ignore。解析面由 `[tool.ty.environment]` 钉死（`python-version = "3.14"` / `python-platform = "win32"`），CLI 不重复传参。须在装齐 requirements + pytest 的 CI typecheck job 跑：ty 对解析不出的 import 报硬错误，只装 ruff 会得 import-not-found 假红并连带 unused-ignore。Pytype 不支持 Python >3.12，不进门禁。
- **mypy**: `python_version = "3.14"`，**不带路径参数**（范围取 `[tool.mypy].files`）；双跑 `mypy --platform linux` / `mypy --platform win32`，CI 另跑 `mypy --python-version 3.15`。typings/ 存根告警见 dlr-dev-playbook `references/static-check-adjudication.md`。
- **except 多异常写法**: 统一 `except A, B:`（PEP 758 无括号）。新增写无括号，存量不批量改；需 `as` 绑定时回退加括号。

### 注释约定

- **统一用 `#` 行注释，不用三引号 docstring**（docstring 进 AST、`#` 不进，AST 等价性校验借此证明未改逻辑/误插 docstring）。
- **写「为什么」而非「做什么」**：边界条件、平台差异、风控信号、降级路径、异常吞没后果、并发与时序假设；按模块头总览 / 函数职责 / 关键分支边界三层写（参照 `src/stream_select.py`、`src/scheduler.py`）。
- **位置引用优先写锚点（符号名 / 唯一语句片段），不写 `file:line`**: 行号会漂移；确需读数须附「实测日期 + 取数命令」。
- **修改注释得到许可后可删改**：默认补齐/就地更正；许可后（或本条授权场景）可删、并、重写解释性注释（含过时叙述、历史叙事、重复块、墓碑〔记录已不存在符号/字段〕），但须仍覆盖代码事实，并跑 `scripts/check_annotations.py --baseline` 证明只动注释。

## 项目结构

完整目录树见 [项目结构目录树][struct-tree]；逐模块覆盖率阈值只在 `scripts/check_coverage.py` 的 `MODULE_THRESHOLDS` 维护，本文件不复制数值。

[struct-tree]: docs/agent-reference/project-structure.md

## 项目级 Skill

> AGENTS.md 保留约束语句作为唯一事实源，Skill 展开步骤与验证清单。表格须与 `.agents/skills/` 一级子目录一一对应。
> **目录必须入库（SR-06）**: `.gitignore` 用 `.agents/*` + `!.agents/skills/` 反选；`.dockerignore` 仍整目录排除。

| Skill | 路径 | 触发词 / 场景 | 覆盖领域 |
| --- | --- | --- | --- |
| DLR 开发手册 | `.agents/skills/dlr-dev-playbook/` | 新功能设计、编写测试、日志分诊、平台符号门控、静态检查裁定、Windows 只读探源 | 工作流路由；命中后只加载对应单个 `references/*.md` |
| 领域硬约束（选源/录制/发布） | `.agents/skills/dlr-domain-constraints/` | `select_source_url`、`ffmpeg`、`-reconnect`、`-segment_format`、`_PINNED_RUNTIME_SHA256`、`--require-pinned`、JS 签名钉定 | 选源探针与画质映射、F-01 四定义点与容器格式、运行时钉定三层防线、签名脚本字节对齐 |
| 大规模注释重构（通用，非本仓约定） | `.agents/skills/comment-refactor-at-scale/` | 纯注释重构、等价性校验、配额感知派发写入代理、批量文本改写 | 基线与六维等价证明、波次派发与 JSONL 台账、配额中断产物重建、字节级改写 |
| 只读审查生命周期（通用，非本仓约定） | `.agents/skills/code-review-lifecycle/` | 全仓静态/只读审查、审查整改、`CODE_REVIEW_YYYY-MM-DD.md` | 分区派发与主控复核、严重度分级与逐条验收 |
| 运行时安全应急（通用，非本仓约定） | `.agents/skills/runtime-security-response/` | Node.js Brotli CVE、PHP php2shell、运行时版本核查升级 | 影响面判定、解压/参数注入追踪、缓解与补丁验收 |
| Python 工程规范（外部市场，非本仓约定） | `.agents/skills/python-engineering/` | Python 风格与后端分层、ruff/uv、异步与数据库 | 函数式风格与文档、后端实践清单 |
| 通用开发工具箱（外部市场，非本仓约定） | `.agents/skills/general-dev-toolkit/` | 全栈架构测试、性能优化、符号编辑、提示词分析 | Clean Architecture/DDD、优化杠杆、符号导航、任务澄清 |

### 项目级 Hooks / Commands

> Skill 展开**怎么做**，Hook 只做**确定性拦截与即时反馈**，Command 只是短入口。

| 资产 | 位置 | 触发条件 |
| --- | --- | --- |
| Hook 执行体 | `scripts/agent_hook_guard.py` | Pre: 批量重装 venv / 删运行期产物 / 无过滤递归删；Post: 变异标记残留 / `.py` 行尾混存 / `.mjs` 未登记 / 钉定变更未跑校验 |
| Command | `.qoder/commands/dlr-dod.md` | 按完成定义逐条验收 |

- `.qoder/` 为本地工具目录、不随仓库分发（一致性由 `tests/test_agent_hook_guard.py` 钉）。PreToolUse 阻断（exit 2），PostToolUse 非阻断（feedback 即时回传），真正切断点在收尾门禁。

## 入口点

| 命令 | 模块 | 说明 |
| --- | --- | --- |
| `douyin-recorder` | `main:main` | CLI 录制核心 |
| `douyin-recorder-gui` | `gui:main` | 图形界面 |
| `douyin-recorder-web` | `web:main` | Web 管理面板 |

## 依赖管理

- **运行时依赖**: `pyproject.toml [project.dependencies]` 与 `requirements.txt` 同步（回归锁 `tests/test_regression_gates.py`）。
- **开发 / 构建 / GUI 依赖**: `pip install .[dev]`（pytest/pytest-asyncio/pytest-cov/ruff/ty/mypy/pre-commit）、`.[build]`（PyInstaller>=6.10.0 + maturin>=1.9,<2.0）、`.[gui]`（PySide6）；三组 extras 不重复并入运行时依赖清单。
- **i18n 依赖**: PyYAML（加载 `i18n/zh_TW.yaml`，缺失仅损失 YAML 格式）。
- **版本下限**: GUI 包 `PySide6>=6.12.0`（`requirements.txt`、`pyproject.toml` 运行时依赖与 `[gui]` 三处同值）；安全下限 `starlette>=1.3.1`、`urllib3>=2.8.0`、`h2>=4.4.1`、`brotli>=1.2.1`（优先抬下限而非 `--ignore-vuln` 白名单）。
- **Rust 扩展（PyO3）**: 后端 maturin（`requires = ["maturin>=1.9,<2"]`），工具链 `rust/rust-toolchain.toml`（1.100.1）；扩展 `src._dlr_core`（abi3-py314 覆盖 3.14/3.15），缺 `_dlr_core_mod` 降级纯 Python、调用点不变；差分锁 `tests/test_differential_rust_core.py`（CI `rust-ext` 强制编译后跑，防全 skip 假绿），契约见 `docs/rust-acceleration/spec-phase1-url-matching.md`。deps-audit 只查 `requirements.txt`，不覆盖本节。
- **依赖缺失排查**: venv 缺包表现为测试收集期 `ModuleNotFoundError`，先核对 `pip list` 与 `requirements.txt` 差异再怀疑代码。
- **运行时二进制钉定（自动跟进上游）**: 发布路径 `--pin-source adopt` 下 node 取 GPG 验签官方 SHASUMS，ffmpeg 取当日官方清单（windows 滚动别名；linux 月末标签取最高稳定代次），**上游漂移无需手改 `_PINNED_RUNTIME_SHA256`**。约束：node 限 `pyproject.toml` 声明主版本内 LTS（跨主版本须人工改声明与 CI 矩阵）；在线值须验签或逐槽 `ADVISORY_ADOPT_ACK`；静态表退为离线回退基线且须 URL+哈希整对自洽；判据来源记入 `_PIN_DECISION`（校验行与失败报文）。人工介入仅限换签发钥匙、node 跨主版本、上游停供某代次。逐字节复现用 `DLR_RUNTIME_SHA256` 注入（优先于在线值，冲突仅告警不覆盖）。

## 测试

- **pytest 配置**（`pyproject [tool.pytest.ini_options]`）: `testpaths=["tests"]`、`python_files=["test_*.py"]`、`python_classes=["Test*"]`、`python_functions=["test_*"]`、`asyncio_mode="auto"`、`asyncio_default_fixture_loop_scope="function"`（锁 fixture loop scope 以消除弃用告警、防默认漂移）。
- **质量门禁（须保持）**: 命令只取「格式化命令（门禁唯一基准）」，**不得重述路径参数**；口径：`pytest` 0 警告 + ruff/ty/mypy 全绿 + `basedpyright` 0 error/0 warning。
- **pytest「0 警告」口径**: warnings summary 为空；第三方告警经 `filterwarnings` 显式 ignore 并附来源注释，**禁止掩盖项目自身告警**。
- 覆盖率源码 `src/`、排除 `tests/`/`__pycache__/`/`node/`/`ffmpeg/` 等；门禁：`python scripts/check_coverage.py`。
- **前端用例（`tests/frontend/*.mjs`）**: Node 内置 `node:test`、零 npm 依赖；新增沿用「`.mjs` 真用例 + `.py` 包装」双文件，并同批登记进 `ci.yml`。
- **`tests/` 下不得有「收集 0 条」的 `test_*.py`**（R9 机检）: 例外表 `_R9_ZERO_COLLECTION_SANCTIONED` 按「文件 → 0 收集设计原因」登记；新增此类文件**优先**写成离线用例。
- **创建/更新测试**: 按「源码分析 → Mock 配置 → 验证执行」写；用例与被测模块同名，并用变异验证证明能抓回归（详见 dlr-dev-playbook `references/testing-conventions.md`）。

### 测试收尾清理临时脚本

- **收尾必须删除一次性脚本与产物**: 前缀 `_tmp_`/`tmp_`（通用临时）与 `mock_`（桩服务/模拟器）；残留污染 `git status`、被 mypy 收编、误导协作者，**一律删除**，不留「下次可能还用」。
- **优先写在仓库之外**: `%TEMP%`/`/tmp` 或 `tempfile.mkdtemp()`；仓库内用上述前缀、用完即删；长期复用才进 `scripts/`。
- **清理范围与禁区**: 范围与禁区同「风险控制」。清理前 `git status --short` 核未跟踪文件，`.workbuddy/` 等 gitignore 目录显式枚举确认再删；safe-delete 拦截按「风险控制」处置，不得静默跳过。

```powershell
Get-ChildItem -Recurse -File -Include *_tmp_*.py,tmp_*.py,mock_*.py,*_tmp_*.txt,tmp_*.txt |
  Where-Object { $_.FullName -notmatch '\\(\.venv|node_modules)\\' } | Remove-Item -Force
```
POSIX: `find . -type f \( -name '*_tmp_*.py' -o -name 'tmp_*.py' -o -name 'mock_*.py' -o -name '*_tmp_*.txt' -o -name 'tmp_*.txt' \) -not -path '*/.venv/*' -delete`

## 构建命令

```bash
pip install -r requirements.txt
pip install "maturin>=1.9,<2"  # 构建后端；或 pip install -e ".[build]" 一次装齐
maturin develop --release      # 编译装回 .venv 的 src._dlr_core（改 rust/ 后必跑；.pyd 已 gitignore）
python build_exe.py            # 标准打包
python build_exe.py --smoke    # 打包 + 冒烟
python build_exe.py --no-zip   # 只打包不压缩
python build_exe.py --no-runtime  # 跳过 ffmpeg/node
python build_exe.py --dual     # 生成 lite + full 两个 zip
docker build --build-arg APP_VERSION="$(python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")" -t douyin-live-recorder .
docker compose up -d
```

## 格式化命令（门禁唯一基准）

```bash
# PYTHONUTF8=1 属门禁语义（MID-63）：防 GBK locale 下中文注释文件被静默跳过而 rc 仍 0，不得删。
PYTHONUTF8=1 python -m ruff format --check .
PYTHONUTF8=1 python -m ruff check --select E9,F821,F811,I .
ty check
mypy
mypy --platform linux
mypy --platform win32
python scripts/check_annotations.py
python scripts/compile_po.py --check
python scripts/check_version.py
python scripts/check_runtime_pins.py
python scripts/check_skill_agents_consistency.py
python scripts/sync_metadata.py --check
```

- `python scripts/run_gates.py` 按序跑完上方 bash 块全部门禁（默认首败即停；`--list`/`--only`/`--keep-going` 排障），末尾再跑 `pytest -q` 告警兜底；rc 0 全过 / 1 检查失败（含 pytest 失败或告警）/ 2 清单缺失、未跑成或超时 / 3 工具缺失。脚本运行时解析上方 bash 块，**本节是唯一事实源**。
- **一律显式传参**避免本地配置漂移；**工具版本须与 `ci.yml` consts 同值**（差异须在报告中写明），**不得**为凑同值擅改 workflow 常量或批量重装 venv 依赖。
- **告警即失败**: 跳过/降级只发 warning 而退出码仍 0 的形态必须同回路判失败（含 stderr 命中致命告警）。

### basedpyright（本地补充门禁，CI 不跑）

- 命令：`basedpyright`（不带路径，范围取 `pyproject [tool.basedpyright]`），要求 0 error/0 warning；mypy 为跨平台 CI 门禁（Linux runner），basedpyright 为本地严格度补充。
- **`pyright` / Pylance 的定位**: `pyright` 只是引擎基座、**不是第三条门禁**；Pylance 无 CLI，不得为绕许可证去 shell 驱动它。
- **裁决规则**: CI 只跑 mypy；仅单平台出现的 basedpyright 结论以与 CI 一致的 Linux 侧为准。

## 完成定义（Definition of Done）

代码通过门禁**不等于**完成。改动落地后按序执行 1→6，任一不满足即未完成：

1. **门禁全绿**: `python scripts/run_gates.py`（已含 `pytest` 0 警告兜底）+ `python scripts/check_coverage.py` + 本地 basedpyright。**作为「门禁全绿」证据的运行必须在整批最后一次编辑之后**。
2. **端到端真机验证**: 涉及录制链路/选源/ffmpeg 参数/平台解析的改动须用**真实 URL** 增量跑并写进回复；无法执行记「未执行 + 原因 + 交回用户的动作」且**不得宣布完成**。
3. **回归锁**: 动到带「回归锁」标注的行为须确认对应用例存在且覆盖，缺则补。
4. **文档同源**: 按滚动归档口径追加更新日志（正文入 `docs/changelog/code-wiki-history-*.md`，`CODE_WIKI*.md` 只留索引与概要）；新增长期约定写回本文件。
5. **收尾清理**: 按「测试收尾清理临时脚本」执行，并 `git status --short` 核无未跟踪残留。
6. **日志**: 当日 `.workbuddy/memory/YYYY-MM-DD.md` 追加一条。

**豁免**: 纯文档/注释改动只做 1+4+6；只改测试且不涉及生产行为时免 2。

## 流程编排技能的使用边界

- 日常改动（缺陷修复、性能优化、真机验证迭代、重构）**不进入**治理式运行时类技能（如 `vibe`），仅当次会话用户**显式**要求才加载；不得把工具安装目录当产物根目录（run 范围确认见「风险控制（前置）」）。
- `brainstorming` 类「先出设计再动手」技能，不适用于「方案已在 AGENTS.md/CODE_WIKI 钉死」或「用户已批准、正在连续推进」的改动。

## 关键约定

1. **版本号同步**: 唯一事实源 `pyproject.toml`；`main.py`/`src/web_api.py` 优先经 `importlib.metadata` 读取（源码直跑回退解析 pyproject），`Dockerfile` 经 `APP_VERSION` 注入。改版本或 `README.md` 后须跑 `python scripts/sync_metadata.py` 重生成 `uv.lock` 与 `DouyinLiveRecorder.egg-info`（PKG-INFO 内嵌 README 为派生品，不重生会漂移，`--check` 漂移退 1，CI static 与 pre-commit 拦截）；`scripts/check_version.py` 校验动态消费方。
2. **行宽**: 120 字符（Ruff 格式 + 导入序统一）。
7. **排除目录**: `node/`/`ffmpeg/`/`downloads/`/`__pycache__/` 在所有工具均排除。

> 关键约定 #3–#6、#8–#16 详情已外迁至 dlr-dev-playbook `references/key-conventions.md`。

---

## 外迁内容路由

> 命中场景时按需加载（目录同上）：
> 已知坑 → `known-pitfalls.md` · 测试编写约定 → `testing-conventions.md` · 并发与线程模型 → `concurrency-model.md` · CI/workflow → `ci-workflow.md` · 打包与冒烟 → `build-details.md` · mypy typings/ 存根 → `static-check-adjudication.md` · 注释检查工具 → `annotation-tools.md` · 关键约定 #3–#6、#8–#16 → `key-conventions.md`
