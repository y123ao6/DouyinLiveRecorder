# -*- coding: utf-8 -*-
# 快速重试窗口（来源上游 DLR_4.0.7_e002 6d75779/81a2ac2）的离线回归锁：
# 覆盖时间边界、冷却、独立房间、配置夹取、关闭语义，以及 main.py/config.ini 接线静态检查。
# 全部离线：使用注入的受控时钟，不启动线程、不联网、不写文件。

import ast
from pathlib import Path
from typing import cast

import pytest

import main
from src.fast_retry import FastRetryWindow

ROOT = Path(__file__).resolve().parent.parent


class _Clock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TestFastRetryWindow:
    def test_offline_monitoring_is_not_accelerated_without_recording(self) -> None:
        retry = FastRetryWindow(True, 30, 300, 900, clock=_Clock())
        assert retry.next_delay(210) == 210
        assert retry.window_active() is False

    def test_bounded_window_and_boundary(self) -> None:
        clock = _Clock()
        retry = FastRetryWindow(True, 30, 300, 900, clock=clock)
        assert retry.recording_ended() is True
        assert retry.next_delay(210) == 30
        clock.advance(280)
        assert retry.next_delay(210) == 20
        clock.advance(20)
        assert retry.next_delay(210) == 210

    def test_repeated_failures_do_not_extend_window_or_bypass_cooldown(self) -> None:
        clock = _Clock()
        retry = FastRetryWindow(True, 30, 300, 900, clock=clock)
        assert retry.recording_ended() is True
        clock.advance(299)
        assert retry.recording_ended() is False
        clock.advance(1)
        assert retry.recording_ended() is False
        assert retry.next_delay(210) == 210
        clock.advance(899)
        assert retry.recording_ended() is False
        clock.advance(1)
        assert retry.recording_ended() is True
        assert retry.next_delay(210) == 30

    def test_rooms_have_separate_windows(self) -> None:
        clock = _Clock()
        first = FastRetryWindow(True, 30, 300, 900, clock=clock)
        second = FastRetryWindow(True, 30, 300, 900, clock=clock)
        assert first.recording_ended() is True
        assert first.next_delay(210) == 30
        assert second.next_delay(210) == 210
        clock.advance(75)
        assert second.recording_ended() is True
        assert second.next_delay(210) == 30

    def test_disabled_feature_preserves_legacy_scheduler(self) -> None:
        retry = FastRetryWindow(True, 30, 300, 900, clock=_Clock())
        retry.configure(False)
        assert retry.recording_ended() is False
        assert retry.next_delay(210) == 210
        retry.configure(True)
        assert retry.next_delay(210) == 210

    def test_disabling_cancels_active_window_and_cooldown(self) -> None:
        clock = _Clock()
        retry = FastRetryWindow(True, 30, 300, 900, clock=clock)
        assert retry.recording_ended() is True
        retry.configure(False)
        retry.configure(True)
        assert retry.window_active() is False
        assert retry.recording_ended() is True

    def test_short_and_zero_normal_interval(self) -> None:
        retry = FastRetryWindow(True, 30, 300, 900, clock=_Clock())
        assert retry.recording_ended() is True
        assert retry.next_delay(12) == 12
        assert retry.next_delay(0) == 0

    @pytest.mark.parametrize(
        ("args", "expected"),
        [
            (("invalid", "-200", "1000000"), (30, 60, 86400)),
            (("60", "600", "1800"), (60, 600, 1800)),
            ((True, False, None), (30, 300, 900)),
        ],
    )
    def test_settings_are_bounded_and_invalid_values_fall_back(
        self, args: tuple[object, object, object], expected: tuple[int, int, int]
    ) -> None:
        retry = FastRetryWindow()
        retry.configure(
            True,
            cast("int | str", args[0]),
            cast("int | str", args[1]),
            cast("int | str", args[2]),
        )
        assert (retry.interval_seconds, retry.window_seconds, retry.cooldown_seconds) == expected

    def test_monotonic_window_not_affected_by_wall_clock(self) -> None:
        clock = _Clock()
        retry = FastRetryWindow(True, 30, 300, 900, clock=clock)
        assert retry.recording_ended() is True
        clock.advance(120)
        assert retry.next_delay(210) == 30
        clock.advance(180)
        assert retry.next_delay(210) == 210


class TestFastRetryWiring:
    tree: ast.Module
    functions: dict[str, ast.FunctionDef]

    @classmethod
    def setup_class(cls) -> None:
        cls.tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8-sig"))
        cls.functions = {node.name: node for node in cls.tree.body if isinstance(node, ast.FunctionDef)}

    def test_main_reads_four_config_keys(self) -> None:
        source = (ROOT / "config" / "config.ini").read_text(encoding="utf-8-sig")
        for key in ("录制结束后快速检测(是/否)", "快速检测间隔(秒)", "快速检测窗口(秒)", "快速检测冷却(秒)"):
            assert key in source

    def test_start_record_configures_window_and_keeps_legacy_one_shot(self) -> None:
        worker = self.functions["start_record"]
        names = {node.id for node in ast.walk(worker) if isinstance(node, ast.Name)}
        assert "fast_retry" in names
        assert "_note_recording_ended" in names
        assert "configure" in {node.attr for node in ast.walk(worker) if isinstance(node, ast.Attribute)}
        # 旧的一次性 30 秒快检仍保留在 fast_retry 关闭分支中
        legacy_if = [
            node
            for node in ast.walk(worker)
            if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == "record_finished"
        ]
        assert len(legacy_if) >= 1

    def test_per_room_windows_are_reused_across_thread_handoff(self) -> None:
        main._drop_fast_retry_window("https://example.com/room")
        first = main._get_fast_retry_window("https://example.com/room")
        second = main._get_fast_retry_window("https://example.com/room")
        assert first is second
        main._drop_fast_retry_window("https://example.com/room")
        assert main._get_fast_retry_window("https://example.com/room") is not first
