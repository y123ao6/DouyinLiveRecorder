# -*- coding: utf-8 -*-
# 弹幕烧录执行层：ffprobe 探测 / ASS 切片 / ffmpeg 烧录 / 分段偏移 / 启动补烧
#
# 从上游 zltelaii/DouyinLiveRecorder@feature/douyin-danmaku 的 main.py 烧录函数族移植
# （基点 add187f8 之后：18424df9 / 9e7cfff / 074a501 / bb965b8 / 59545f6 / e31ccef /
# 1ff8618 的最终形态）。上游把这些函数写在 main.py 里、配置取模块全局；本仓采集走自研
# src/collector.py 体系，故此处全部参数化（BurnOptions），不 import main——可测性优先，
# 配置全局由 main.py 在挂接点读好后传入。
#
# 烧录时间轴约定：jsonl 的 offset 以 collector.start() 时刻为 0 点（≈ffmpeg 录像起点），
# ASS 按 offset 排列，与视频起点天然对齐；分段录像的分片时间戳不从 0 开始时由
# probe_video_info 探出并平移（-itsoffset），见 burn_danmaku_into_video。

import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import i18n
from src.danmaku_subtitle import render_ass_from_jsonl
from src.logger import logger
from src.utils import get_file_paths


def _video_postprocess() -> tuple:
    # 延迟导入是硬约束：src/video_postprocess 顶层 import main（运行时读 os_type/color_obj 等
    # 录制全局），而 main 顶层 import 本模块——from-import 提到顶层会在 main 初始化到一半时
    # 反向触发 video_postprocess 的再导入（partially initialized），直接 ImportError。
    # 且**必须先 import main 再 from-import video_postprocess**：直接初始化 video_postprocess
    # 会让它在其 import main 期间被 main 的后续导入链（notify → from-import 符号）命中半初始化
    # 状态而炸；先让 main 完整初始化（其内部会以安全顺序把 video_postprocess 带起来）再取符号。
    # 与 tests/test_video_postprocess.py 顶部「先 import main」同一约定。
    import main
    from src.video_postprocess import converts_mp4, get_startup_info

    return converts_mp4, get_startup_info


# ASS 时间戳 H:MM:SS.cc（切片函数按它解析再平移）
_ASS_TIME_RE = re.compile(r"^(\d+):(\d{2}):(\d{2})\.(\d{2})$")


# 烧录参数包：来自 config.ini 的显示面配置（行数/时长/显示方式/类型白名单/礼物门槛/字号）
# 与平台形态（os_type 传 get_startup_info）。可变默认一律不设，全部显式传入。
@dataclass
class BurnOptions:
    max_lines: int = 4
    duration: float = 8.0
    mode: str = "滚动"
    types: Optional[tuple] = None
    gift_min_diamond: float = 0.0
    font_size: int = 40
    os_type: str = "nt"


def _parse_ass_time(value: str) -> float:
    # ASS 时间戳 H:MM:SS.cc -> 秒
    m = _ASS_TIME_RE.match(value.strip())
    if not m:
        return 0.0
    h, minute, second, frac = m.groups()
    return int(h) * 3600 + int(minute) * 60 + int(second) + float(f"0.{frac}")


def _format_ass_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    cs = int(round(seconds * 100) % 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def probe_video_info(video_path: str) -> tuple:
    # 探测视频起始时间戳与时长，失败返回 (0.0, 0.0)。
    # 分段录制的片段时间戳未必从 0 开始（取决于 muxer 有没有重置），
    # 烧录前要靠它决定要不要平移时间轴。
    _converts_mp4, _get_startup_info = _video_postprocess()
    try:
        output = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=start_time,duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                video_path,
            ],
            stderr=subprocess.STDOUT,
            startupinfo=_get_startup_info("nt"),
        )
        values = output.decode("utf-8", errors="ignore").split()
        if len(values) >= 2:
            return float(values[0]), float(values[1])
    except Exception:
        pass
    return 0.0, 0.0


def has_ass_events(ass_path: str) -> int:
    # 统计 ASS 里的字幕条数，用于判断这次到底有没有抓到可烧的弹幕
    try:
        with open(ass_path, encoding="utf-8") as f:
            return sum(1 for line in f if line.startswith("Dialogue:"))
    except OSError:
        return 0


def slice_ass_for_segment(ass_path: str, start_sec: float, duration_sec: float, out_path: str) -> int:
    # 从整场 ASS 裁出「某一段」的字幕。
    # 分段录制时每个片段是独立文件，而弹幕 ASS 只有一份且按整场时间轴排列，
    # 所以要把时间轴整体前移该段的起始位置，并丢掉落在这一段之外的条目。
    # 返回保留下来的条数。
    try:
        with open(ass_path, encoding="utf-8") as f:
            raw = f.read().splitlines()
    except OSError:
        return 0

    lines = []
    for line in raw:
        if line.startswith("Dialogue:"):
            # Text 是最后一个字段且允许内含逗号，所以只切前 9 个逗号
            parts = line.split(",", 9)
            if len(parts) < 10:
                continue
            start = _parse_ass_time(parts[1]) - start_sec
            end = _parse_ass_time(parts[2]) - start_sec
            if end <= 0 or start >= duration_sec or end <= start:
                continue
            parts[1] = _format_ass_time(max(0.0, start))
            parts[2] = _format_ass_time(min(end, duration_sec))
            lines.append(",".join(parts))
        else:
            lines.append(line)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return sum(1 for line in lines if line.startswith("Dialogue:"))


def probe_video_size(video_path: str) -> Optional[tuple]:
    # 取视频画面的宽高。ASS 的 PlayRes 必须与之一致，否则字幕会被拉伸变形。
    _converts_mp4, _get_startup_info = _video_postprocess()
    try:
        output = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0",
                video_path,
            ],
            stderr=subprocess.STDOUT,
            startupinfo=_get_startup_info("nt"),
        )
        parts = output.decode("utf-8", errors="ignore").strip().split(",")
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    except Exception:
        pass
    return None


def ass_matching_video(ass_path: str, size: Optional[tuple], options: BurnOptions) -> tuple:
    # 按视频分辨率重新渲染一份 ASS，返回 (实际要用的 ass 路径, 需要调用方删除的临时文件)。
    # 弹幕 ASS 是在录制结束时生成的，那一刻还看不到成品视频的分辨率，只能先按 1080p 排；
    # 而抖音有不少竖屏直播（720x1280），直接套上去字幕会被压扁。这里拿 jsonl 里的原始
    # 记录按真实宽高重排一遍，row 轨道和时间戳都不变。
    if not size:
        return ass_path, None
    jsonl_path = None
    if ass_path.endswith(".danmaku.ass"):
        jsonl_path = ass_path[: -len(".danmaku.ass")] + ".danmaku.jsonl"
    if not jsonl_path or not os.path.exists(jsonl_path):
        return ass_path, None
    playres = (int(size[0]), int(size[1]))
    temp_path = f"{ass_path}.{playres[0]}x{playres[1]}.ass"
    try:
        written, _dropped = render_ass_from_jsonl(
            jsonl_path,
            temp_path,
            options.max_lines,
            options.duration,
            options.mode,
            playres,
            types=options.types,
            gift_min_diamond=options.gift_min_diamond,
            font_size=options.font_size,
        )
        if written:
            return temp_path, temp_path
    except Exception as e:
        logger.warning(i18n.tr("按 {w}x{h} 重排弹幕失败，沿用原字幕: {e}", w=playres[0], h=playres[1], e=e))
    return ass_path, None


def render_ass_for_burn(base_path: str, options: BurnOptions) -> tuple:
    # 从 <base>.danmaku.jsonl 渲染 <base>.danmaku.ass（默认 1080p PlayRes，分辨率未知时
    # 先按它排，烧录前 ass_matching_video 会按真实宽高重排）。返回 (ass_path, 写入条数)：
    # jsonl 不存在 / 一条可渲染记录都没有时返回 (None, 0)，调用方据此跳过烧录。
    jsonl_path = base_path + ".danmaku.jsonl"
    ass_path = base_path + ".danmaku.ass"
    if not os.path.exists(jsonl_path):
        return None, 0
    try:
        written, _dropped = render_ass_from_jsonl(
            jsonl_path,
            ass_path,
            options.max_lines,
            options.duration,
            options.mode,
            (1920, 1080),
            types=options.types,
            gift_min_diamond=options.gift_min_diamond,
            font_size=options.font_size,
        )
    except Exception as e:
        logger.error(i18n.tr("弹幕 ASS 渲染失败: {e}", e=e))
        return None, 0
    if not written:
        return None, 0
    return ass_path, written


def burn_danmaku_into_video(video_path: str, ass_path: str, options: BurnOptions, video_start: float = 0.0) -> None:
    # 把弹幕 ASS 字幕烧进视频画面。
    # 输出到独立的「原名_弹幕.mp4」，**原文件保留**：烧录是整段重编码，
    # 耗时和体积都不小，失败或被中断时不该连原始素材一起损失。
    if not (os.path.exists(video_path) and os.path.exists(ass_path)):
        return
    try:
        if os.path.getsize(video_path) == 0 or os.path.getsize(ass_path) == 0:
            return
    except OSError:
        return

    if has_ass_events(ass_path) == 0:
        logger.warning(i18n.tr("本次没有抓到任何弹幕，跳过烧录: {ass_path}", ass_path=os.path.basename(ass_path)))
        return

    video_path = os.path.abspath(video_path)
    base, ext = video_path.rsplit(".", maxsplit=1)
    out_path = f"{base}_弹幕.{ext}"

    # 幂等：产物已存在（上次烧过）就不重烧。启动补烧扫描靠它避免重复劳动。
    try:
        if os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            logger.info(i18n.tr("弹幕烧录产物已存在，跳过: {out_path}", out_path=os.path.basename(out_path)))
            return
    except OSError:
        pass

    # ass 滤镜参数里的 Windows 盘符冒号极难转义（实测 `C\:` 会把参数撕碎报
    # "No option name"，引号包裹、双反斜杠也各有兼容性坑），而弹幕文件和视频
    # 本来就在同一目录——直接把工作目录切过去用纯文件名引用，彻底绕开这个坑。
    work_dir = os.path.dirname(ass_path)
    ass_name = os.path.basename(ass_path)

    try:
        logger.info(i18n.tr("正在把弹幕烧进画面 -> {out_path}", out_path=os.path.basename(out_path)))
        ffmpeg_command = ["ffmpeg", "-y"]
        # 片段时间戳不是从 0 开始时，先把它们拉回原点，字幕时间轴才对得上
        if video_start > 0.5:
            ffmpeg_command += ["-itsoffset", f"-{video_start:.3f}"]
        ffmpeg_command += [
            "-i",
            video_path,
            "-vf",
            f"ass={ass_name}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-f",
            ext,
            out_path,
        ]
        _converts_mp4, _get_startup_info = _video_postprocess()
        subprocess.check_output(
            ffmpeg_command,
            stderr=subprocess.STDOUT,
            startupinfo=_get_startup_info(options.os_type),
            cwd=work_dir,
        )
        logger.info(i18n.tr("弹幕已烧录: {out_path}", out_path=out_path))
    except subprocess.CalledProcessError as e:
        output = getattr(e, "output", b"") or b""
        tail = output.decode("utf-8", errors="ignore")[-400:]
        logger.error(i18n.tr("弹幕烧录失败: {e}\nffmpeg 输出尾部:\n{tail}", e=e, tail=tail))
    except Exception as e:
        logger.error(i18n.tr("弹幕烧录出现未知错误: {e}", e=e))


def _convert_then_burn(save_file_path: str, is_original_delete: bool, ass_path: str, options: BurnOptions) -> None:
    # TS 整文件形态的串行后处理：先转码成 mp4 再烧弹幕（烧录输入必须是转码产物，两者不能并行）。
    # 对应上游 post_process_video 的「单文件无分段」路径；分段形态见 post_process_segments。
    _converts_mp4, _get_startup_info = _video_postprocess()
    _converts_mp4(save_file_path, is_original_delete)
    final_path = save_file_path.rsplit(".", maxsplit=1)[0] + ".mp4"
    if not os.path.exists(final_path) or os.path.getsize(final_path) == 0:
        return
    start_time, _duration = probe_video_info(final_path)
    used_ass, temp_ass = ass_matching_video(ass_path, probe_video_size(final_path), options)
    try:
        burn_danmaku_into_video(final_path, used_ass, options, video_start=start_time)
    finally:
        if temp_ass:
            try:
                os.remove(temp_ass)
            except OSError:
                pass


def post_process_segments(
    segment_template_path: str,
    is_original_delete: bool,
    ass_path: str,
    options: BurnOptions,
    need_convert: bool = True,
) -> None:
    # 分段录制下的后半程：逐个片段处理 + 烧录各自区间的弹幕。
    #
    # need_convert 为真时先转码成 mp4 再烧（保存格式是 TS 的情况）；为假时片段
    # 本身就是成品（保存格式 mp4/flv/mkv），跳过转码直接烧。
    #
    # 必须串行处理：每一段的字幕起点来自它前面所有段的**实际时长累加**
    # （ffmpeg 按关键帧切段，边界不严格等于配置的分段秒数），并行就算不出这个偏移。
    # 因此 TS 场景不能复用 main._submit_postprocess 的「每段独立并行转码」形态——
    # 并行转码的完成顺序不定，偏移累加会乱序（上游实测结论，非本仓推测）。
    directory = os.path.dirname(segment_template_path)
    prefix = os.path.basename(segment_template_path).rsplit("_", maxsplit=1)[0]
    video_exts = (".ts", ".flv", ".mkv", ".mp4")
    danmaku_exts = (".danmaku.ass", ".danmaku.srt", ".danmaku.jsonl")

    # 枚举走 os.walk（utils.get_file_paths），不用 glob：主播名含 `[` 时 glob 会把它当
    # 字符类恒返回空（本仓 _segment_files 注释同款坑），walk 天然无此问题。
    candidates = []
    for path in get_file_paths(directory):
        name = os.path.basename(path)
        if prefix not in name or "_弹幕" in name:
            continue
        if name.endswith(danmaku_exts):
            continue
        if os.path.splitext(name)[1].lower() not in video_exts:
            continue
        candidates.append(path)
    candidates.sort()

    if not candidates:
        logger.warning(i18n.tr("没有找到待处理的分段视频: {directory}", directory=directory))
        return

    sized_ass = ass_path
    temp_ass = None
    try:
        offset = 0.0
        for index, path in enumerate(candidates, start=1):
            if need_convert:
                _converts_mp4, _get_startup_info = _video_postprocess()
                _converts_mp4(path, is_original_delete)
                final_path = path.rsplit(".", maxsplit=1)[0] + ".mp4"
            else:
                final_path = path
            if not os.path.exists(final_path) or os.path.getsize(final_path) == 0:
                continue
            start_time, duration = probe_video_info(final_path)
            if duration <= 0:
                duration = 0.0
            # 已有烧录产物的段直接跳过（启动补烧场景），但时长偏移必须照常累加
            burned_path = f"{os.path.splitext(final_path)[0]}_弹幕.mp4"
            if os.path.exists(burned_path) and os.path.getsize(burned_path) > 0:
                logger.info(i18n.tr("第 {index}/{total} 段已有烧录产物，跳过", index=index, total=len(candidates)))
                offset += duration
                continue
            if sized_ass == ass_path:
                # 各段分辨率一致，重排一次就够了
                sized_ass, temp_ass = ass_matching_video(ass_path, probe_video_size(final_path), options)
            seg_ass = f"{os.path.splitext(final_path)[0]}.seg{index:03d}.ass"
            kept = slice_ass_for_segment(sized_ass, offset, duration, seg_ass)
            logger.info(
                i18n.tr(
                    "第 {index}/{total} 段：命中 {kept} 条弹幕，准备烧录", index=index, total=len(candidates), kept=kept
                )
            )
            try:
                burn_danmaku_into_video(final_path, seg_ass, options, video_start=start_time)
            finally:
                try:
                    os.remove(seg_ass)
                except OSError:
                    pass
            offset += duration
    finally:
        if temp_ass:
            try:
                os.remove(temp_ass)
            except OSError:
                pass


def scan_and_reburn_missed(download_root: str, options: BurnOptions, should_abort: Callable[[], bool]) -> None:
    # 启动时扫描历史录制目录，把「字幕已生成但没有烧录产物」的场次补烧。
    #
    # 录制结束后的烧录是重活（每段一次完整重编码），中途重启容器/断电/崩溃都会
    # 把它打断，留下的场次字幕齐全却没有 _弹幕.mp4。判断依据很稳：
    # ASS 只在录制结束后才生成，它存在就代表该场已经结束，不会和正在录的场次撞车；
    # 再配合 burn_danmaku_into_video 的幂等跳过，重复执行也安全。
    # should_abort 由调用方传入（main 的 exit_recording 全局），避免本模块 import main。
    if not download_root or not os.path.isdir(download_root):
        return
    # 稍等再扫：给启动期的录制拉起留点余量，也避免和刚结束场次的正常烧录抢跑
    time.sleep(60)
    if should_abort():
        return
    now = time.time()
    for dirpath, _dirnames, filenames in os.walk(download_root):
        for name in filenames:
            if not name.endswith(".danmaku.ass") or ".danmaku.ass." in name:
                continue  # 跳过按分辨率重排的临时 ass（形如 xxx.danmaku.ass.1280x720.ass）
            ass_path = os.path.join(dirpath, name)
            try:
                if now - os.path.getmtime(ass_path) < 600:
                    continue  # 刚生成的，正常流程马上会自己烧
            except OSError:
                continue
            prefix_path = ass_path[: -len(".danmaku.ass")]
            if not os.path.exists(prefix_path + ".danmaku.jsonl"):
                continue
            base_name = os.path.basename(prefix_path)
            segments = sorted(
                p
                for p in get_file_paths(dirpath)
                if os.path.basename(p).startswith(base_name + "_")
                and "_弹幕" not in os.path.basename(p)
                and ".seg" not in os.path.basename(p)
                and os.path.splitext(p)[1].lower() == ".mp4"
            )
            logger.info(i18n.tr("发现未烧录的历史录制，开始补烧: {ass_path}", ass_path=ass_path))
            try:
                if segments:
                    # post_process_segments 从传入路径提取前缀，所以要带段号传第一个分段
                    post_process_segments(segments[0], False, ass_path, options, need_convert=False)
                else:
                    single = prefix_path + ".mp4"
                    if os.path.exists(single):
                        sized_ass, temp_ass = ass_matching_video(ass_path, probe_video_size(single), options)
                        try:
                            burn_danmaku_into_video(single, sized_ass, options)
                        finally:
                            if temp_ass:
                                try:
                                    os.remove(temp_ass)
                                except OSError:
                                    pass
            except Exception as e:
                logger.error(i18n.tr("补烧 {ass_path} 失败: {e}", ass_path=ass_path, e=e))


def start_reburn_scan(download_root: str, options: BurnOptions, should_abort: Callable[[], bool]) -> None:
    # 补烧扫描放后台线程：中断过的场次（重启/断电）在下次启动时自动续上。
    # 独立 daemon 线程而非 _submit_postprocess 的转码池——补烧一场可达数十分钟，
    # 占住转码池会阻塞普通 mp4 转码任务。
    threading.Thread(
        target=scan_and_reburn_missed,
        args=(download_root, options, should_abort),
        name="danmaku_reburn_scan",
        daemon=True,
    ).start()
