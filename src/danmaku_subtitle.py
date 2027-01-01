# -*- coding: utf-8 -*-
# 弹幕字幕渲染（jsonl -> srt/ass，独立纯函数层）
#
# 从上游 zltelaii/DouyinLiveRecorder@feature/douyin-danmaku 的 src/danmaku.py 渲染层移植
# （基点 add187f8 之后：18424df9 / bb965b8 / 59545f6 / 1ff8618 的最终形态）。上游把采集与
# 渲染写在同一文件里，本仓采集走自研 src/collector.py 体系，故只剥离渲染函数层：
# 输入是「记录列表」或 jsonl 文件，输出是字幕文件，不依赖任何网络/签名/protobuf 能力。
#
# 时间轴语义：record["offset"] 是相对本场录制开始的秒数（collector 落盘时按 monotonic
# 基准算好），ASS/SRT 直接按它排，与 ffmpeg 录制起点对齐。

import json
import os
import sys
from typing import Optional

# 参与字幕生成的消息类型（其余只进 jsonl）。
#
# 刻意排除量大的类型（上游的 member 进场/like 点赞/social 关注实测一场能占六成以上，
# 放进字幕会把真正的评论挤掉）；本仓体系暂无 emoji/member/like/social 产生点
# （src/platforms/*.py 只发 CHAT/ONLINE/SUPER_CHAT），白名单保留这些键是为平台层
# 未来补齐类型后无需改渲染层，superChat 是本仓实际会出现的类型，进默认白名单。
SUBTITLE_TYPES = ("chat", "superChat", "gift", "emoji")

# 每类消息用什么样式、前缀什么标记。礼物和表情单独一档，画面上一眼能认出来，
# 否则它们混在普通评论里看不出区别。样式键在 render_ass 的 Style 段里各有对应行，
# 白名单外的类型回退 Danmaku 普通样式。
SUBTITLE_STYLES = {"gift": "Gift", "emoji": "Emoji"}
SUBTITLE_PREFIX = {
    "gift": "【礼物】",
    "emoji": "【表情】",
    "like": "【点赞】",
    "member": "【进场】",
    "social": "【关注】",
}

SUBTITLE_FONT_SIZE = 40
_LINE_HEIGHT_RATIO = 1.45


def subtitle_text(record: dict) -> str:
    # 字幕里显示的单行文本（带类型前缀）。上游 stats 类没有发言人才走这个分支；
    # 本仓 jsonl 里暂无 stats，逻辑保留以兼容上游 jsonl 直接复用的场景。
    prefix = SUBTITLE_PREFIX.get(str(record.get("type")), "")
    body = (
        f"{record.get('user', '')}：{record.get('content', '')}"
        if record.get("type") != "stats"
        else record.get("content", "")
    )
    return prefix + body


def _fmt_srt_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    ms = int(round(seconds * 1000) % 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_ass_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    cs = int(round(seconds * 100) % 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def ass_font_name() -> str:
    # ASS 里写死的字体必须真实存在，否则 libass 渲染不出中文。
    # Docker/Linux 镜像里没有微软雅黑，直接沿用 Windows 的名字会导致字幕整体不显示；
    # 按平台挑一个确定装了的字体（Linux 镜像配套装 fonts-wqy-microhei，见 Dockerfile），
    # 镜像里另配 fontconfig 别名兜底常见中文名（docker/99-danmaku-font.conf）。
    if sys.platform.startswith("win"):
        return "Microsoft YaHei"
    return "WenQuanYi Micro Hei"


def _escape_ass_text(text: str) -> str:
    # 弹幕内容可能含有 ASS 的保留字符，原样写进去会把整行结构搞坏。
    return (text or "").replace("\\", "\\\\").replace("{", "(").replace("}", ")").replace("\n", " ")


def _ass_text_width(text: str, font_size: int = SUBTITLE_FONT_SIZE) -> float:
    # 粗略估算文本宽度：中日韩字符按一个字宽算，其余（拉丁字母、数字）按 0.55 字宽算。
    width = 0.0
    for ch in text or "":
        width += font_size if ord(ch) > 0x2E7F else font_size * 0.55
    return max(width, font_size * 2) + font_size * 0.5


def render_ass(
    records: list,
    ass_path: str,
    max_lines: int = 4,
    duration: float = 5.0,
    mode: str = "scroll",
    playres: tuple = (1920, 1080),
    font_size: int = SUBTITLE_FONT_SIZE,
    types: Optional[tuple] = None,
    gift_min_diamond: float = 0.0,
) -> tuple:
    # 把弹幕渲染成 ASS 字幕文件，返回 (写入条数, 丢弃条数)。
    # mode='scroll'：弹幕从画面右侧滚动到左侧（用 move 标签），多条在不同轨道上同时飘；
    # mode='fixed'：固定在画面顶部，每条停留 duration 秒后换下一条。
    # playres 必须与最终视频的分辨率一致：libass 按 PlayRes 与实际画面的比例缩放，
    # 宽高比对不上时字幕会被拉扁或拉长。
    max_lines = max(1, int(max_lines or 4))
    duration = float(duration or 5.0)
    width, height = int(playres[0]), int(playres[1])
    scroll = str(mode).strip().lower() not in ("fixed", "固定", "0", "false", "no")

    if scroll:
        align, margin_v = 7, 0
    else:
        align, margin_v = 8, 36
    font = ass_font_name()
    gift_size = int(font_size * 1.15)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 2\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # 常规弹幕：白字黑描边
        f"Style: Danmaku,{font},{font_size},&H00FFFFFF,&H00000000,&H80000000,"
        f"0,0,1,2,0,{align},0,0,{margin_v},1\n"
        # 礼物：金色加粗、描边更粗
        f"Style: Gift,{font},{gift_size},&H0000D7FF,&H00101010,&H80300000,"
        f"-1,0,1,3,1,{align},0,0,{margin_v},1\n"
        # 表情（抖音小红心/微笑这类动态表情的名字）：浅黄
        f"Style: Emoji,{font},{font_size},&H00A0F0FF,&H00101010,&H80000000,"
        f"0,0,1,2,0,{align},0,0,{margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    line_height = int(font_size * _LINE_HEIGHT_RATIO)
    top_margin = max(12, int(height * 0.03))
    events = []
    tracks: list[float] = []  # 每条轨道当前的占用结束时间
    dropped = 0

    allowed = None
    if types:
        allowed = {str(t).strip().lower() for t in types if str(t).strip()}
    min_diamond = float(gift_min_diamond or 0)
    filtered = 0

    for r in records:
        rtype = str(r.get("type") or "chat").lower()
        if allowed is not None and rtype not in allowed:
            continue
        if rtype == "gift" and min_diamond > 0:
            try:
                diamond = float(r.get("diamond", 0) or 0)
            except TypeError, ValueError:
                diamond = 0.0
            if diamond < min_diamond:
                filtered += 1
                continue
        start = float(r.get("offset", 0) or 0)
        style_name = SUBTITLE_STYLES.get(rtype, "Danmaku")
        text = _escape_ass_text(subtitle_text(r))
        if not text.strip():
            continue
        slot = None
        for i, busy_until in enumerate(tracks):
            if busy_until <= start:
                slot = i
                break
        if slot is None:
            if len(tracks) < max_lines:
                tracks.append(0.0)
                slot = len(tracks) - 1
            else:
                dropped += 1
                continue
        end = start + duration
        prefix = ""
        if scroll:
            text_width = _ass_text_width(text, font_size)
            # 同轨道的两条不能追尾：前一条得先把尾部挪进画面，后一条才能出发，
            # 所需时间占整趟行程的比例正好是「宽度 / 行程总长」
            tracks[slot] = start + duration * text_width / (width + text_width) + 0.25
            y = top_margin + slot * line_height
            prefix = "{\\an7\\move(" + f"{width},{y},{-int(text_width)},{y}" + ")}"
        else:
            tracks[slot] = end
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(start)},{_fmt_ass_time(end)},{style_name},row{slot},0,0,0,,{prefix}{text}"
        )

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")
    return len(events), dropped + filtered


def render_ass_from_jsonl(
    jsonl_path: str,
    ass_path: str,
    max_lines: int = 4,
    duration: float = 5.0,
    mode: str = "scroll",
    playres: tuple = (1920, 1080),
    types: Optional[tuple] = None,
    gift_min_diamond: float = 0.0,
    font_size: int = SUBTITLE_FONT_SIZE,
) -> tuple:
    # 按指定分辨率从 jsonl 重新渲染 ASS。
    # 录像分辨率不一定是 1080p（抖音竖屏直播很常见），对着不分大小的画面直接套
    # 固定分辨率的 ASS 会让字幕拉变形，所以烧录前按实际宽高重渲一遍。
    allowed = tuple(types) if types else SUBTITLE_TYPES
    records = []
    if os.path.exists(jsonl_path):
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except Exception:
                    continue
                if record.get("type") in allowed:
                    records.append(record)
    records.sort(key=lambda r: r.get("offset", 0))
    return render_ass(
        records,
        ass_path,
        max_lines,
        duration,
        mode,
        playres,
        font_size=font_size,
        types=allowed,
        gift_min_diamond=gift_min_diamond,
    )
