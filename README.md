![video_spider](https://socialify.git.ci/y123ao6/DouyinLiveRecorder/image?font=Inter&forks=1&language=1&owner=1&pattern=Circuit%20Board&stargazers=1&theme=Light)

简体中文&nbsp;&nbsp;|&nbsp;&nbsp;[**English**](README_EN.md)

## 💡 简介

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)
[![Python Version](https://img.shields.io/badge/python-v3.14%2B%7Cv3.15%2B-blue?logo=python)](https://www.python.org/downloads/)
[![Node.js Version](https://img.shields.io/badge/node.js-LTS_v24%2B%7CLTS_V26%2B-blue?logo=node.js)](https://nodejs.org/en/download)
[![FFmpeg Version](https://img.shields.io/badge/ffmpeg-v9.1%2B-blue?logo=ffmpeg)](https://www.ffmpeg.org/download.html)
[![Docker Version](https://img.shields.io/badge/docker-v20.10%2B-blue?logo=docker)](https://docs.docker.com/get-docker/)
[![Supported Platforms](https://img.shields.io/badge/platforms-Windows%7CLinux%7CmacOS-blue)](https://github.com/y123ao6/DouyinLiveRecorder)
[![GitHub issues](https://img.shields.io/github/issues/y123ao6/DouyinLiveRecorder)](https://github.com/y123ao6/DouyinLiveRecorder/issues)
[![Latest Release](https://img.shields.io/github/v/release/y123ao6/DouyinLiveRecorder)](https://github.com/y123ao6/DouyinLiveRecorder/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/y123ao6/DouyinLiveRecorder/total)](https://github.com/y123ao6/DouyinLiveRecorder/releases/latest)
[![Stars](https://img.shields.io/github/stars/y123ao6/DouyinLiveRecorder)](https://github.com/y123ao6/DouyinLiveRecorder/stargazers)

一款简易的可循环值守的直播录制工具，基于 FFmpeg 实现多平台直播源录制，支持自定义配置录制以及直播状态推送。

上游项目：[ihmily/DouyinLiveRecorder](https://github.com/ihmily/DouyinLiveRecorder)

## ✨ 功能特性

| 功能 | 说明 |
| --- | --- |
| 🎯 **多平台支持** | 支持抖音、TikTok、YouTube、快手、虎牙、斗鱼、B站等平台（持续添加中） |
| 🔄 **循环值守** | 自动检测直播状态，开播自动录制，断播自动停止 |
| 🎬 **多种格式** | 支持 TS、MKV、FLV、MP4、MP3、M4A 等格式输出 |
| 🖥️ **三模式运行** | 命令行模式、GUI 图形界面模式、Web 管理面板模式 |
| 📊 **画质监控** | 实时检测各直播间实际画质，画质降级时自动告警 |
| 💬 **弹幕录制** | 抖音 / 斗鱼 / 虎牙 / B站 / TwitchTV 弹幕采集，按分片输出 SRT 字幕，与视频同起同停 |
| 👀 **弹幕监控** | 独立的弹幕实时查看模式（不落盘），GUI 与 Web 面板均可查看 |
| 🎞️ **弹幕烧录** | 可选将弹幕渲染为 ASS 并烧录进视频（产出「原名_弹幕.<原扩展名>」，原文件保留），支持滚动/固定、类型白名单、礼物门槛与启动补烧；Docker 镜像内置中文字体别名 |
| ⚡ **快速重试** | 录制结束后可选有界快速复检窗口（间隔 / 窗口 / 冷却四项配置，按直播间独立计时，默认关闭） |
| 🛑 **优雅退出** | 单实例本机 `127.0.0.1` token 鉴权控制通道，支持 `python main.py --stop --pid <PID>`；运行时事件 2.1 下发 `runtime_stopping` / `runtime_stopped` |
| 🏷️ **主播名自动更新** | 主播改名后自动同步 `URL_config.ini` 并重命名录制目录与文件 |
| 📱 **消息推送** | 支持钉钉、微信、邮箱、TG、Bark、NTFY、PushPlus 等推送 |
| 🐳 **Docker 支持** | 支持 Docker 容器化部署，开箱即用 |
| 🌐 **国际化** | 内置简体中文 / English (US) / English (UK) / 繁體中文 四语，GUI 与 Web 面板免重启热切换 |
| ⚙️ **灵活配置** | 支持按直播间自定义画质、格式、分段录制等，配置改动热加载 |
| 🔐 **Web 安全** | Token 认证、登录爆破限流、路径穿越防护、敏感配置脱敏、未认证写保护 |

## 🚀 快速开始

### 方式一：下载运行包（推荐新手）

1. 进入 [Releases](https://github.com/y123ao6/DouyinLiveRecorder/releases) 下载最新发布的 zip 压缩包。
   每个平台各出 **lite**（不含内置 ffmpeg/node，首启时程序尝试自动获取）与 **full**（内置运行时）两包。
   附件名的**平台段**由 `build_exe.make_zip()` 取 `sys.platform` 经 `{"win32": "windows", "darwin": "macos"}`
   归一（其余一律归 `linux`），**架构段**才是 `platform.machine().lower()` 的实际取值：

   | 运行平台 | 附件名 |
   | --- | --- |
   | Windows x64 | `DouyinLiveRecorder-v<版本>-windows-amd64-lite.zip` / `-full.zip` |
   | Linux x86_64 | `DouyinLiveRecorder-v<版本>-linux-x86_64-lite.zip` / `-full.zip` |
   | Linux aarch64 | `DouyinLiveRecorder-v<版本>-linux-aarch64-lite.zip` / `-full.zip` |
   | macOS（Apple Silicon） | `DouyinLiveRecorder-v<版本>-macos-arm64-lite.zip` / `-full.zip` |

   > Linux 上 lite 包的自动获取顺序是 `yum` → `apt` → 官方月末构建直下（后者按 GitHub 公布的 asset digest 校验，需 `api.github.com` 可达；全链路都失败时才会提示手动安装）。
2. 解压后，在 `config` 文件夹内的 `URL_config.ini` 中添加直播间地址
3. 运行 `DouyinLiveRecorder.exe` 开始录制

### 方式二：源码运行（推荐开发者）

```bash
# 克隆项目
git clone https://github.com/y123ao6/DouyinLiveRecorder.git
cd DouyinLiveRecorder

# 安装依赖（推荐使用 uv）
uv sync
# uv sync 按仓库内 uv.lock 精确解析并创建 .venv；该锁文件随仓库分发、与 pyproject.toml 对齐。
# CI 与容器镜像走 pip + requirements.txt（按下限解析）、不消费 uv.lock，两条路径可能落到不同版本。

# 或者使用 pip
pip install -r requirements.txt

# 运行程序
python main.py        # 命令行模式
python gui.py         # GUI 图形界面模式
python web.py         # Web 管理面板模式
```

### 方式三：Docker 运行

```bash
# 命令行录制模式（默认，不占用端口）
docker compose up -d

# Web 管理面板模式（浏览器访问 http://localhost:8000）
# 注意：需先在 config/config.ini 的 [Web] 节设置 web_host = 0.0.0.0，
#       并建议开启 web_auth_enable = true 配置访问密码
docker compose --profile web up -d

# 或本地构建并启动（APP_VERSION 取自 pyproject.toml；缺省则镜像 LABEL version 固化为空串）
docker build --build-arg APP_VERSION="$(python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")" -t douyin-live-recorder .
docker run -d -v ./config:/app/config -v ./downloads:/app/downloads -v ./logs:/app/logs -v ./backup_config:/app/backup_config douyin-live-recorder
```

> 容器内 FFmpeg 与 Node.js 由镜像自带（apt 安装），无需挂载本地 `ffmpeg/`、`node/` 目录；
> `config/`、`downloads/`、`logs/`、`backup_config/` 通过卷挂载持久化。容器以非 root 的 `recorder`
> 用户运行，若用上面的 `docker run` 直接 bind mount 宿主机目录，需保证属主为 UID 1000
> （或改用 compose 中的命名卷 `dlr_downloads` / `dlr_logs` / `dlr_backup_config`）。
> 不想本地构建时，可直接拉取 GHCR 上的预构建多架构镜像（`linux/amd64` + `linux/arm64`），
> 命令见下方「🐋 Docker 部署」的「拉取预构建的多架构镜像（GHCR）」小节。

### 手动安装 ffmpeg（Windows 用户指南）

Windows 版会在启动时自动从官方源 gyan.dev 下载 ffmpeg——**这是 Windows 上唯一的自动下载路径**（不设镜像兜底，
因为镜像产物没有可核对的官方摘要）。自动安装失败时（多为 gyan.dev 不可达、代理/防火墙拦截，
或 SHA256 基线校验被拒），照下面三步手动安装即可。

1. **下载官方 zip**：<https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip>
   需要自行核对来源时，比对该 zip 的官方摘要文档
   <https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip.sha256>（程序自动安装时校验用的就是这份）。
2. **把解压出来的 `bin` 文件夹放进程序目录并改名为 `ffmpeg`**：

| 你的运行方式 | 放置结果（务必是这一层） |
| --- | --- |
| 下载的运行包（exe） | `DouyinLiveRecorder\ffmpeg\ffmpeg.exe` |
| 源码运行 / 单文件版脚本 | `<项目根>\ffmpeg\ffmpeg.exe` |

   - **不要**保留成 `ffmpeg\bin\ffmpeg.exe`——程序只把 `ffmpeg\` 这一层目录加入查找路径，不会进子目录寻找。
   - 请把同目录下的 `ffprobe.exe` 一并放入（发布包出包自检要求 ffmpeg 与 ffprobe 都在且可执行）。
3. **验证**：在 `ffmpeg\` 目录里执行 `ffmpeg -version`，能打印版本号即成功。随后重启程序，
   日志（`logs\streamget.log`）中不再出现「未安装 ffmpeg。」即为生效。

也可以改用系统级安装（`winget install Gyan.FFmpeg`、Chocolatey，或任何你信任的构建）把它装进
系统 `PATH`——程序同样按 `PATH` 查找，两种放法等效。

> 适用范围：**full 版**发布包已内置 ffmpeg，一般无需任何安装；**lite 版**与单文件版不含，需自动安装
> 或按上文手动安装。macOS 走 Homebrew；Linux 依次为 `yum` → `apt` → 官方月末构建直下（按 `api.github.com`
> 公布的 asset digest 校验，需该域名可达）；三条都失败时按各自发行版方式手动安装。
> Apple Silicon 上「包内那份」与「系统原生那份」的取舍见下方常见问题。

## 🎈 已支持平台

**国内站点（37 个）**：抖音 | 快手 | 虎牙 | 斗鱼 | YY | B站 | 小红书 | bigo | blued | 网易CC | 千度热播 | 猫耳FM | Look直播 | TwitCasting | 百度 | 微博 | 酷狗 | 花椒 | 流星 | Acfun | 畅聊 | 映客 | 音播 | 知乎 | 嗨秀 | VV星球 | 17Live | 浪Live | 飘飘 | 六间房 | 乐嗨 | 花猫 | 淘宝 | 京东 | 咪咕 | 连接 | 来秀

**海外站点（14 个）**：TikTok | SOOP(原AfreecaTV) | PandaTV | WinkTV | TTingLive(原Flextv) | PopkonTV | TwitchTV | LiveMe | ShowRoom | CHZZK | Shopee | YouTube | Faceit | Picarto

> 合计 **51 个**平台（持续添加平台中）。各平台数据获取函数位于 `src/spider.py`，流地址解析位于 `src/stream.py`。

**弹幕录制支持（5 个平台）**：抖音直播 | 斗鱼直播 | 虎牙直播 | B站直播 | TwitchTV

**实际画质回采与降级告警（7 个平台）**：抖音 | TikTok | 快手 | 虎牙 | 斗鱼 | B站 | 网易CC

**斗鱼支持的链接形态（两种域名走同一套录制流程）**：`https://www.douyu.com/8751648` | `https://m.douyu.com/8751648`（移动端）。尾斜杠（`.../8751648/`）、查询参数（`...?rid=8751648`、`...?dyshid=...`）、`http://` 协议与附加路径均可识别；字母号与分享链接会先还原为数字房间号再取流。链接缺少房间号或房间号非法时给出明确错误提示（链接入日志前一律脱敏）。

**B站支持的链接形态（两种域名走同一套录制流程）**：`https://live.bilibili.com/22747736` | `https://b23.tv/22747736`（移动端分享短域，纯数字房间号；尾斜杠、查询参数与 `http://` 协议均可识别）。字母短码（如 `https://b23.tv/ZyQrgYf`）会先跟随 302 跳转解析出真实房间号（结果进程内缓存，不重复请求）再取流；跳转落地不是B站直播间、或链接缺少房间号 / 房间号非法时给出明确错误提示（链接入日志前一律脱敏）。

**虎牙支持的链接形态（移动端分享短链与桌面链接走同一套录制流程）**：`https://www.huya.com/30764624` | `https://hy.fan/30764624`（移动端分享域，纯数字路径段即房间号；尾斜杠、查询参数与 `http://` 协议均可识别）。字母短码（如 `https://hy.fan/JbmwoV`）会先跟随 301 跳转解析出真实房间段（结果进程内缓存，不重复请求）再归一为桌面链接取流；跳转落地不是虎牙直播间、或链接缺少房间号 / 房间号非法时给出明确错误提示（链接入日志前一律脱敏）。

## 📁 项目结构

```
DouyinLiveRecorder/
├── config/                     # config.ini（主配置）+ URL_config.ini（直播间列表）
├── assets/app.ico              # 应用图标（GUI 托盘 / Web favicon / 打包产物）
├── src/
│   ├── 入口与调度：__init__ · spider · stream · stream_select · scheduler · room · fast_retry · runtime_events
│   ├── 基础设施：utils · logger · proxy · ttwid · http_config · async_http · sync_http · cdn_host_pin · cookie_cache · log_archive · startup_cleanup
│   ├── 配置与安装：config_io · config_bool · config_read · node_install · ffmpeg_*
│   ├── 录制后处理：ffmpeg_proc · video_postprocess · notify · recorder_status
│   ├── Web：web_api · web_models · web_config · web_tray
│   ├── GUI：gui_qt/（app · main_window · theme · widgets · tray · settings_dialog · pages 五页）+ ui_*
│   ├── 弹幕：base · collector · danmaku_monitor · srt_writer · ws_client · danmaku_burn · danmaku_subtitle · platforms/ · proto/
│   └── javascript/             # 5 个签名脚本
├── web/                        # index.html · app.js · motion.js · style.css
├── i18n/                       # zh_CN po/mo（961 键 + 头部 = 962 条）· en_US.json · en_GB.json · zh_TW.yaml
├── downloads/ · logs/ · backup_config/  # 运行时产物（git 忽略）
├── scripts/                    # run_gates · check_* · compile_po · sync_metadata · smoke_test · sync_version · extract_i18n_strings · report_bundle_size · douyin_live_recorder_standalone
├── tests/                      # pytest 用例 + frontend/*.mjs
├── docs/                       # agent-reference · changelog · gui-redesign · rust-acceleration · worklog
├── main.py / gui.py / web.py   # CLI / GUI / Web 三个入口
├── i18n.py · msg_push.py · shutdown_control.py · build_exe.py
├── requirements.txt · pyproject.toml · uv.lock
├── rust/                       # PyO3 扩展 src._dlr_core（Cargo.toml + rust-toolchain.toml + src/）
├── docker/                     # 镜像构建辅助（99-danmaku-font.conf 中文字体别名）
├── Dockerfile · docker-compose.yaml · .dockerignore · .gitignore · .gitattributes
├── index.html · StopRecording.vbs
└── README.md · README_EN.md · CODE_WIKI.md · CODE_WIKI_EN.md · AGENTS.md
```

> 完整逐文件目录树见 [`CODE_WIKI.md`](CODE_WIKI.md) 的「目录结构」。

## ⚙️ 配置说明

### 基础配置 (config/config.ini)

> 同一节内出现重复键不再让整份配置失效：按最后一次取值读取，并落一条点名「节 / 键 / 行号」的告警（经 `src/config_read.py` 容错读取层，2026-10-17 起生效）。

```ini
[录制设置]
# 界面语言：zh_CN | en_US | en_GB | zh_TW（留空跟随系统语言；值支持 zh_cn/zh-CN/en/en-GB/zh-Hant 等写法，自动归一；对应语言文件缺失时回退 en_US）
language =
# 是否跳过代理检测(是/否)
是否跳过代理检测(是/否) = 是
# 是否启用日志文件(是/否)
是否启用日志文件(是/否) = 是
# 启动时清理陈旧字节码缓存：仅当版本号或源码内容变化时清一次（源码没变则零动作）；
# 范围只有程序目录与 src/ 下的 __pycache__，不含 tests/ scripts/ downloads/ 等目录
是否启动时清理陈旧字节码缓存(是/否) = 是
# 直播保存路径(不填则默认 downloads/)
直播保存路径(不填则默认) =
# 主播改名时自动更新 URL_config.ini 并同步重命名录制目录/文件（默认 是）
是否自动更新主播名(是/否) = 是
# 保存文件夹是否以作者区分
保存文件夹是否以作者区分 = 是
# 保存文件夹是否以时间区分
保存文件夹是否以时间区分 = 否
# 保存文件夹是否以标题区分
保存文件夹是否以标题区分 = 否
# 保存文件名是否包含标题
保存文件名是否包含标题 = 否
# 是否去除名称中的表情符号
是否去除名称中的表情符号 = 是
# 视频保存格式 ts|mkv|flv|mp4|mp3音频|m4a音频
视频保存格式ts|mkv|flv|mp4|mp3音频|m4a音频 = ts
# 录制画质 原画|超清|高清|标清|流畅
原画|超清|高清|标清|流畅 = 原画
# 自定义画质选项(逗号分隔) - 用户自选画质子集，留空或全部非法时回退引擎内置全集（默认 空）；
# WEB 端增删画质 / GUI 端「切换画质」写回本项，选非默认画质按「画质,直播间地址」写回 config/URL_config.ini
自定义画质选项(逗号分隔) =
# 是否使用代理ip(是/否)
是否使用代理ip(是/否) = 否
# 代理地址
代理地址 =
# 同一时间访问网络的线程数
同一时间访问网络的线程数 = 3
# 最大同时录制数 - 全局并发录制上限，0 为不限制（默认 0）；改值后下一轮检测循环生效
最大同时录制数(0为不限制) = 0
# 循环时间(秒) - 直播状态检测间隔（默认 60）
循环时间(秒) = 60
# 录制结束后短时加速复检（默认关闭，保留原有「结束后 30 秒复检一次」行为）
# 四项仅开启快速检测时生效：间隔 15~300、窗口 60~1800、冷却 300~86400 秒，越界夹取、非法值回落默认
录制结束后快速检测(是/否) = 否
快速检测间隔(秒) = 30
快速检测窗口(秒) = 300
快速检测冷却(秒) = 900
# 排队读取网址时间(秒)
排队读取网址时间(秒) = 0
# 是否显示循环秒数
是否显示循环秒数 = 否
# 是否显示直播源地址
是否显示直播源地址 = 否
# 分段录制是否开启
分段录制是否开启 = 是
# 是否启用HLS采集(是/否) - 关闭则只走 FLV 等非 HLS 候选
是否启用HLS采集(是/否) = 是
# HLS采集排除平台(逗号分隔) - 命中平台无视「是否启用HLS采集」配置、恒按 FLV 采集
# （平台名须与日志/配置中显示的完全一致，如：斗鱼直播,虎牙直播；留空不排除任何平台）
HLS采集排除平台(逗号分隔) = 虎牙直播
# 是否启用https录制 - 已整合原「是否强制启用https录制」与「是否禁用SSL证书验证(是/否)」：
# 开启 = 流地址以 https 拉流并跳过 SSL 证书校验；关闭 = 流地址以 http 拉流并恢复默认证书校验
# （旧键「是否强制启用https录制」的值会自动迁移继承；TikTok/YouTube 等 https-only 海外平台在关闭时保持原样）
是否启用https录制 = 是
# 禁用SSL证书验证的平台(逗号分隔) - 仅在「是否启用https录制 = 否」（http 模式、需证书校验）时生效。
# FFmpeg 9.0 起 TLS 证书验证默认开启，证书异常平台需在此豁免；启动时会自动追加必需平台
# （虎牙直播 / B站直播），只追加不移除用户手填项
禁用SSL证书验证的平台(逗号分隔) = 虎牙直播,B站直播
# 录制空间剩余阈值(gb)
录制空间剩余阈值(gb) = 1.0
# 视频分段时间(秒)（默认 1800）
视频分段时间(秒) = 1800
# 录制完成后自动转为mp4格式
录制完成后自动转为mp4格式 = 否
# mp4格式重新编码为h264
mp4格式重新编码为h264 = 否
# 追加格式后删除原文件
追加格式后删除原文件 = 是
# 生成时间字幕文件
生成时间字幕文件 = 否
# 是否录制完成后执行自定义脚本
是否录制完成后执行自定义脚本 = 否
# 自定义脚本执行命令
自定义脚本执行命令 =
# 使用代理录制的平台(逗号分隔)
使用代理录制的平台(逗号分隔) = tiktok, sooplive, pandalive, winktv, flextv, popkontv, twitch, liveme, showroom, chzzk, shopee, shp, youtu, faceit
# 额外使用代理录制的平台(逗号分隔)
额外使用代理录制的平台(逗号分隔) =
# 是否录制弹幕(是/否) - 开启后弹幕落为 SRT 字幕文件，与视频录制同起同停
是否录制弹幕(是/否) = 是
# 是否弹幕监控(是/否) - 仅实时查看弹幕、不写 SRT（与弹幕录制解耦，可单独开启）
是否弹幕监控(是/否) = 是
# 弹幕分片时长(秒) - SRT 分片粒度，建议与「视频分段时间(秒)」一致
弹幕分片时长(秒) = 1800
# 弹幕录制平台(逗号分隔) - 目前支持的 5 个平台
弹幕录制平台(逗号分隔) = 斗鱼直播,B站直播,虎牙直播,抖音直播,TwitchTV
# ---- 弹幕烧录（产出「原名_弹幕.<原扩展名>」，原文件保留；逐段重编码耗时较长，默认关闭）----
# 显示方式：滚动 = 从右往左飘屏；固定 = 停在顶部一条条换
弹幕显示方式(滚动/固定) = 滚动
# 参与字幕的消息类型：chat=评论 superChat=醒目留言 gift=礼物 emoji=表情
弹幕字幕包含的消息类型(逗号分隔) = chat,superChat,gift,emoji
# 礼物最低钻石数门槛；0 = 全部显示
弹幕礼物最低钻石数 = 0
# 画面上同时最多飘几行
弹幕最多同时显示行数 = 4
# 滚动模式 = 一条弹幕从右飘到左的秒数；固定模式 = 每条停留的秒数
弹幕单条显示时长(秒) = 8
# 弹幕字号（按 1080p 画面计）；竖屏或 4K 录制可按需调到 30~60
弹幕字号(像素) = 40
# 录完自动把弹幕烧进画面（仅在弹幕录制开启且非音频录制时生效）
录制完成后自动将弹幕烧录到视频(是/否) = 否
# 上次没烧完（断电/强退）的场次，下次启动时自动补烧（仅在烧录开启时生效）
启动时自动补烧遗漏的弹幕(是/否) = 是
# 单次录制时长上限（秒）；0 表示不限制
单次录制时长上限(秒,0为不限制) = 0
```

### 推送配置 (config/config.ini)

```ini
[推送配置]
# 可选微信|钉钉|tg|邮箱|bark|ntfy|pushplus 可填多个
直播状态推送渠道 =
钉钉推送接口链接 =
微信推送接口链接 =
bark推送接口链接 =
bark推送中断级别 = active
bark推送铃声 = bell
钉钉通知@对象(填手机号) =
钉钉通知@全体(是/否) = 否
tgapi令牌 =
tg聊天id(个人或者群组id) =
smtp邮件服务器 =
是否使用smtp服务ssl加密(是/否) = 是
smtp邮件服务器端口 =
邮箱登录账号 =
发件人密码(授权码) =
发件人邮箱 =
发件人显示昵称 =
收件人邮箱 =
ntfy推送地址 =
ntfy推送标签 = tada
ntfy推送邮箱 =
pushplus推送token =
自定义推送标题 = 直播间状态更新通知
自定义开播推送内容 =
自定义关播推送内容 =
只推送通知不录制(是/否) = 否
直播推送检测频率(秒) = 1800
开播推送开启(是/否) = 是
关播推送开启(是/否) = 否
```

### Cookie 配置 (config/config.ini)

```ini
[Cookie]
# 录制抖音必填：请填入从浏览器 live.douyin.com 复制的有效 cookie（至少包含 ttwid）
# 留空将自动尝试获取访客 ttwid（可能触发风控，建议填写）
抖音cookie =
# 单独指定抖音 ttwid（留空则由 src/ttwid.py 自动获取并进程级缓存）
ttwid =
快手cookie =
tiktok_cookie =
tiktok_guest_cookie =
虎牙cookie =
斗鱼cookie =
yy_cookie =
b站cookie =
小红书cookie =
# 小红书 app 端接口的会话 sid（xy-common-params 头），留空则用内置缺省（可能已过期）
# 优先级：环境变量 XHS_SESSION_SID > 本键 > 内置缺省
xhs_session_sid =
bigo_cookie =
# ... 共 51 个平台 cookie 键，其余详见 config.ini
```

> 访客类 cookie（抖音 ttwid、快手 did 等）由 `src/cookie_cache.py` 以「归一化网址 + 代理」为 key 做进程级共享缓存（默认 30 分钟 TTL），多直播间并发时不会重复拉取触发风控。

### 授权配置 (config/config.ini)

```ini
[Authorization]
# PopkonTV 登录后取得的 token（由账号密码自动登录后写回）
popkontv_token =
```

### 账号密码配置 (config/config.ini)

```ini
[账号密码]
sooplive账号 =
sooplive密码 =
flextv账号 =
flextv密码 =
popkontv账号 =
partner_code = P-00001
popkontv密码 =
twitcasting账号类型 = normal
twitcasting账号 =
twitcasting密码 =
```

### Web 管理面板配置 (config/config.ini)

```ini
[Web]
# Web 管理面板监听地址（默认仅本机；Docker/LAN 部署再显式改为 0.0.0.0）
web_host = 127.0.0.1
# Web 管理面板端口
web_port = 8000
# 是否启用密码登录（true/false）
web_auth_enable = false
# 访问密码（启用认证时必填）
web_password =
# token 有效期（秒）
web_token_expiry = 86400
# 是否显示控制台窗口（false 时后台运行，日志写入 logs/web_console.log）
web_show_console = true
# 控制台最小化到系统托盘（而非任务栏），仅 Windows 生效；
# 关闭按钮会被禁用，退出请使用托盘图标的「退出程序」
web_minimize_to_tray = true
# 受信任的反向代理来源（逗号分隔）。留空时不解析 X-Forwarded-For；
# 置于 Nginx/Caddy 之后时填入代理 IP，登录限流才能取到真实客户端 IP
web_trusted_proxy =
# 允许的 Host / Origin 白名单（逗号分隔）。仅在把 web_host 绑到 0.0.0.0/:: 且通过域名访问时需要；
# 未列出的多级域名 Host 会被拒绝，用于阻断 DNS 重绑定（attacker.tld → 127.0.0.1）
web_allowed_hosts =
# 面板图标路径：Web 面板右上角「导入图标」上传后写入（副本在 config/icons/ 下）；
# 同时用于浏览器标签图标（GET /favicon.ico）与 Windows 托盘图标。留空 = 内置 assets/app.ico
web_tray_icon =
```

> `web_host` 在仓库默认配置中为 `127.0.0.1`（仅本机可访问）。Docker 或需局域网/公网访问时改为 `0.0.0.0`，并务必同时开启 `web_auth_enable` 与 `web_password`。

### GUI 界面配置 (config/config.ini)

```ini
[GUI]
# 界面主题：light | dark | high_contrast（留空跟随系统外观明暗；GUI 侧边栏「界面主题」菜单选择后自动写回）
gui_theme =
# 界面缩放：85 | 100 | 115 | 130 | 150（留空 = 按屏幕可用区自动选档；菜单选择后即时生效并写回）
gui_scale =
# 界面字体：留空 = 系统默认（Microsoft YaHei UI）；填字体族名即用之
gui_font =
# 自定义字体文件路径：由侧边栏「导入字体…」写入；字体副本存放在 config/fonts/ 下
gui_font_file =
# 自定义托盘 / 窗口图标路径：由侧边栏「导入图标…」写入；图标副本存放在 config/icons/ 下
# 留空 = 内置图标 assets/app.ico（16/24/32/48/64/128/256 七档）
gui_tray_icon =
```

> 字体相关说明：下拉里的预设族按**本机是否已安装**过滤，避免出现「选了没反应」的项；
> 「导入字体…」支持 `.ttf` / `.otf` / `.ttc`（SFNT 容器），`.woff2` / `.woff` 属网页传输格式、
> Qt 在 Windows 下无法直接加载网页字体格式，需先转成 ttf/otf；日志终端与 URL 编辑器固定用等宽字体，
> 不随此项变化（保持字符对齐）。
>
> 图标相关说明：侧边栏「导入图标…」只接受 `.ico`——Windows 的托盘、资源管理器、任务栏与窗口标题栏
> 都从 ICO 容器里按场景取档（16px 托盘、256px 大图标），单一 PNG 在这几处要么发虚要么不被识别。
> 导入时必须含 16×16（缺则托盘被系统硬缩、圆环糊成一团），建议同时含 256×256（缺只提示、不拦）。
> 图标副本落 `config/icons/`，配置里记的是副本路径——删掉原文件不会让图标消失；加载失败一律静默回落
> 到内置图标（再退到自绘），不影响启动。

### 直播间配置 (config/URL_config.ini)

抖音支持以下 5 种直播间/主页地址格式（其余平台格式见下方各平台示例）：

```
# 1) 网页端主播直播间（数字房间号）
https://live.douyin.com/745964462470

# 2) app端主播直播间（分享短链）
https://v.douyin.com/iQFeBnt/

# 3) 抖音号拼接（https://live.douyin.com/ + 抖音号，支持 VR 直播录制）
https://live.douyin.com/yall1102

# 4) app端主播主页（分享短链）
https://v.douyin.com/CeiU5cbX

# 5) 网页端主播主页（用户页地址）
https://www.douyin.com/user/MS4wLjABAAAA3kr2yA4aRD-sjf9cx8xkOH8Di3RjktpKcAvqIetpsF0
```

> 说明：
> - 格式 1/3/5 走网页端接口（支持 VR 直播）；格式 2/4 走 app 端接口
> - 格式 5（网页端主播主页 `www.douyin.com/user/<sec_uid>`）会直接从地址提取 `sec_user_id` 并解析出抖音号，按直播间地址走网页端接口录制，无需经过 app 端探测
> - 格式 4（app 端主页）等短链形态会先探测直播间地址，失败则自动回退到抖音号解析、再走网页端接口录制

```ini
# 指定画质（画质,直播间地址）
超清，https://live.douyin.com/745964462470

# 指定画质和主播名（画质,直播间地址,主播:名称）
高清，https://live.bilibili.com/123456，主播: B站主播

# 注释直播间（在地址前加 #）
# https://live.douyin.com/123456789
```

### 环境变量配置

| 变量名 | 说明 | 示例 |
| --- | --- | --- |
| `PYTHONUNBUFFERED` | 实时输出日志 | `1` |
| `PYTHONDONTWRITEBYTECODE` | 不生成 .pyc 文件 | `1` |
| `PYTHONIOENCODING` | Python 输出编码 | `utf-8` |
| `TZ` | 时区设置 | `Asia/Shanghai` |
| `TERM` | 终端类型 | `xterm-256color` |

### 项目特定环境变量

> 除上表通用变量外，程序还读取以下变量；取值 `1` / `true` / `yes` 视为开启（凭据类留空时回退到配置或内置缺省）。

| 变量名 | 说明 |
| --- | --- |
| `XHS_SESSION_SID` | 小红书 app 端会话 sid，优先级：环境变量 > `config.ini [Cookie] xhs_session_sid` > 内置缺省 |
| `TIKTOK_GUEST_COOKIE` | TikTok 访客 cookie，优先级：环境变量 > `config.ini [Cookie] tiktok_guest_cookie` > 内置缺省 |
| `POPKONTV_APP_CREDENTIAL` | 覆盖 PopkonTV app credential，用于凭据轮换、无需改代码 |
| `DLR_JS_STRICT_HASH` | 设为开启后，签名脚本 SHA256 与钉定值不符即拒绝执行（默认只告警不阻断） |
| `DLR_BACKUP_KEEP_SECRETS` | 设为开启后，配置备份保留明文凭据（默认脱敏为 `***`）；仅在确认备份去向可信时使用 |
| `DOUYIN_WEB_ALLOW_INSECURE` | 破例开关：允许 Web 面板在关闭认证 / 绑定非回环地址时仍启动并放行请求。**不推荐**，仅用于已自行做好网络隔离的部署 |
| `DOUYIN_WEB_ALLOW_INTERNAL_TARGET` | 破例开关：允许 `[Web]` 中的代理 / SMTP / 推送地址指向本机或内网自建服务（如与录制器同机部署的 ntfy）。**不推荐** |
| `DOUYIN_SKIP_RUNTIME_CHECK` | 导入 `src` 时跳过 Node.js 运行时检查与自动安装，供测试 / CI / 静态工具使用 |
| `DLR_GUI_PARENT` | 标记当前进程为 GUI 父进程（内部使用，日志归档等场景识别） |
| `DLR_RUNTIME_SHA256` | 发布路径按槽位注入目标运行时哈希（JSON），优先于在线值、冲突只告警不覆盖；用于逐字节复现 |
| `DLR_RUNTIME_PIN_SOURCE` | `build_exe.py` 运行时二进制在线来源档位：`off` / `verify` / `adopt`（默认 `off`；发布工作流 `build-release.yml` 使用 `adopt`） |

## 🎬 使用说明

### 命令行模式

```bash
python main.py
```

### GUI 图形界面模式

```bash
python gui.py
```

GUI 功能（侧边导航 5 页）：
- 📊 控制台 - 录制状态总览、启停控制
- 🎯 画质监控 - 实时检测各直播间实际画质是否与设置一致
- 💬 弹幕监控 - 实时查看各房间弹幕流，支持按房间/类型过滤
- 📝 URL 配置 - 直播间地址管理
- 📋 运行日志 - 子进程日志查看

侧边栏另提供**外观**（浅色/深色/跟随系统）与**语言 Language**（简体中文 / English (US) / English (UK) / 繁體中文）选择器，切换语言即时生效并写回 `config.ini`，无需重启。

系统托盘图标支持最小化到托盘后台运行。

### Web 管理面板模式

```bash
python web.py
```

启动后浏览器访问 `http://localhost:8000`。

功能：
- **仪表盘**：实时查看监测/录制数、错误数、磁盘剩余、录制中列表、日志（定时轮询刷新）
- **直播间管理**：在线增删改查直播间地址、启用/禁用（自动热加载到录制主循环）
- **配置编辑**：在线编辑 config.ini 各项（录制设置/推送/Cookie 等），敏感配置项脱敏
- **文件浏览**：浏览 downloads 目录并下载录制文件
- **实际画质展示**：录制表格显示"设置画质/实际画质"，降级时标红高亮
- **弹幕查看**：读取弹幕监控枢纽快照，实时展示各房间弹幕事件
- **语言切换**：顶栏语言选择器，四语即时切换（写回配置并热切换进程内翻译，无需重启）

主要 API 路由（`/api/*` 除 `/api/auth/status`、`/health` 与 `/api/login` 外均需 Token，认证关闭时放行；`/favicon.ico` 公开）：

| 路由 | 方法 | 功能 |
| --- | --- | --- |
| `/api/login`、`/api/logout` | POST | 密码登录返回 Token / 登出并吊销当前 Token |
| `/api/auth/status`、`/health` | GET | 认证状态 / 服务探活（均公开，`/health` 不受 `web_auth_enable` 支配） |
| `/api/status` | GET | 录制状态（含实际画质） |
| `/api/status/stream` | GET | 录制状态 SSE 流 |
| `/api/recording/toggle` | POST | 全局开始 / 停止录制 |
| `/api/rooms` | GET/POST/PUT/DELETE | 直播间增删改查 |
| `/api/rooms/toggle` | POST | 启用 / 禁用直播间 |
| `/api/rooms/quality`、`/api/rooms/qualities` | PUT / GET+PUT | 单个直播间画质设置 / 画质列表查询与批量设置 |
| `/api/config` | GET/PUT | 读取 / 修改配置 |
| `/api/language` | GET/PUT | 查询 / 切换界面语言 |
| `/api/files`、`/api/files/download` | GET | 录制文件浏览与下载 |
| `/api/logs` | GET | 查询最近 N 行日志 |
| `/api/danmaku` | GET | 弹幕监控快照 |
| `/api/icon`、`/favicon.ico` | POST / GET | 上传面板与托盘图标 / 浏览器标签图标（公开） |

Web 模式与命令行模式共用同一录制引擎与配置文件，直播间地址的增删改会自动被录制主循环热加载。

后台运行模式：将 `web_show_console` 设为 `false`，Windows 下会隐藏控制台窗口，日志写入 `logs/web_console.log`，程序完全后台运行。

Windows 下控制台默认「最小化到系统托盘」（`web_minimize_to_tray = true`）：点击最小化后窗口不在任务栏显示，而是收起到系统托盘，双击托盘图标即可恢复；标题栏关闭按钮已禁用，需从托盘图标菜单的「退出程序」退出。

> ⚠️ **安全提示**：默认仅监听 `127.0.0.1` 且未启用认证；若为 Docker / 局域网 / 公网访问改绑 `0.0.0.0`，必须同时开启 `web_auth_enable` 并设置强密码。

### 录制格式推荐

- **长时间录制**：推荐使用 `ts` 格式，实时写入，断电不易损坏
- **短时间录制**：推荐使用 `mp4` 或 `mkv` 格式，录制完成后直接可用
- **仅音频录制**：推荐使用 `mp3` 或 `m4a` 格式

### 画质说明

| 画质代码 | 中文名 | 说明 |
| --- | --- | --- |
| OD | 原画 | Original Definition，最高画质 |
| BD | 蓝光 | Blu-ray，超高清 |
| UHD | 超清 | Ultra HD |
| HD | 高清 | High Definition |
| SD | 标清 | Standard Definition |
| LD | 流畅 | Low Definition，最低画质 |

支持平台：抖音、TikTok、快手、虎牙、斗鱼、B站、网易CC。当平台实际下发画质低于设置画质时，会自动告警并标记。

### 采集方式选择（HLS/FLV）

录制拉流源在 HLS（m3u8，逐段拉取）与 FLV（单条长连接）之间自动选择：默认优先 HLS、校验不可达时按序回退 FLV，最后兜底 `record_url`。由两个配置项共同控制：

| 配置项 | 作用 |
| --- | --- |
| `是否启用HLS采集(是/否)` | 全局开关：开启（默认）时优先使用 HLS 源，不可达或源不存在时回退 FLV；关闭则所有平台只走 FLV 等非 HLS 候选 |
| `HLS采集排除平台(逗号分隔)` | 平台级排除列表：命中平台**无视全局开关、恒按 FLV 采集**（等效于仅对该平台关闭 HLS 采集，HLS 源不参与候选与回退） |

- **适用场景**：整体偏好 HLS 录制（HLS 逐段拉取免疫单条长连接被 CDN 掐断），但个别平台的 HLS 源不稳定或被风控，希望仅该平台强制走 FLV 时，将其加入排除列表即可——无需为此关闭全局 HLS 开关
- **填写格式**：平台名须与日志/配置文件中显示的**完全一致**（如 `斗鱼直播`，不能简写为 `斗鱼`）；多个平台逗号分隔（中英文逗号均可），如 `斗鱼直播,虎牙直播`；留空（默认）不排除任何平台，行为与旧版本完全一致
- **优先级语义**：排除列表优先于全局开关——即使「是否启用HLS采集(是/否) = 是」，命中平台也只走 FLV；列表外平台不受任何影响，仍按全局配置 HLS 优先
- **边界行为**：排除平台若解析结果仅有 HLS 源且无 FLV/record_url 可回退，本轮放弃录制并输出告警（日志会提示「可将该平台移出排除列表恢复 HLS 采集」）；h265 编码的 FLV 源不再触发切换 HLS（h265 FLV 录制自动改存 TS 格式的逻辑不受影响）
- **热更新**：主循环每轮重读配置，修改保存后无需重启程序，下一轮监测即生效

### 弹幕录制与弹幕监控

弹幕功能由两个**相互解耦**的开关控制，可单独或同时开启：

| 配置项 | 作用 |
| --- | --- |
| `是否录制弹幕(是/否)` | 弹幕落盘为 SRT 字幕文件，与视频录制同起同停 |
| `是否弹幕监控(是/否)` | 仅实时查看弹幕，不写 SRT（GUI「弹幕监控」页 / Web `/api/danmaku`） |
| `弹幕分片时长(秒)` | SRT 分片粒度，建议与「视频分段时间(秒)」一致 |
| `弹幕录制平台(逗号分隔)` | 启用弹幕的平台白名单 |

- **支持平台（5 个）**：抖音直播、斗鱼直播、虎牙直播、B站直播、TwitchTV
- **输出文件**：SRT 与视频分片一一对应，命名为 `{基础名}_{分片序号:03d}.srt`（如 `_000.srt` 对应 `_000.ts`）；未分段时为 `{基础名}.srt`。时间轴以单调时钟为基准，与 ffmpeg `segment -reset_timestamps` 的 PTS 对齐，可直接被播放器加载
- **弹幕连接直连**：弹幕 WebSocket 显式不跟随系统代理，避免 SOCKS 代理环境下连接即断
- **监控边车日志**：弹幕监控事件同时写入 `logs/danmaku_monitor.jsonl`（5MB 轮转）
- 抖音弹幕在 Cookie 为空时会自动获取访客 ttwid；B站弹幕会自动获取真实 buvid（登录 cookie → spi 接口 → 首页 Set-Cookie → 随机兜底）

**弹幕字幕与烧录**（上游弹幕烧录链移植，依赖零新增）：

- 开启烧录后，采集器在写 SRT 的同时落盘 `<基础名>.danmaku.jsonl`（逐行 `ts` / `type` / `user` / `content` / `offset`，`offset` 与 SRT 共用录制起点单调时钟锚点）；`src/danmaku_subtitle.py` 将 jsonl 渲染为 ASS（滚动 `\an7`+`\move` 多轨道飘屏或固定顶部轮换，礼物 / 表情独立样式，默认白名单 `chat,superChat,gift,emoji`），`src/danmaku_burn.py` 负责 ffprobe 探测 / ASS 切片平移 / ffmpeg `ass=` 烧录
- 开启 `录制完成后自动将弹幕烧录到视频(是/否)` 后，录完按实际分辨率重排字幕并烧进画面，产出 `<原名>_弹幕.<原扩展名>`（原文件保留、产物已存在则幂等跳过）；分段录像按前段实际时长累加偏移**串行**处理，避免 ffmpeg 关键帧切段边界导致的时间轴漂移；烧录是逐段重编码的重活，独立后台线程执行、不占转码池
- `启动时自动补烧遗漏的弹幕(是/否)`（默认「是」）会在启动时扫描未烧完场次（ASS 文件 mtime 超过 600 秒才扫、已带 `_弹幕` 的产物跳过），仅在烧录开关开启时生效
- 显示面由 8 项配置控制：`弹幕显示方式(滚动/固定)`、`弹幕字幕包含的消息类型(逗号分隔)`、`弹幕礼物最低钻石数`、`弹幕最多同时显示行数`、`弹幕单条显示时长(秒)`、`弹幕字号(像素)`、`录制完成后自动将弹幕烧录到视频(是/否)`、`启动时自动补烧遗漏的弹幕(是/否)`；仅非音频录制且弹幕录制开启时工作
- Docker 镜像内置 `fonts-wqy-microhei` 与 `docker/99-danmaku-font.conf` 别名（微软雅黑 / SimHei / Noto Sans CJK SC → WenQuanYi Micro Hei），避免 libass 找不到中文字体时画面出现空白方块

### 录制结束后快速重试

默认关闭的录制结束后加速复检，由 `[录制设置]` 的 4 项配置控制（配置示例见「基础配置」）：

| 配置项 | 默认值 | 作用 |
| --- | --- | --- |
| `录制结束后快速检测(是/否)` | 否 | 总开关；关闭时保留原有「结束后 30 秒复检一次」行为 |
| `快速检测间隔(秒)` | 30 | 窗口内复检间隔（夹取 15~300） |
| `快速检测窗口(秒)` | 300 | 录制结束后保持加速的时长（夹取 60~1800） |
| `快速检测冷却(秒)` | 900 | 窗口结束后的强制冷却，防止反复加速（夹取 300~86400） |

- 窗口状态按直播间 URL 保存在进程内（`src/fast_retry.py`），房间线程退出后由主循环重新拉起时仍可复用同一窗口；使用单调时钟，配置值越界夹取、非法值回落默认
- 仅在「录制自然结束 / 后端异常退出」时开启窗口；离线监测、禁用、退出、停止、磁盘限流均不开启，重复结束不续期；禁用开关会同时取消活动窗口与冷却
- 开启后替代旧的一次性 30 秒快检，但 `sum(error_window)>=5` 的 +60 秒错误退避仍优先；四语 i18n 与 `runtime_events` 2.1 同步覆盖该路径

### 主播名自动更新

开启 `是否自动更新主播名(是/否)`（默认「是」）后，程序在每轮解析到最新主播名时，若与 `URL_config.ini` 中记录的名称不同，会自动完成两件事：

1. **重命名文件系统**：`{保存路径}/{平台}/{旧主播名}` → 新主播名目录；递归重命名目录树内所有以 `{旧名}_` 开头的录制产物（TS / FLV / SRT / 字幕）及以 `_{旧名}` 结尾的标题目录；若新名目录已存在则逐项合并移入（兼容主播改回曾用名）
2. **回写配置文件**：按 URL 段级精确匹配只替换该行的主播名字段，完整保留画质段、`#` 注释前缀与行尾换行风格；操作幂等

安全约束：

- 检测点位于「解析直播数据之后、录制启动之前」，此时该线程必然不在录制中，天然避开 ffmpeg 文件占用窗口
- **先文件系统、后配置文件，两者全部成功才切换本轮使用名**；任一失败则保持旧名并在下轮轮询自动重试
- 个别文件被后台转码/播放器占用时仅告警跳过，不阻塞整体
- 自动跳过自定义流地址（其主播名含每轮随机 UUID）与清洗后为空白的昵称
- 关闭该开关即保持手动名称不变

### 多语言与界面切换

内置四套翻译目录，加载时按 `gettext .mo → <lang>.json → <lang>.yaml` 依次探测：

| 语言码 | 显示名 | 目录文件 |
| --- | --- | --- |
| `zh_CN` | 简体中文 | `i18n/zh_CN/LC_MESSAGES/zh_CN.mo` |
| `en_US` | English (US) | `i18n/en_US.json` |
| `en_GB` | English (UK) | `i18n/en_GB.json` |
| `zh_TW` | 繁體中文 | `i18n/zh_TW.yaml` |

- 配置键 `language`：留空跟随系统语言；取值支持 `zh_cn` / `zh-CN` / `en` / `en-US` / `en-GB` / `zh-Hant` / `zh_CN.UTF-8` 等写法，自动归一化到规范语言码；键值不可识别或对应语言文件缺失时回退 `en_US`
- **热切换**：GUI 侧边栏语言选择器、Web 面板顶栏语言选择器、直接编辑 `config.ini` 三种途径均可切换；命令行主循环每轮检测配置变化并即时重载翻译，**无需重启进程**（录制中的 ffmpeg 子进程不受影响）
- 翻译不再依赖 `LANG` / `LANGUAGE` 环境变量（Windows 普遍未设置）
- `zh_TW.yaml` 需要 `PyYAML`；缺失时仅损失该语言，其余格式不受影响
- `web/app.js` 另内置一套独立的 Web 面板前端四语目录（141 键），与后端 `i18n/` 目录（各 961 键）互不相通

### 停止录制

- **Windows**：执行 `StopRecording.vbs` 或在命令行按 `Ctrl+C`
- **Linux/macOS**：在命令行按 `Ctrl+C`
- **单实例优雅退出（Windows / Linux / macOS）**：`python main.py --stop --pid <PID>`（或 `douyin-recorder --stop --pid <PID>`）。录制器在 `logs/runtime_control.<pid>.json` 原子写入本机 `127.0.0.1` 控制地址与随机 token，退出命令经 token 常量时间比对请求有序退出（不杀进程、不触发 banner / 配置读取 / 日志归档 / 备份线程）；外部请求退出时会等待房间线程排空并下发 `runtime_stopping` / `runtime_stopped` 事件（`src/runtime_events.py` 协议 2.1）。Web 模式不启动该控制服务
- **Docker**：执行 `docker-compose stop`

### 注意事项

1. 如需录制 TikTok、SOOP(原AfreecaTV) 等海外平台，请在配置中开启代理
2. 长时间挂机建议将循环时间设置长一些（如 60 秒），避免请求频繁被封 IP
3. 直播结束后会自动保存文件，无需手动停止
4. 如遇录制的视频文件损坏，建议使用 `ts` 格式录制
5. 录制抖音需要填写有效的 cookie（至少包含 ttwid），否则可能触发风控
6. 部分平台需要 Node.js 环境运行 JavaScript 签名脚本，Windows 下会自动安装

## 🐋 Docker 部署

### 前置要求

- 已安装 [Docker](https://docs.docker.com/get-docker/)
- 已安装 [Docker Compose](https://docs.docker.com/compose/install/)

### 快速启动

```bash
# 1. 克隆项目
git clone https://github.com/y123ao6/DouyinLiveRecorder.git
cd DouyinLiveRecorder

# 2. 编辑配置文件
# 在 config/URL_config.ini 中添加直播间地址

# 3. 启动容器（默认命令行录制模式）
docker compose up -d

# 4. 查看日志
docker compose logs -f
```

### 拉取预构建的多架构镜像（GHCR）

发布工作流 `.github/workflows/docker-publish.yml` 在每次推 `v*` tag 时，由原生 amd64 与 arm64 两个 runner
各构建并推送一层，再按 manifest digest 合成多架构清单——**同一条 `docker pull` 在 x86_64 与 arm64 主机上
都会拿到本机架构那一层**：

```bash
# <owner> 换成实际持有该镜像的 GitHub 账号名（GHCR 命名空间一律小写）
docker pull ghcr.io/<owner>/douyin-live-recorder:latest
docker run -d -v ./config:/app/config -v ./downloads:/app/downloads \
  -v ./logs:/app/logs -v ./backup_config:/app/backup_config \
  ghcr.io/<owner>/douyin-live-recorder:latest
```

- 标签形态：`latest` 与 `vX.Y.Z`；`latest` 只随 `v*` tag 产出，不开放手动触发覆盖。
  两个分架构 tag（`:vX.Y.Z-amd64` / `-arm64`）属合成前的中间产物，当前不会自动清理。
- 匿名拉取要求该 GHCR 包的可见性为 **public**——那是仓库设置层面的一次性人工动作。
- 与 `docker-compose.yaml` 里的 `image: y123ao6/douyin-live-recorder:latest` **刻意不同源**（`gui` 服务另用 `:latest-gui`，见下方「切换运行模式」）：compose 走
  `pull_policy: build` 就地构建（不拉 registry 上的同名镜像），上面「快速启动」的说明保持不变；
  要用 GHCR 预构建镜像请按上面的 `docker run`，arm64 主机走 compose 就地构建同样可行。

### 切换运行模式

`docker-compose.yaml` 已内置三个服务（recorder / web / gui），通过 profile 切换，无需修改文件：

```bash
# 命令行录制模式（默认，不占用端口）
docker compose up -d

# Web 管理面板模式（映射 8000 端口，浏览器访问 http://localhost:8000）
docker compose --profile web up -d

# GUI 模式（需 X11 显示环境，先在宿主机执行 xhost +local:，
# 并取消 docker-compose.yaml 中 gui 服务 DISPLAY 与 /tmp/.X11-unix 挂载的注释）
docker compose --profile gui up -d
```

> ℹ️ 镜像分两种依赖形态：`recorder` / `web` 用的默认镜像**不装** GUI 窗口层依赖（PySide6 解压后
> 本机实测 647.56MB，而这两个服务在屏蔽它后导入链完整，装进来也用不上）；`--profile gui` 会按
> `--build-arg INSTALL_GUI=true` **单独构建另一枚 tag**（`...:latest-gui`）并同时补装 Qt 运行库，
> 因此首次启用 GUI 模式会多一次构建，也不会覆盖 recorder / web 正在使用的镜像。

> ⚠️ Web 模式注意：`web.py` 默认监听 `127.0.0.1`，容器内必须在 `config/config.ini`
> 的 `[Web]` 节设置 `web_host = 0.0.0.0` 才能从宿主机访问；同时建议开启
> `web_auth_enable = true` 并配置 `web_password`。

### 数据挂载

```yaml
volumes:
  - ./config:/app/config:rw          # 配置文件目录（必需，宿主机 bind mount）
  - dlr_downloads:/app/downloads     # 录制文件下载目录（命名卷）
  - dlr_logs:/app/logs               # 运行日志目录（命名卷）
  - dlr_backup_config:/app/backup_config  # 配置备份目录（命名卷）
```

> downloads / logs / backup_config 使用命名卷（首次创建继承镜像内 `recorder:recorder` 属主），
> 避免 Linux 宿主 bind mount 被 dockerd 以 root:root 建目录导致非 root 进程写失败（M-22）；
> 卷名在 `docker-compose.yaml` 底部 `volumes` 段声明。

### 端口映射

仅 `web` 服务（Web 管理面板模式）映射端口，`recorder` / `gui` 服务不监听任何端口：

```yaml
ports:
  - "127.0.0.1:8000:8000"   # Web 管理面板端口（仅 --profile web 时生效，默认只暴露给宿主机本地）
```

### 环境变量

> 与上文「环境变量配置」同一张表（`TZ` / `PYTHONUNBUFFERED` / `PYTHONDONTWRITEBYTECODE` / `PYTHONIOENCODING` / `TERM`），compose 已按该表注入，此处不重复列举。

### Docker 镜像特性

- **多阶段构建**：builder 阶段安装依赖到虚拟环境，runtime 阶段精简镜像
- **非 root 用户**：使用 `recorder` 用户运行，提升安全性
- **健康检查**：自动检测 `main.py` 或 `web.py` 进程是否存活（GUI 镜像覆盖为 `gui.py`）
- **资源限制**：默认限制 2 CPU / 2G 内存（可在 docker-compose.yaml 调整）
- **日志轮转**：单文件 50MB，最多保留 3 份
- **内置 Node.js LTS（24 / 26 两条线）**：用于运行 JavaScript 签名脚本；镜像默认 24，`--build-arg NODE_MAJOR=26` 切到 26，两条线的 NodeSource 脚本都钉 SHA256

## 🛠️ 开发指南

### 环境要求

- Python >= 3.14（已实测兼容 3.15；CI 按 3.14 / 3.15 双版本跑全量测试，兼容范围事实源见 `pyproject.toml [tool.douyin-live-recorder]`）
- FFmpeg (Windows 版启动时自动从官方源下载；Linux 依次为 `yum` → `apt` → 官方月末构建直下、macOS 走 Homebrew，
  包管理器路线需 root/管理员，三条都失败时手动安装)
- Node.js 24 / 26 两条 LTS 均受支持（兼容声明 24.22.2 / 26.14.0，CI 双线覆盖；Windows 下自动下载并解压到程序目录，Linux 按发行版走
  `yum`（RHEL 系，需 EPEL）或 `apt`、macOS 走 Homebrew，包管理器路线需 root/管理员，失败时手动安装）
- 容器镜像另可用 `--build-arg PYTHON_VERSION=3.15` / `--build-arg NODE_MAJOR=26` 切换运行时；两项默认值仍为 3.14 / 24

### 安装开发依赖

```bash
# 使用 uv（推荐）
uv sync --dev
# --dev 在 uv.lock 的锁定面上追加 dev 依赖组，不会绕过锁文件重新解析。

# 或使用 pip
pip install -r requirements.txt
pip install .[dev]
```

### Rust 扩展本地构建（可选）

`src._dlr_core` 是 PyO3 扩展，缺失时 Python 侧自动降级纯 Python、调用点零改动，普通使用与打包产物无需单独编译。修改 `rust/` 后需重新编译：

```bash
pip install -e ".[build]"      # 一次装齐 PyInstaller + maturin（构建后端）
maturin develop --release      # 编译并装回 .venv 的 src._dlr_core
```

### 代码规范

```bash
# 格式化代码 + 导入排序 + 确定性 lint（line-length = 120；配置见 pyproject.toml [tool.ruff]）
python -m ruff format .
python -m ruff check --select E9,F821,F811,I .

# 类型检查（本地补充；逐行 # ty: ignore[规则] - 理由 抑制）
ty check

# 类型检查（CI 以 mypy 为准；不带路径，范围由 pyproject.toml [tool.mypy].files 定义）
mypy

# 类型检查（本地增强，可选）：basedpyright
# 已在 pyproject.toml 配置 [tool.basedpyright]，venvPath 指向工作区 .venv（相对路径，可移植）
# 首次需创建并安装依赖：python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
basedpyright

# 运行测试
pytest
```

> **注释规范**：模块/函数说明统一使用 `#` 行注释，不使用三引号 `"""` 文档字符串；功能性多行字符串字面量（模板/SQL）改用单引号 + 换行拼接而非 `"""`。

> **五工具质量门禁**：本项目以 `mypy`（src + tests）/ `basedpyright`（本地补充）/ `pytest`（0 warnings）/ `ruff format --check` + `ruff check` / `ty check` 联合作为质量门禁，CI 全绿为合入前提。通过数与覆盖率以最近一次门禁输出为准。

> **门禁一键入口**：`python scripts/run_gates.py` 按固定顺序跑完全部 `--check` 型门禁，并在末尾追加一次全量 `pytest -q` 检查 warnings summary（任一失败非 0 退出），覆盖率门槛另由 `python scripts/check_coverage.py` 把关；门禁命令须带 `PYTHONUTF8=1`（GBK locale 防跳过），具体命令与版本以 [`AGENTS.md`](AGENTS.md)「格式化命令」为准。

> **测试说明**：`tests/test_web_api.py` 的符号链接相关用例（`TestListFiles::test_broken_symlink_skipped` / `test_symlink_outside_skipped`）在无法创建真实符号链接的环境（未开启开发者模式的 Windows、部分沙箱）会自动 `pytest.skip`，属正常现象，不代表代码缺陷。

### 项目文档

- [CODE_WIKI.md](CODE_WIKI.md) - 项目架构文档（详细的模块说明、依赖关系、设计模式）

### Web/接口冒烟测试

项目内置通用、零依赖的 Web/接口冒烟测试工具 `scripts/smoke_test.py`（纯标准库，无需安装第三方包），可对 Web 管理面板等**运行中 HTTP 接口**做轻量探活。

```bash
# 检查本机 Web 管理面板（默认 127.0.0.1:8000，示例配置见 scripts/smoke_web.json）
python scripts/smoke_test.py -c scripts/smoke_web.json

# 生成 HTML 报告
python scripts/smoke_test.py -c scripts/smoke_web.json -r smoke_report.html -f html
```

- 配置驱动（JSON）：`url` / `method` / `expected_status` / `timeout` / 请求头 / 请求体 / 响应应包含文本 / 期望 JSON 字段
- 支持 `base_url` 前缀拼接；控制台 / JSON / HTML 三种报告；失败时退出码非 0（可接入 CI）
- 与 `build_exe.py --smoke`（打包产物冒烟）不同，本工具针对**运行中的 HTTP 接口**做探活，两者互补
- 默认用例 `scripts/smoke_web.json` 探活 Web 面板 `/`（首页 200）与 `/health`（`{"status": "ok"}`，由 `src/web_api.py` 提供的公开探活端点，不受 `web_auth_enable` 支配）
- **已接入 CI**：`.github/workflows/ci.yml` 的 `test` job 在 pytest 之后受控启动 `python web.py`，就绪后跑 `scripts/smoke_web.json` 冒烟（经 `.github/actions/retry` 处理网络抖动、失败保留 `logs/web-smoke-*` 工件并使 job 变红），补齐「面板进程能否真正监听并应答」这条 TestClient 覆盖不到的链路

### 添加新平台支持

**视频录制平台：**

1. 在 `src/spider.py` 中添加平台流地址解析函数（参考现有平台实现）
2. 在 `src/stream.py` 中添加流地址解析函数，返回值包含 `actual_quality` 和 `available_qualities` 字段
3. 在 `main.py` 中添加平台识别逻辑（`PLATFORM_HOST` 列表和录制分支）
4. 更新 `README.md` 和 `CODE_WIKI.md`

**弹幕录制平台（如需支持弹幕）：**

1. 在 `src/platforms/` 下新建 `<平台>.py`，继承 `src/base.py` 的 `DanmakuBase`，实现连接/鉴权/消息解析
2. 在 `src/__init__.py` 的弹幕平台注册表中登记（平台名与 `main.py` 的 platform 标识一致），由 `get_danmaku_class` / `get_danmaku_collector` 工厂解耦创建
3. 在 `main.py` 的弹幕录制接线处补充平台分支（构造 `record_danmaku_args` 并传入 `check_subprocess`）
4. 更新 `README.md` 和 `CODE_WIKI.md`

> 注：弹幕子系统与 `src/spider.py`（视频流地址解析）是平行解耦的两套抽象，`spider.py` 不 import `src/platforms`。

## ❓ 常见问题

**Q: 录制时提示 "缺少 ffmpeg 无法进行录制"**

```bash
# Ubuntu/Debian
sudo apt install ffmpeg

# macOS
brew install ffmpeg

# Windows：full 版运行包已自带 ffmpeg，无需安装；
# lite 版 / 单文件版若自动安装失败，按「快速开始 → 手动安装 ffmpeg（Windows 用户指南）」放置
# 为 <程序目录>\ffmpeg\ffmpeg.exe（+ ffprobe.exe）即可，不要留在 ffmpeg\bin\ 子目录下。
```

**Q: Apple Silicon（M 系列芯片）Mac 上实际用的是哪一份 ffmpeg？**

发布包（full 版）内置的 macOS ffmpeg 是上游的 **x86_64 静态构建**（ffmpeg.org 官方只发布
「Static builds for macOS 64-bit」，**不提供 arm64 构建**），在 Apple Silicon 上经 **Rosetta 2**
转译执行。为避免它遮蔽用户自己安装的原生构建：当「macOS + arm64 + 系统 PATH 上已有另一份
ffmpeg」三条同时成立时，程序**优先使用系统那份**（例如 `brew install ffmpeg` 装上的原生
arm64 构建），不再把包内 `ffmpeg/` 目录前置到 `PATH`；其余情况（Intel Mac、Windows、Linux、
系统里没有 ffmpeg、或 PATH 上探到的其实就是包内那一份）维持原样，仍使用包内那份。
单文件版脚本 `scripts/douyin_live_recorder_standalone.py` 采用同一判据，只是表现为「`find_ffmpeg()` 直接
返回系统那份的路径」而不是调整 `PATH`。

确认当前生效的是哪一份：

```bash
ffmpeg -version          # Homebrew 安装的会带 --prefix=/opt/homebrew/...（Apple Silicon 原生）
                          # 包内的 evermeet 静态构建没有该前缀
which ffmpeg              # 指向包内 ffmpeg/ 目录 = 用的是包内那份
```

或查看 debug 日志（`config.ini` 中 `是否启用日志文件 = 是` 时写入 `logs/streamget.log`）里的
「FFmpeg PATH 优先级」一行，它会明确写出「让位于系统原生 ffmpeg <路径>」还是「仍前置包内目录 <路径>」。

> Docker 镜像不受此策略影响：镜像内的 ffmpeg 由 apt 安装，Apple Silicon 上按本机架构构建/运行
> Linux arm64 容器，本来就是原生执行。

**Q: 提示 "缺少 Node.js" 或 "exejs" 相关错误**

```bash
# Ubuntu/Debian
curl -fsSL https://deb.nodesource.com/setup_24.x | bash -
sudo apt-get install -y nodejs

# macOS
brew install node

# Windows
# 程序会自动下载安装到 node/ 目录
```

**Q: 提示 "IP 被禁止，请更换设备或网络"**

- 检查是否开启了代理
- 降低循环监测频率
- 等待一段时间后再尝试

**Q: 抖音风控无法获取数据**

- 在 `config.ini` 的 `[Cookie]` 节填入从浏览器 `live.douyin.com` 复制的有效 cookie（至少包含 `ttwid`）
- 降低循环监测频率（默认循环时间 60 秒，已较保守，可酌情调大）
- 更换 IP 或使用代理
- 排查要点（实测结论）：
  - 抖音风控的典型信号是 **HTTP 200 + 空响应体**，而非 4xx 错误码；日志里看到 `web/enter` 返回 `status_code=10002 / unknown error` 后自动回退 HTML 抓取是**正常的容错链路**，不代表录制失败
  - 请求抖音接口必须使用**桌面端 User-Agent**，旧版移动端 UA 会被静默限流（返回空 body）
  - 主页类链接（格式 4/5）请直接填写完整地址；`iesdouyin.com/share/user/` 旧路径已变为反爬壳页，请勿使用

**Q: HLS 校验失败日志空白，总是回退到 FLV**

- 现象：日志出现 `get_response_status 校验失败（判定为不可达）: `（消息空白）后紧跟 `HLS URL validation failed, falling back to FLV`，且反复出现
- 原因（已修复于 2026-08-05）：
  - Windows 下 `socket.timeout` / `TimeoutError` 的 `str()` 为空，导致异常日志显示为空白，无法判断是超时、连接被拒还是证书问题
  - 流地址校验函数原先静默吞掉所有异常（`except Exception: return False`），回退 FLV 时无任何原因可查
  - m3u8 源 HEAD 探测原先未覆盖 404（抖音等 CDN 常对 HEAD 返回 404 而 GET 可正常拉流），且从 HLS 源选择到校验调用**未透传代理**，导致 TikTok 等需代理平台直连校验超时误判不可达
- 修复后表现：异常日志会带 URL 与异常类型；所有失败路径记录详细警告（含状态码 / content-type）；m3u8 HEAD 非 2xx（**含 404**）一律补 `Range: bytes=0-0` GET 探测；HLS 源选择正确透传代理。重新运行后若仍回退，日志会直接给出真实原因（如 `ConnectTimeout`、`HEAD=404, Range-GET=403`），此时多为 CDN 域名被墙或主播流地址失效等环境问题，而非代码误判

**Q: 录制的视频文件损坏**

- 推荐使用 `ts` 格式录制
- 检查磁盘空间是否充足
- 检查网络是否稳定

**Q: 如何只推送开播通知不录制？**

在 `config.ini` 的 `[推送配置]` 节设置 `只推送通知不录制(是/否) = 是`

**Q: Web 面板忘记密码怎么办？**

直接编辑 `config/config.ini` 中的 `web_password` 项，修改后重启 `web.py` 即可。密码变更后所有现有 Token 会自动失效，需重新登录。

## ❤️ 贡献者

<a href="https://github.com/y123ao6/DouyinLiveRecorder/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=y123ao6/DouyinLiveRecorder" />
</a>

## 📄 许可证

本项目基于 [MITNC-1.1 License](LICENSE) 开源，欢迎 Star 和 Fork！

## ⏳ 更新日志

### v5.0.0 (2027-01-02) — 上游弹幕烧录链适配移植（ASS 渲染 / ffmpeg 烧录 / jsonl / 启动补烧 / Docker 中文字体）/ 上游 DLR_4.0.7_e002 有界快速重试与单实例鉴权优雅退出（runtime_events 2.1）/ Web 面板多语言维护与四语目录同步至 961 键 / 版本与元数据对齐至 5.0.0

> 本版本（v5.0.0，2027-01-02）是一次「弹幕烧录落地 + 退出与重试控制补全 + 多语言收口」周期：① **弹幕烧录**——移植上游弹幕渲染与烧录链，采集侧增写 `<基础名>.danmaku.jsonl`，新增 `src/danmaku_subtitle.py` / `src/danmaku_burn.py` 与 8 项配置，Docker 镜像补中文字体与 fontconfig 别名；② **快速重试与优雅退出**——适配上游 DLR_4.0.7_e002，新增 `src/fast_retry.py`（4 项配置，默认关闭）与根目录 `shutdown_control.py`（`--stop --pid` 本机 token 鉴权控制），`src/runtime_events.py` 升至 2.1；③ **多语言与维护**——GUI 可见文案补译、英译目录错值修正，四语键集统一至 961 键，Web 面板 `fmtTime` / 超时错误 / `aria-label` 随语言切换，内嵌面板目录 139 → 141；④ **版本对齐**——`pyproject.toml` / `rust/Cargo.toml` / `uv.lock` / egg-info 版本号统一为 5.0.0。**运行时依赖零增删（仍 17 条）**，详细根因与验证见 [CODE_WIKI.md](CODE_WIKI.md) 与 [归档卷](docs/changelog/code-wiki-history-zh.md)。

**✨ 新增功能 / 改进**
- **弹幕字幕与烧录链**：`src/danmaku_subtitle.py` 提供 jsonl → SRT/ASS 纯函数渲染（滚动 / 固定、礼物与表情样式、类型白名单 `chat,superChat,gift,emoji`）；`src/danmaku_burn.py` 参数化封装 ffprobe 探测 / ASS 切片平移 / ffmpeg `ass=` 烧录 / 分段串行偏移 / 启动补烧；`src/collector.py` 增写 `<base>.danmaku.jsonl`（offset 与 SRT 共用单调时钟锚点）；产出「原名_弹幕.<原扩展名>」并保留原文件
- **录制结束后快速重试**：`src/fast_retry.py::FastRetryWindow` 按 URL 跨房间线程交接复用有界窗口与冷却（单调时钟、越界夹取、非法值回落），新增 4 项配置键，默认关闭并保留旧的一次性 30 秒快检，`sum(error_window)>=5` 的 +60 秒错误退避仍优先
- **单实例优雅退出**：根目录 `shutdown_control.py` 在 `logs/runtime_control.<pid>.json` 原子发布本机 `127.0.0.1` 控制描述与随机 token，`python main.py --stop --pid <PID>` 早退请求有序退出（不触发 banner / 配置读取 / 日志归档 / 备份线程）；`src/runtime_events.py` 升至 2.1，新增 `runtime_stopping` / `runtime_stopped` 与退出原因
- **Docker 中文字体**：Dockerfile 装 `fonts-wqy-microhei` + fontconfig，新增 `docker/99-danmaku-font.conf` 别名，解决 libass 找不到中文字体时烧录画面出现空白方块
- **四语 i18n 与 Web 面板多语言**：补齐 2 条未接 `i18n.tr` 的 GUI 可见文案，修正 en_US / en_GB 错语译文与拼写；`web/app.js` 的 `fmtTime` 按语言格式化、超时与网络异常本地化、新增 `aria-label` 语言同步，四语目录各 961 键、`zh_CN.mo` 962 条，面板内嵌四语目录 141 键

**🐛 修复的问题**
- 配置编码容错：`src/utils.py::read_text_auto`（utf-8-sig / utf-8 / gbk / gb18030 依次尝试）接入三处配置读取点，记事本另存为 ANSI / GBK 后不再启动崩溃，重复键检测同步改为容错读取
- Web 面板语言切换后刷新无认证风险横幅与文件时间列，`common.timeout` / `common.networkError` 替代裸英文超时与网络错误文本

**⚠️ 破坏性变更 / 行为变化**
- 弹幕烧录默认关闭；开启后分段录像的转码/烧录由并行改为串行以满足烧录偏移累加；`--stop --pid` 早退不触发常规启动副作用，Web 模式不启动单实例控制服务
- 版本号统一升至 `5.0.0`（`pyproject.toml` / `rust/Cargo.toml` / `uv.lock` / egg-info），`rust/Cargo.toml` 跟随主仓版本

**📦 依赖变更**
- 运行时依赖零增删，保持 17 条；烧录渲染层仅用标准库、烧录复用已有 ffmpeg、弹幕采集沿用自研 `websockets` 体系，未引入上游 `websocket-client`

**🛠️ 仓库维护与文档**
- `PKG-INFO` 内嵌 README 与 `README.md` 逐字节对齐；本轮 README 按 5.0.0 实际代码定点补齐 12 项配置键、弹幕烧录 / 快速重试 / 优雅退出说明、环境变量、API 路由与 i18n 键数，并修正门禁入口与 Docker 运行说明

**🧪 测试与验证**
- 新增 `tests/test_danmaku_subtitle.py` / `tests/test_danmaku_burn.py` / `tests/test_fast_retry.py` / `tests/test_shutdown_control.py` 与 `runtime_events` 2.1 用例；前端 4 个 `.mjs` 共 100 passed；定向门禁与 i18n 目录一致性校验通过。真机端到端烧录、快速重试在真实房间的轮询节奏与 PyInstaller 冻结包的 `--stop` 未执行，详见 [归档卷](docs/changelog/code-wiki-history-zh.md) 的未验证项

### v4.9.0 (2026-12-08 ~ 2027-01-01) — Rust 扩展三项下沉（Tars 解码 / SSRF aton / X-Bogus 字节运算，差分 1825 条）/ 平台链接识别改 DNS 标签边界准入并统一分派 / JS 引擎统一为 exejs（摘除 PyExecJS）/ 持续监控列表随直播间状态动态维护 / 快手 CDN 节点固定与 Docker IPv4 优先 / 抖音「暂无直播间」语义与 MP4 校验发布 / 审查整改（S/M 组与 L-01~L-06）/ 许可证升级 MITNC-1.1 与元数据单一事实源对账 / 全仓注释审计取消 13% 密度下限 / maturin 纳入 build extra 并加 CI 自证

> 本版本（v4.9.0，2026-12-08 ~ 2027-01-01）是一次「热点继续下沉 + 准入口径统一 + 录制与安全加固 + 元数据收口」周期：① **Rust 加速扩容**——新增 `decode_hy_push`、`ipv4_from_aton`、`_xbogus` 的 RC4 + 自定义 base64 三项下沉，导出 4 个新符号并同步 `.pyi`，差分锁扩到 1825 条；② **准入与分派统一**——`PLATFORM_HOST` / `OVERSEAS_PLATFORM_HOST` 改 DNS 标签边界 + 祖域条目，抖音 `web_rid` 改按 `urlsplit().path` 取段，Shopee 地区站补分派；③ **录制与平台适配**——持续监控列表动态维护，并适配上游快手源站 CDN 节点固定、Docker IPv4 优先、抖音「暂无直播间」语义、MP4 转码校验后发布与 URL_config 读取持锁；④ **审查整改**——完成 2027-01-01 全仓审查 S/M 组与 2026-12-26 轻微项 L-01~L-06 整改；⑤ **依赖与合规**——JS 引擎统一为 exejs（删除 PyExecJS 回退与类型存根），许可证由 MIT 改为 MITNC-1.0 并升级至 MITNC-1.1，PKG-INFO 改用 `License-Expression` 并移除冲突的 MIT classifier；⑥ **工程收口**——`sync_metadata.py --check` 增加 PKG-INFO 内嵌 README 正文比对并纳入门禁 / pre-commit / CI 三重拦截，全仓注释审计后取消 13% 密度下限，`maturin` 显式纳入 `build` extra 且 CI 加自证，四语 i18n 目录与派生元数据同步。**存在授权范围变更（MIT → MITNC-1.0 → MITNC-1.1）、compose 默认卷挂载语义变化（bind → 命名卷）与依赖面变更（运行时删除 PyExecJS，18 → 17 条）**，见下方专节。详细根因与验证见 [CODE_WIKI.md](CODE_WIKI.md)。

**✨ 新增功能 / 改进**
- **Rust 扩展三项下沉**：`decode_hy_push`（虎牙 Tars 高层解码，单导出不暴露游标类）、`ipv4_from_aton`（SSRF aton 纯算术子集，`stream_select` / `web_config` 收敛为一份）、`_xbogus` 的 RC4 + 自定义 base64；`core_version()` 随 `rust/Cargo.toml` 对齐 4.9.0，扩展缺失时降级纯 Python、调用点零改动。
- **持续监控列表动态维护**：新增 `monitor_url_set` / `recording_url_set` 与 `mark_recording_started` / `mark_recording_ended` 录制钩子；已开播且已录制的房间移出监控、关播后加回并由主循环重新拉起，`monitoring` 改由列表长度派生。
- **构建与打包链补全**：`maturin>=1.9,<2.0` 显式列入 `build` extra（与 `[build-system] requires` 同源），`pip install -e ".[build]"` 一次装齐；CI 发布/打包 job 各加 `python -m maturin --version` 自证，并补齐 Rust 扩展本地构建文档。
- **快手源站 CDN 节点固定与 Docker IPv4 优先**（上游 totootao 适配）：新增 `src/cdn_host_pin.py`，仅 POSIX 下收集快手直播源 A 记录候选、以同源 ffmpeg 命令拉 1 秒探测并固定可用节点到 `/etc/hosts`（缓存 10 分钟，写失败/全失败/异常/atexit 恢复），`_pin_kuaishou_cdn_host` 接入 `start_record`；Dockerfile 向 `/etc/gai.conf` 追加 `precedence ::ffff:0:0/96 100`，容器内 IPv4 优先，规避无 IPv6 出口时 ffmpeg 超时（rc=146）。
- **抖音「暂无直播间」语义、MP4 校验发布与 URL_config 读取持锁**（上游 ringoju1ce 适配）：抖音 web/enter 命中「空列表 + nickname 非空 + `enter_room_id` 空 + `room_status == 2`」返回 `no_live_room`，经 `DouyinStreamUrl` 透传并提前返回 `is_live=False`，`start_record` 轮首归零、轮末 30 分钟复检走 `record_success` 不喂熔断；MP4 转码改用 `.remux-<uuid>.tmp` + ffprobe 视频轨校验 + `os.replace` 原子发布，目标已存在/校验失败时保留源文件并回收临时文件；URL_config.ini 两处读取包入 `file_update_lock` 防整文件重写半写态。
- **四语 i18n 目录与主入口文案同步**：新增快手 CDN 固定 5 条、后处理 2 条及本轮 9 条条目（`弹幕采集器停止异常: {type_name}: {e}`、CLI 直播间网址输入提示、7 条 ffmpeg 退出码提示），并更新 SMTP 文案；`main.py` 3 处 logger f-string 改 `i18n.tr`、输入提示与退出码提示接入查表，`i18n.py::set_language` 加锁原子替换语言码与翻译函数；四语键集合一致（各 929 键、占位符 0 差异），重编译 `zh_CN.mo`（930 条含头部）。

**🐛 修复的问题**
- **平台链接识别与抖音 web_rid 口径**：准入改为 DNS 标签边界 + 祖域条目并统一分派，配置行 URL 做文本清洗，抖音 `web_rid` 改按 `urlsplit().path` 取段（补 `www.douyin.com/root/live/<id>` 形态），Shopee 地区站补分派。
- **2027-01-01 安全审查整改（S/M 组）——发布链与构建**：移除 `DLR_RUNTIME_SHA256` 静态表整表注入以恢复 `--pin-source adopt`（人工注入时 URL/哈希整对回退内置静态表）；Release 预建改 `draft: true` 且仅回收本轮新建；发布 zip 按原字节复制 `StopRecording.vbs`；构建下载体与 tar 解压增加字节/成员数上限；VBS 进程名匹配补右边界；CI pytest warnings 闸门复用首轮输出并纳入 stderr。
- **2027-01-01 安全审查整改——凭据、SSRF、Web / 配置 / 推送 / 网络**：`mask_credentials` 覆盖多 `@` 口令、JSON 转义键、Cookie 分号段与代理账密，logger patcher 覆盖 traceback 异常文本；跨域 m3u8 与抖音 HTML 兜底按目标 host 剥 Cookie，SOOP 接口改 HTTPS；Bearer token 绑定口令指纹与配置文件、SSE 计数随响应释放并设并发上限、`web_password` 一律按明文哈希、敏感键脱敏补 `cookie/session/auth/webhook`；配置写回改行级单键补写并处理续行、备份脱敏覆盖节首缩进键；SMTP 支持 `host:port` 拆分且 STARTTLS 失败中止明文发送；代理候选解析与坏候选回退；DNS 解析线程有界槽位；spider 尾斜杠/`#`/`codec` 参数拼接与子串路由修正，`stream_select` 修复 HLS 302 相对分片基址与 h265 候选保护顺序。
- **2027-01-01 安全审查整改——录制 / GUI / 入口 / Rust / 门禁脚本**：`start_record` 弹幕 `stop()` 异常后仍清理 ffmpeg 与注册表，`_record_output_bytes` 的 `-1` 判零产物失败、等待不覆盖 `+60s` 退避，`_app_root` / `script_path` 支持 pip console_script；GUI 字体偏好启动应用、偏好读取捕 `UnicodeDecodeError`、设置冲突补 `reload`、录制输出空闲 1s 冲刷并清理陈旧 PID；`web.py` 保存/恢复 SIGINT 且线程启动异常收敛；库函数不再 `import main` 触发顶层副作用；Rust Tars `skip` 负长度校验与 Python 对齐、`is_valid_ipv6` 空组判定与正则缓存上限修正、`clean_name` 空白判定收敛，`Cargo.toml` `license-file` 改指 `../LICENSE`，`pyrightconfig.json` 移除非法 `license` 键；门禁守卫、注释等价校验、`run_gates`、`sync_metadata`、`smoke_test` 与独立副本补首请求内网闸/跨源剥头/公共后缀域判/日志脱敏等加固。
- **2026-12-26 轻微项 L-01~L-06 整改**：清理 spider / GUI / standalone / check_skill 等死代码、死分支与死参数，JS 签名脚本补隐式全局声明并同步 `_JS_SHA256_EXPECTED` 钉定；修 `cookie_cache` 副本、`effective_proxy` 缓存键、正则 `#` 终止符、`statusCd` 复查、URL 替换计数、proxy IPv6 校验、`parse_config_bool`、`check_coverage` 非 dict 汇总退 rc=2、安装器 `install_lock` 重入、TOFU 原子写、平台空值/类型兜底、`ws_client` / `collector` 边界等；`web/app.js` 掩码限定/列表代次/语言重渲染/保存重入/弹幕流保护/无障碍文案、`web/motion.js` 回退定时器 16ms 可取消、根 `index.html` 仅改 URL 前缀；构建/CI/仓库卫生同步（`build_exe` 签名 URL 白名单与 zip 成员上限、VBS `Dictionary.Exists`/taskkill 返回码、ignore 临时文件族、pre-commit 排除 `src/javascript/`、retry 末次不 sleep、issue-translator 超时）。

**⚠️ 破坏性变更 / 行为变化**
- **许可证由 MIT 变更为 MITNC-1.1**（本周期内先统一为 MITNC-1.0，随后升级至 MIT + No Capture License (MITNC-1.1)，授权范围收紧）；`pyproject.toml` 声明 `license = "LicenseRef-MITNC-1.1"` 与 `license-files = ["LICENSE"]`，`PKG-INFO` 改为 `License-Expression: LicenseRef-MITNC-1.1` 并移除与 PEP 639 冲突的 MIT classifier。
- **JS 执行引擎统一为 exejs**：删除 `src/spider.py` / `src/utils.py` 的 PyExecJS 回退分支与 `typings/execjs/` 存根，`ProgramError` 对外不变并映射 `ExejsProgramError`。
- **注释密度下限取消**：`check_annotations.py --min-density` 参数移除，密度改纯统计；AGENTS「修改注释只增不改」改为「得到许可后可删改」，删改后须跑 `--baseline` 证明只动注释。
- **compose 默认卷挂载语义变化**：`config` 保留宿主机 bind mount，`downloads` / `logs` / `backup_config` 改用命名卷 `dlr_downloads` / `dlr_logs` / `dlr_backup_config`（首次创建继承镜像内 `recorder:recorder` 属主），既有宿主机目录数据需迁移。

**📦 依赖变更**
- **运行时依赖 -1**：摘除 `PyExecJS`（18 → 17 条），`exejs` 成唯一 JS 引擎；egg-info / uv.lock 同步重生。
- **构建依赖 +1**：`[build]` extra 新增 `maturin>=1.9,<2.0`；Rust crate 依赖 `unicode-normalization` 不进 `requirements.txt`。
- 本周期后续阶段（2026-12-26 / 2027-01-01）无运行时依赖增删、无配置键新增。

**🛠️ 仓库维护与文档**
- 元数据单一事实源对账：`sync_metadata.py --check` 增加 PKG-INFO 内嵌 README 正文比对（漂移退 1），纳入 AGENTS 门禁块 / pre-commit / CI 三重拦截；`README.md` 与 PKG-INFO 内嵌正文逐字节对齐。
- 全仓注释审计（263 文件 / 28,526 行注释）：删除纯历史注、重复块与墓碑注释及 `build_exe.py` 5 处体积标注，AST 完全等价。
- egg-info 重建：`License-Expression` 更新为 `LicenseRef-MITNC-1.1`、内嵌 README 与新版 `README.md` 对齐；`SOURCES.txt` 补 `src/cdn_host_pin.py`、`tests/test_cdn_host_pin.py`、`tests/test_review_20261226_regressions.py`，`top_level.txt` 补 `cdn_host_pin`。
- 双语 CODE_WIKI 按模块改动总览（8 模块 / 32 条）与归档卷同步至 2026-12-21；新增 2027-01-01 按模块改动总览（6 模块 / 23 条），归档卷追加 2026-12-26 与 2027-01-01 三条记录并归档 `CODE_REVIEW_2026-12-26.md` / `CODE_REVIEW_2027-01-01.md`，目录树补 `cdn_host_pin.py`，compose 头注释与 README / CODE_WIKI 数据挂载说明同步为命名卷。

**🧪 测试与验证**
- 差分与变异：Rust 差分锁 1825 条全绿，变异验证×3（Tars 边界 / aton 范围 / xbogus 字母表）效应精确吻合，`cargo test --no-default-features` 8 passed。
- 门禁与新增回归锁：新增 `tests/test_cdn_host_pin.py`（23 条）与 `tests/test_review_20261226_regressions.py`，并同步守卫/配置/弹幕/下载/同源/网络/独立副本/Tars/ICO/脱敏/后处理/抖音无直播间/MP4 校验发布等回归锁；2026-12-26 整改后 `run_gates.py` 12 条 `--check` 全绿、全量 `pytest` 6670 passed / 16 skipped（仅既有 `tests/test_ci_retry_action.py` 8 条本机无 WSL bash 失败）；2027-01-01 阶段 ruff/ty/mypy、basedpyright 0/0/0、`check_coverage.py` 68 模块全达标（新模块 93.9%、总 85.09%），全量 pytest 6697 passed / 16 skipped / 13 failed（13 条为洁净 HEAD 可复现的既有失败）。
- 真机 / 端到端：虎牙 `https://www.huya.com/660000` 弹幕 WSS 收到 `online` 帧、公网 HLS `https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8` 校验通过、抖音 `https://live.douyin.com/745964462470` 解析与弹幕握手成功；2027-01-01 快手源站 CDN 探测需 POSIX 环境与开播态、抖音「暂无直播间」长复检与 MP4 发布链需真实房间，本机未执行，交回用户在对应环境验证。

### v4.8.0 (2026-11-07 ~ 2026-12-06) — PyO3 热点迁移 Phase 1（Rust 扩展 src._dlr_core + maturin 构建后端，六函数下沉，最高 8.52x）/ 质量门禁工具链切换为 Ruff 0.17.6 + ty 1.2.0（CI 的 ty 门禁归位 typecheck）/ NO_PROXY 崩溃双层加固（启动期环境归一化 + httpx 构造点显式代理解析）/ 运行时兼容范围扩到 Python 3.15 与 Node.js 26.14.0 / 无节配置备份不再落成 0 字节 / 侧栏偏好下拉滚轮误切修复 / i18n 四语目录 1206 → 913 键 / 平台数表述统一为 51 与元数据同源对账

> 本版本（v4.8.0，2026-11-07 ~ 12-06）是一次「热点下沉 + 工具链换代」周期：① **Rust 加速落地**——新增 PyO3 扩展 `src._dlr_core`（abi3-py314 单产物覆盖 3.14/3.15）与 maturin 构建后端，六函数下沉、扩展缺失时降级纯 Python 且调用点零改动，差分 1006 用例锁语义，性能基线全部不劣化（最高 8.52x）；② **质量门禁工具链换代**——black / isort 由 Ruff 0.17.6 接管（格式 + 导入序 + E9/F821/F811/I），新增 ty 1.2.0 类型门禁，CI 的 `ty check` 从只装 ruff 的 static 归位到装齐依赖的 typecheck；③ **NO_PROXY 崩溃双层加固**——启动期进程环境归一化 + 全部 httpx 构造点 `trust_env=False` 显式环境代理解析；④ **兼容范围与文档同源**——运行时声明扩到 Python 3.15 / Node.js 26.14.0，平台数统一为 51，i18n 四语目录与元数据完成对账；⑤ **缺陷收口**——无节配置备份不再落成 0 字节、侧栏偏好下拉滚轮不再误切、CI 的 ty 假红根治。**存在行为变化与依赖面变更（开发工具链、构建后端、代理环境变量口径）**，见下方专节。详细根因与验证见 [CODE_WIKI.md](CODE_WIKI.md)。

**✨ 新增功能 / 改进**
- **PyO3 热点迁移 Phase 1**：新增 `rust/` crate（abi3-py314 单产物覆盖 3.14/3.15，`rust-toolchain.toml` 钉 1.100.1）与 `src/_dlr_core.pyi` 类型存根；六函数（URL 匹配 / 归一化）下沉，crate 内置 urlsplit 3.14 复刻子集（括号失配、IPv4 入括号、IPvFuture、NFKC 注入等非法形态在构造期报错）与 rstr 字符类翻译器；Python 侧派发头在 `_dlr_core_mod` 缺失时走纯 Python 原体，调用点零改动。
- **构建与打包链同步接入扩展**：`[build-system]` 切 maturin 并以 `[tool.maturin]` 对账原 setuptools 发行面（基线 wheel 80 项零缺失，唯一新增 `src/_dlr_core.pyd`）；CI 新增 `rust-ext` job（强制编译扩展后跑差分与 `cargo test`，纳入 ci-summary）；Dockerfile 构建段 rustup 引导 + pip wheel + `.so` 提取、运行段并入 `/app/src`；`build_exe.py` 的 `hidden_common` 显式收 `src._dlr_core`。
- **运行时兼容范围扩到 Python 3.15 / Node.js 26.14.0**：声明、CI 双矩阵、Docker 双构建参数与回归锁同时覆盖新旧两端。
- **类型检查门禁换代**：Ruff 0.17.6 接管原 black / isort（`ruff format` + `ruff check --select E9,F821,F811,I`），新增 ty 1.2.0 逐行带理由抑制的类型门禁（`[tool.ty.environment]` 钉 python 3.14 / win32，扫描面与 mypy 同源排除）；`.pre-commit-config.yaml` 与 `ci.yml` 常量同批切换，Pytype 因上游拒绝 Python >3.12 仅备案、不进可执行门禁。

**🐛 修复的问题**
- **httpx 0.28.1 NO_PROXY 方括号 IPv6 崩溃（测试侧）**：`urllib.getproxies()` 把 `NO_PROXY` 中的 `[::1]` 原样交给 httpx，落成非法 bypass 挂载键 `all://*[::1]`，凡 `trust_env=True` 且 `proxy=None` 的客户端构造即抛 `InvalidURL`；`tests/conftest.py` 新增 `normalize_no_proxy_value` 并在 `pytest_configure` 收集前归一化 `NO_PROXY` / `no_proxy` 两名，41 条宿主环境既有失败转绿。
- **同一崩溃的生产侧双层加固**：新增 `src/proxy.py` 归一化单一事实源（`main.py` 模块级调用覆盖 CLI / Web / 录制子进程，GUI 由 `src/gui_qt/app.py::main` 自调），6 个 httpx 构造点统一 `trust_env=False` + 显式环境代理解析；逐跳钩子改拿有效代理，保住「是否经代理」的 SSRF 判定口径。真网验证 `pypi.org` 200 / HTTP/2、公共测试流经 `select_source_url` 探针原样返回。
- **无节配置文件的备份不再落成 0 字节**：`ConfigParser.read_string` 对「全文件只有注释 / 空行」不报错且节数为 0，`_redact_ini_secrets` 按节通道输出空串 → `backup_file` 落 0 字节副本（主播全注释暂停后 6 份备份全空，从备份恢复即丢整份 URL 列表）；解析成功但节数为 0 时退回逐行通道，70B/2 行恢复为原行结构，新增 2 条回归锁（函数级 + 端到端非 0 字节）。
- **侧栏偏好下拉的滚轮误切**：`ArrowComboBox` 的 `WheelFocus` 使滚动侧栏时鼠标划过就改掉界面主题 / 缩放 / 语言 / 字体；改 `StrongFocus` 并新增 `wheelEvent`——未聚焦时 `event.ignore()` 把事件交还外层滚动区，聚焦后保留原生切换，四条判据锁「选中后才切换」。
- **CI 的 ty 门禁假红根治**：`static` job 只装 ruff / ty，321 条诊断中 303 条为 `import-not-found`、其余多为缺 pytest / PySide6 的连锁，仅 2 条 `winreg` 属真平台差异；`ty check` 移入装齐 requirements + pytest 的 `typecheck`（`static` 更名并只装 ruff），回归锁改双向并变异验证×2。

**⚠️ 破坏性变更 / 行为变化**
- **开发工具链替换（black / isort → Ruff + ty）**：本地格式化 / 导入序 / 类型检查命令随之更换，`[tool.black]` / `[tool.isort]` 两整段删除、排除清单并入 `[tool.ruff].extend-exclude`；运行时依赖与使用方 API 零变化。
- **构建后端由 setuptools 切至 maturin**：`[build-system] requires` 改为 `maturin>=1.9,<2`，原 `setuptools>=84.1.0` 加固下限转历史注（防误回退）；打包产物按基线 wheel 清单逐项对账无缺失。
- **代理与环境变量口径收紧（已登记取舍）**：`SSL_CERT_FILE` / `SSL_CERT_DIR` / `.netrc` 不再被隐式读取（产品 SSL 控制面是 config.ini）；`NO_PROXY` bypass 不再由 httpx 应用于经代理请求（内网目标由 SSRF 守卫前置拦截）；http / https 分设代理收敛为单代理；回滚方式为 revert 对应变更集。
- **侧栏偏好下拉的滚轮语义收紧**：未聚焦时滚轮不再切换选项，而是继续滚动外层侧栏（点击 / Tab 聚焦后行为不变）。

**📦 依赖变更**
- **开发依赖两删两增**：`[project.optional-dependencies].dev` 删 `black>=23.0.0`、`isort>=5.12.0`，增 `ruff>=0.17.6`、`ty>=1.2.0`（其余 5 条不变）；`uv.lock` 随之重算（ruff / ty 入锁，black / isort 出锁），egg-info 的 `[dev]` 节与源清单同步重生。
- **构建依赖**：`[build-system]` 由 setuptools 改为 maturin；Rust crate 侧依赖 `unicode-normalization`，不进 `requirements.txt`。
- **运行时依赖清单零改动**：仍 18 条、包名集合不变，CI 条数断言不受影响。

**🛠️ 仓库维护与文档**
- **平台数表述统一为 51**：pyproject description、AGENTS.md、Dockerfile LABEL 与 CODE_WIKI 双语共 10 处描述性文案由「60+」改为 51，egg-info 重生并同步内嵌 README 正文。
- **i18n 四语目录全量对账**：四文件原键集 1206 条逐项相等，经三道甄别后保留 62、移除 294（tkinter 退役后的 Tk 形态词条、消息模板化后的旧裸碎片与前端自管重复键），替换 1 条源文变更的构建串（补 `{lite_zip_name}` / `{full_zip_name}` 占位符），终态 913 键、`zh_CN.mo` 重编并验证 gettext 加载。
- **元数据同源对账**：以 `pyproject.toml` 为唯一事实源核对 19 个目标文件零漂移，另修 6 处获批更正（ci.yml 两处 FastAPI 旧称更正为 Starlette、`build_exe.py` 两处 `web_host` 默认值注释、CODE_WIKI 双语归档索引补记 v4.6.0 迁入）。
- **Skill 与归档卷同步**：`comment-refactor-at-scale` 的 description 由 1314 压缩至 1000 字符（1024 限额内），Skill 恢复可用清单；新增 PyO3 Phase 1 行为契约规格 `docs/rust-acceleration/spec-phase1-url-matching.md`，双语归档卷与目录树补 `rust/` 条目及本轮更新日志索引。

**🧪 测试与验证**
- **差分与变异**：`tests/test_differential_rust_core.py` 差分 1006 用例全绿（共享 URL 语料含 urlsplit 3.14 实测角例），变异×2 与效应精确吻合（标签边界 → 4 failed、端口越界 → 2 failed），`cargo test` 5/5。
- **性能基线（2026-11-29 本机同轮 timeit，µs/次）**：`is_recordable_url` 3.01 → 0.35（8.52x）、`contains_url` 2.99x、`get_quality_code` 2.17x、`clean_name` 2.02x、`stream_path_suffix` 1.57x、`host_in_platform_list` 1.46x、`host_matches_labels` 1.03x，全部不劣化。
- **门禁读数**：`run_gates.py` 由 10/10 升至 11/11 全绿；全量 pytest 4847 passed / 16 skipped / 0 警告（宿主 `NO_PROXY` 原样，2026-11-07）与 5859 passed / 16 skipped（2026-12-02，仅 `tests/test_ci_retry_action.py` 8 条宿主环境失败）；覆盖率 84.63% → 快照 84.69%（67 模块全达标）；mypy 双平台 247 文件零问题、basedpyright 0/0/0、`ty check` All checks passed。
- **真机 / 端到端**：真网增量覆盖客户端构造、代理解析与选源探针（`pypi.org` 200 / HTTP/2、公共 HLS 测试流 PASS）；GUI Qt 两个测试文件 65 passed；本轮不改 ffmpeg 参数与平台解析，直播间 ffmpeg 拉流录制无增量项。

### 更早的更新日志（已归档）

历史发布说明已逐字迁出至 [release-notes-history-zh.md](docs/changelog/release-notes-history-zh.md)

## 💬 有问题或者需求可以向我提 Issue，欢迎 Star 与 Fork

[![Star History Chart](https://api.star-history.com/svg?repos=y123ao6/DouyinLiveRecorder&type=Timeline)](https://star-history.com/#y123ao6/DouyinLiveRecorder&Timeline)
