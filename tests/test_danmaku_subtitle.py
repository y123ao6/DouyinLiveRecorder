# src/danmaku_subtitle.py 渲染层单测（上游 feature/douyin-danmaku 渲染函数移植的回归锁）。
# 全部离线：纯函数 + tmp_path 落盘，无网络、无 ffmpeg。
# 覆盖：类型前缀 / 时间格式化（含负数与舍入边界）/ 平台字体名 / 滚动与固定两种模式的
# ASS 结构 / 类型白名单过滤 / 礼物钻石门槛 / 轨道占满丢弃 / jsonl 重排入口 / ASS 保留字符转义。

import sys
from pathlib import Path

import pytest

from src.danmaku_subtitle import (
    SUBTITLE_TYPES,
    _escape_ass_text,
    _fmt_ass_time,
    _fmt_srt_time,
    ass_font_name,
    render_ass,
    render_ass_from_jsonl,
    subtitle_text,
)


# 与 Windows 布尔形态不同：jsonl 记录直接用上游字段名（type/user/content/offset/diamond），
# 渲染层是上游移植件，测试也按上游数据形态构造，避免双份口径。
def _record(
    rtype: str = "chat", offset: float = 0.0, user: str = "用户A", content: str = "你好", diamond: float = 0.0
) -> dict:
    record: dict = {"type": rtype, "user": user, "content": content, "offset": offset}
    if diamond:
        record["diamond"] = diamond
    return record


def test_subtitle_text_prefixes() -> None:
    # 礼物/表情带专属前缀，普通评论是「用户：内容」形态；上游 stats 无发言人时只留正文
    assert subtitle_text(_record("gift", content="小心心")) == "【礼物】用户A：小心心"
    assert subtitle_text(_record("emoji", content="[微笑]")) == "【表情】用户A：[微笑]"
    assert subtitle_text(_record("chat", content="hello")) == "用户A：hello"
    assert subtitle_text(_record("stats", user="", content="1234 人在看")) == "1234 人在看"


def test_fmt_srt_time_boundaries() -> None:
    assert _fmt_srt_time(0.0) == "00:00:00,000"
    assert _fmt_srt_time(3661.5) == "01:01:01,500"
    # 负数钳到 0：切片函数对越界条目可能算出负起点
    assert _fmt_srt_time(-3.2) == "00:00:00,000"
    # 上游原样的舍入边界：毫秒进位被 %1000 截断，59.9999 落成 "59,000"（已知轻微瑕疵，
    # 移植保真不顺手改实现——误差 1 秒内对弹幕字幕无感知，改动反而偏离上游可对照性）
    assert _fmt_srt_time(59.9999) == "00:00:59,000"


def test_fmt_ass_time_boundaries() -> None:
    assert _fmt_ass_time(0.0) == "0:00:00.00"
    assert _fmt_ass_time(7325.25) == "2:02:05.25"
    assert _fmt_ass_time(-1.0) == "0:00:00.00"


def test_ass_font_name_by_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    # ASS 里写死的字体必须真实存在：Linux 镜像没有微软雅黑，写它会导致字幕整体不显示
    monkeypatch.setattr(sys, "platform", "win32")
    assert ass_font_name() == "Microsoft YaHei"
    monkeypatch.setattr(sys, "platform", "linux")
    assert ass_font_name() == "WenQuanYi Micro Hei"


def test_escape_ass_text() -> None:
    # ASS 保留字符：花括号是标签语法、反斜杠是转义符，原样写入会把整行结构搞坏
    assert _escape_ass_text("a{b}c\\d\ne") == "a(b)c\\\\d e"


def test_render_ass_scroll_basic(tmp_path: Path) -> None:
    records = [_record(offset=float(i)) for i in range(3)]
    ass_path = tmp_path / "out.ass"
    written, dropped = render_ass(
        records, str(ass_path), max_lines=4, duration=8.0, mode="scroll", playres=(1920, 1080)
    )
    assert (written, dropped) == (3, 0)
    text = ass_path.read_text(encoding="utf-8")
    # PlayRes 必须与视频分辨率一致，否则字幕被拉变形
    assert "PlayResX: 1920" in text and "PlayResY: 1080" in text
    # 滚动模式用 \an7 + \move 从右侧出发
    assert "\\an7\\move(" in text
    assert text.count("Dialogue: 0,") == 3


def test_render_ass_fixed_mode(tmp_path: Path) -> None:
    records = [_record(offset=float(i)) for i in range(2)]
    ass_path = tmp_path / "out.ass"
    written, _dropped = render_ass(records, str(ass_path), max_lines=4, duration=8.0, mode="固定", playres=(1280, 720))
    assert written == 2
    text = ass_path.read_text(encoding="utf-8")
    # 固定模式停在顶部（\an8）、不用 \move；中文「固定」与英文 fixed 都要被识别为固定
    assert "\\move" not in text
    assert ",8,0,0,36,1" in text


def test_render_ass_type_whitelist(tmp_path: Path) -> None:
    records = [_record("chat", 0.0), _record("gift", 1.0), _record("member", 2.0, content="进了")]
    ass_path = tmp_path / "out.ass"
    written, dropped = render_ass(records, str(ass_path), types=("chat",), playres=(1920, 1080))
    # 白名单外条目不进字幕：member 被过滤（上游口径：进场量大，会把评论挤掉）
    assert written == 1 and dropped == 0
    text = ass_path.read_text(encoding="utf-8")
    assert "【礼物】" not in text and "进了" not in text and "用户A：你好" in text


def test_render_ass_gift_diamond_threshold(tmp_path: Path) -> None:
    records = [
        _record("gift", 0.0, content="嘉年华", diamond=30000.0),
        _record("gift", 1.0, content="小心心", diamond=1.0),
    ]
    ass_path = tmp_path / "out.ass"
    written, dropped = render_ass(
        records, str(ass_path), playres=(1920, 1080), types=("gift",), gift_min_diamond=1000.0
    )
    # 门槛之下的小礼物被过滤且计入 filtered（dropped+filtered 返回值）
    assert written == 1 and dropped == 1
    text = ass_path.read_text(encoding="utf-8")
    assert "嘉年华" in text and "小心心" not in text


def test_render_ass_track_limit(tmp_path: Path) -> None:
    records = [_record(offset=0.0) for _ in range(5)]
    ass_path = tmp_path / "out.ass"
    written, dropped = render_ass(
        records, str(ass_path), max_lines=2, duration=10.0, mode="scroll", playres=(1920, 1080)
    )
    # 同刻 5 条但只有 2 条轨道：超出部分丢弃且必须可观测（dropped 计数）
    assert written == 2 and dropped == 3


def test_render_ass_from_jsonl(tmp_path: Path) -> None:
    jsonl_path = tmp_path / "video.danmaku.jsonl"
    lines = [
        '{"type": "chat", "user": "B", "content": "第二条", "offset": 5.0}',
        '{"type": "chat", "user": "A", "content": "第一条", "offset": 1.0}',
        '{"type": "online", "user": "", "content": "100", "offset": 2.0}',
        "不是 JSON 的行",
    ]
    jsonl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ass_path = tmp_path / "video.danmaku.ass"
    written, _dropped = render_ass_from_jsonl(str(jsonl_path), str(ass_path), playres=(1920, 1080))
    # online 在默认白名单外；坏行跳过不炸；输出按 offset 排序
    assert written == 2
    text = ass_path.read_text(encoding="utf-8")
    first = text.index("Dialogue:")
    assert "第一条" in text[first:] and text.index("第一条") < text.index("第二条")


def test_subtitle_types_default_includes_superchat() -> None:
    # 本仓体系实际会产生 superChat（B站 SC），默认白名单必须包含它；
    # gift/emoji 当前无产生点但保留键位，平台层补齐类型后无需改渲染层
    assert "superChat" in SUBTITLE_TYPES and "chat" in SUBTITLE_TYPES
