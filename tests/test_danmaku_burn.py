# src/danmaku_burn.py 烧录执行层单测（上游 feature/douyin-danmaku 烧录函数移植的回归锁）。
# 全部离线：ffprobe/ffmpeg 用 subprocess 替身（SimpleNamespace 浅拷贝 stdlib，只换模块全局
# 引用、不污染 stdlib 本体——理由见 .agents/skills/dlr-dev-playbook testing-conventions §4），
# 真正的 ffmpeg 烧录路径不在单测面（未验证项：真机端到端烧录画质与时间轴，见交付说明）。
# 覆盖：ASS 时间戳解析往返 / Dialogue 计数 / 分段切片平移与丢弃 / ffprobe 输出解析 /
# 分辨率重排的降级路径 / jsonl→ASS 渲染入口 / BurnOptions 默认值。

import subprocess
import types
from pathlib import Path
from typing import Any

import pytest

from src.danmaku_burn import (
    BurnOptions,
    _format_ass_time,
    _parse_ass_time,
    ass_matching_video,
    has_ass_events,
    probe_video_info,
    probe_video_size,
    render_ass_for_burn,
    slice_ass_for_segment,
)

# ASS 头部模板（切片函数要求 Dialogue 行前有合法结构即可，本仓渲染层的头部形态）
_ASS_HEADER = (
    "[Script Info]\n"
    "ScriptType: v4.00+\n"
    "PlayResX: 1920\n"
    "PlayResY: 1080\n"
    "\n"
    "[V4+ Styles]\n"
    "[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
)


def _make_ffprobe_shim(stdout: bytes) -> types.SimpleNamespace:
    # 浅拷贝 stdlib 全部属性（STARTUPINFO/CalledProcessError 等保持真实），仅覆盖 check_output
    shim = types.SimpleNamespace(**vars(subprocess))

    def _fake_check_output(*args: Any, **kwargs: Any) -> bytes:
        return stdout

    shim.check_output = _fake_check_output
    return shim


def test_ass_time_roundtrip() -> None:
    # 解析/格式化往返：切片函数按「解析 → 平移 → 再格式化」改时间轴，往返必须一致
    seconds = 2 * 3600 + 60 * 3 + 7.25
    assert _parse_ass_time(_format_ass_time(seconds)) == seconds
    # 非法形态返回 0.0：切片函数对损坏行按 0 处理而不是炸掉整场
    assert _parse_ass_time("not-a-time") == 0.0
    assert _parse_ass_time("") == 0.0


def test_has_ass_events(tmp_path: Path) -> None:
    ass_path = tmp_path / "a.ass"
    ass_path.write_text(_ASS_HEADER + "Dialogue: 0,0:00:01.00,0:00:03.00,Danmaku,row0,0,0,0,,你好\n", encoding="utf-8")
    assert has_ass_events(str(ass_path)) == 1
    # 文件不存在回 0：调用方据此跳过烧录而不是抛 OSError
    assert has_ass_events(str(tmp_path / "missing.ass")) == 0


def test_slice_ass_for_segment_shift_and_clip(tmp_path: Path) -> None:
    # 整场 3 条：0-8s / 10-18s / 25-30s；第 2 段从 9s 起时长 10s
    # → 应保留 10-18s 这条且平移到 1-9s（终点被裁到段长 10s 内），其余两条丢弃
    lines = [
        "Dialogue: 0,0:00:00.00,0:00:08.00,Danmaku,row0,0,0,0,,第一条",
        "Dialogue: 0,0:00:10.00,0:00:18.00,Danmaku,row1,0,0,0,,第二条",
        "Dialogue: 0,0:00:25.00,0:00:30.00,Danmaku,row2,0,0,0,,第三条",
    ]
    src = tmp_path / "full.ass"
    src.write_text(_ASS_HEADER + "\n".join(lines) + "\n", encoding="utf-8")
    out = tmp_path / "seg.ass"
    kept = slice_ass_for_segment(str(src), 9.0, 10.0, str(out))
    assert kept == 1
    text = out.read_text(encoding="utf-8")
    assert "第二条" in text and "第一条" not in text and "第三条" not in text
    # 时间轴整体前移 9s：10s→1s、18s→9s（段长 10s 内）
    assert "0:00:01.00" in text and "0:00:09.00" in text


def test_probe_video_info_parses_start_and_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    # ffprobe 输出两行：start_time 与 duration；解析失败回 (0.0, 0.0) 不抛
    monkeypatch.setattr("src.danmaku_burn.subprocess", _make_ffprobe_shim(b"1.5\n30.25\n"))
    assert probe_video_info("x.mp4") == (1.5, 30.25)
    monkeypatch.setattr("src.danmaku_burn.subprocess", _make_ffprobe_shim(b"bad-output"))
    assert probe_video_info("x.mp4") == (0.0, 0.0)


def test_probe_video_size_parses_width_height(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.danmaku_burn.subprocess", _make_ffprobe_shim(b"1280,720\n"))
    assert probe_video_size("x.mp4") == (1280, 720)
    monkeypatch.setattr("src.danmaku_burn.subprocess", _make_ffprobe_shim(b"garbage"))
    assert probe_video_size("x.mp4") is None


def test_ass_matching_video_without_jsonl_keeps_original(tmp_path: Path) -> None:
    # 无 jsonl（或 size 探测失败）时原样返回：重排是优化不是前置条件，缺数据就沿用原字幕
    ass_path = tmp_path / "v.danmaku.ass"
    ass_path.write_text(_ASS_HEADER, encoding="utf-8")
    used, temp = ass_matching_video(str(ass_path), None, BurnOptions())
    assert used == str(ass_path) and temp is None
    used, temp = ass_matching_video(str(ass_path), (1280, 720), BurnOptions())
    assert used == str(ass_path) and temp is None


def test_ass_matching_video_rewrites_by_size(tmp_path: Path) -> None:
    # 有 jsonl 且分辨率已知：产出临时重排文件（形如 xxx.danmaku.ass.1280x720.ass），调用方负责删除
    jsonl_path = tmp_path / "v.danmaku.jsonl"
    jsonl_path.write_text('{"type": "chat", "user": "A", "content": "你好", "offset": 1.0}\n', encoding="utf-8")
    ass_path = tmp_path / "v.danmaku.ass"
    ass_path.write_text(_ASS_HEADER, encoding="utf-8")
    used, temp = ass_matching_video(str(ass_path), (1280, 720), BurnOptions())
    assert temp is not None and used == temp
    assert Path(temp).exists()
    assert "PlayResX: 1280" in Path(temp).read_text(encoding="utf-8")


def test_render_ass_for_burn_entry(tmp_path: Path) -> None:
    base = tmp_path / "video"
    # jsonl 不存在：返回 (None, 0)，调用方静默跳过（采集未落 jsonl 的正常形态）
    assert render_ass_for_burn(str(base), BurnOptions()) == (None, 0)
    (base.parent / "video.danmaku.jsonl").write_text(
        '{"type": "chat", "user": "A", "content": "你好", "offset": 0.5}\n', encoding="utf-8"
    )
    ass_path, written = render_ass_for_burn(str(base), BurnOptions())
    assert ass_path is not None and written == 1
    assert Path(str(ass_path)).exists()
    # ASS 落在 <base>.danmaku.ass（烧录链与补烧扫描都按此后缀发现文件）
    assert str(ass_path) == str(base) + ".danmaku.ass"


def test_burn_options_defaults() -> None:
    # 默认值与 config.ini 缺省一致：行数 4 / 时长 8s / 滚动 / 字号 40 / 门槛 0
    opts = BurnOptions()
    assert (opts.max_lines, opts.duration, opts.mode, opts.gift_min_diamond, opts.font_size) == (
        4,
        8.0,
        "滚动",
        0.0,
        40,
    )
    assert opts.types is None
