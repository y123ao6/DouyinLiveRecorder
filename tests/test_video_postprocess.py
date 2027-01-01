# converts_mp4 半成品产物与超时放大回归（CODE_REVIEW_2026-09-20 的 MIN-04）。
#
# 全部离线：ffmpeg 由 _run_ffmpeg_checked 的替身模拟，不启动真实进程。
#
# 锁定的不变量：
#   ① 失败/超时后必须删除**本次调用生成**的半截产物（重编码路径无 +faststart，
#      被杀后 moov 缺失、完全不可播），并明确「源文件已保留」；
#   ② 调用前同名 .mp4 已存在时不得删、不得重转（那可能是上一次的成功产物）；
#   ③ 默认超时随源文件体积线性放大（固定 600s 对 1800s 分段的重编码不够），
#      显式传入的 timeout 优先；
#   ④ 上游 505ae46 适配：ffmpeg 实际输出到同目录临时文件，ffprobe 校验通过才
#      os.replace 发布正式名——rc==0 但产物无视频轨时不得发布、不得删源。

import subprocess
import types
from pathlib import Path
from typing import Any

import pytest

import main
import src.video_postprocess as vp


@pytest.fixture(autouse=True)
def _stub_main_globals(monkeypatch: pytest.MonkeyPatch) -> Any:
    # converts_mp4 运行时读取 main 的两个全局：把「是否重编码」与彩色输出对象打桩，
    # 避免依赖真实 config.ini 与控制台（AGENTS：不 patch stdlib 模块本体，只换属性）
    monkeypatch.setattr(main, "converts_to_h264", False, raising=False)

    class _Color:
        YELLOW = ""

        def print_colored(self, *args: Any, **kwargs: Any) -> None:
            return None

    monkeypatch.setattr(main, "color_obj", _Color(), raising=False)
    yield


def _make_source(tmp_path: Path, size: int = 32) -> Path:
    src = tmp_path / "live_000.ts"
    src.write_bytes(b"\x47" * size)
    return src


def _install_runner(
    monkeypatch: pytest.MonkeyPatch,
    out_path: Path,
    error: BaseException | None,
    write_partial: bool = True,
    probe_ok: bool = True,
) -> dict[str, Any]:
    recorded: dict[str, Any] = {}

    def _fake_run(command: list[str], timeout: int = 600) -> str:
        recorded["timeout"] = timeout
        recorded["command"] = command
        # 输出目标取命令末位（上游 505ae46 适配后 ffmpeg 写同目录临时文件，不再直接写正式名）：
        # 替身跟着命令走，才能锁住「临时文件 → 校验 → 发布」的链路形状。
        target = Path(command[-1])
        recorded["ffmpeg_output"] = str(target)
        if write_partial:
            # 模拟 ffmpeg 已经写了一半输出（大小可观但不可播）
            target.write_bytes(b"ftyp-partial" * 64)
        if error is not None:
            raise error
        target.write_bytes(b"complete-mp4")
        return ""

    monkeypatch.setattr(vp, "_run_ffmpeg_checked", _fake_run)
    # ffprobe 探针打桩：默认「校验通过」；probe_ok=False 模拟 rc==0 但无视频轨的坏产物
    monkeypatch.setattr(vp, "_probe_has_video_stream", lambda _p: probe_ok)
    return recorded


def test_partial_output_deleted_on_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _make_source(tmp_path)
    out = tmp_path / "live_000.mp4"
    err = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=1)
    recorded = _install_runner(monkeypatch, out, err)

    vp.converts_mp4(str(src), is_original_delete=True, timeout=1)

    assert not out.exists(), "超时后仍留下半成品 .mp4（无 moov、不可播）"
    assert src.exists(), "源文件必须保留（is_original_delete 分支未走到）"
    assert recorded["timeout"] == 1
    # 输出目标必须是临时文件而不是正式名：正式名只在 os.replace 发布时出现
    assert Path(recorded["ffmpeg_output"]).name.startswith(".remux-")


def test_pre_existing_output_not_deleted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 同名 .mp4 在本次调用前就存在 → 上游 505ae46 适配后的显式跳过：不重转、不删、不覆盖，
    # 源文件一并保留（旧实现靠 ffmpeg -n 非零退出达成，日志是笼统的 conversion error）
    src = _make_source(tmp_path)
    out = tmp_path / "live_000.mp4"
    out.write_bytes(b"previous-good-file")
    err = subprocess.CalledProcessError(returncode=1, cmd=["ffmpeg"])
    _install_runner(monkeypatch, out, err)

    vp.converts_mp4(str(src), is_original_delete=False, timeout=1)

    assert out.exists()
    assert src.exists()


def test_partial_output_deleted_on_nonzero_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _make_source(tmp_path)
    out = tmp_path / "live_000.mp4"
    err = subprocess.CalledProcessError(returncode=1, cmd=["ffmpeg"])
    _install_runner(monkeypatch, out, err)

    vp.converts_mp4(str(src), is_original_delete=False, timeout=1)

    assert not out.exists()
    assert src.exists()


def test_success_keeps_output_and_deletes_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _make_source(tmp_path)
    out = tmp_path / "live_000.mp4"
    _install_runner(monkeypatch, out, None)
    # 跳过删源前的 1s 等待。**必须**用浅拷贝 shim：vp.time 就是 stdlib time 模块本体，
    # 直接 monkeypatch.setattr(vp.time, "sleep", ...) 会替换全进程 sleep（AGENTS 明令禁止）
    time_shim = types.SimpleNamespace(**vars(vp.time))
    time_shim.sleep = lambda _s: None
    monkeypatch.setattr(vp, "time", time_shim)

    vp.converts_mp4(str(src), is_original_delete=True, timeout=60)

    assert out.exists()
    assert out.read_bytes() == b"complete-mp4"
    assert not src.exists()


def test_invalid_output_not_published_and_source_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 上游 505ae46 适配的核心场景：ffmpeg rc==0 但产物无视频轨（磁盘满截断等）——
    # 不得发布正式名、不得删源；半成品临时文件必须被回收。
    src = _make_source(tmp_path)
    out = tmp_path / "live_000.mp4"
    _install_runner(monkeypatch, out, None, probe_ok=False)
    time_shim = types.SimpleNamespace(**vars(vp.time))
    time_shim.sleep = lambda _s: None
    monkeypatch.setattr(vp, "time", time_shim)

    vp.converts_mp4(str(src), is_original_delete=True, timeout=60)

    assert not out.exists(), "校验不通过的产物不得出现在正式名上"
    assert src.exists(), "发布被拦下时源文件必须保留（用户可重转）"
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.startswith(".remux-")]
    assert leftovers == [], "校验失败后必须回收 .remux-* 临时文件"


def test_default_timeout_scales_with_source_size(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 重编码：1.5 s/MB；600s 下限、_MAX_CONVERT_TIMEOUT 上限（稀疏文件，不实际写盘）
    big = tmp_path / "big.ts"
    with open(big, "wb") as fh:
        fh.truncate(1000 * vp._MB)
    scaled = vp._convert_timeout(str(big), re_encoding=True, explicit=None)
    assert 600 < scaled < vp._MAX_CONVERT_TIMEOUT
    assert abs(scaled - int(1000 * vp._REENCODE_SECONDS_PER_MB)) <= 1
    # 小文件仍走 600s 下限（放大只会变长不会变短）
    small = _make_source(tmp_path)
    assert vp._convert_timeout(str(small), re_encoding=True, explicit=None) == 600
    # 转封装（-c copy）口径远小于重编码：1000MB × 0.04s = 40s → 仍取下限
    assert vp._convert_timeout(str(big), re_encoding=False, explicit=None) == 600
    # 上限封顶 + 显式值优先
    monkeypatch.setattr(vp, "_MAX_CONVERT_TIMEOUT", 1000)
    assert vp._convert_timeout(str(big), re_encoding=True, explicit=None) == 1000
    assert vp._convert_timeout(str(small), re_encoding=True, explicit=42) == 42
