# -*- coding: utf-8 -*-
# 录制结束后的有界快速重试窗口（来源上游 asterazur/DouyinLiveRecorder@DLR_4.0.7_e002
# 6d75779「Add isolated bounded per-room fast-retry controller」与 81a2ac2 配置语义）。
#
# 设计要点：
# - 每个房间各自持有实例，窗口/冷却用 time.monotonic()，挂钟跳变不会延长窗口或绕过冷却；
# - 仅在「录制自然结束或后端异常退出」后开启窗口，离线监测、禁用、退出、磁盘限流不开启；
# - 重复录制结束不会续期当前窗口，也不会绕过冷却；
# - 配置值越界按上/下界夹取，非法值回落默认值；关闭功能会同时取消活动窗口与冷却；
# - 本模块只做时间计算，不触碰线程、网络或录制器状态，便于离线单测。

import math
import time
from collections.abc import Callable


class FastRetryWindow:
    # 单个房间的有界快速重试状态机：固定窗口 + 强制冷却，窗口外保持原有轮询间隔。
    def __init__(
        self,
        enabled: bool = False,
        interval_seconds: int | str = 30,
        window_seconds: int | str = 300,
        cooldown_seconds: int | str = 900,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._clock: Callable[[], float] = clock if clock is not None else time.monotonic
        self._active_until: float | None = None
        self._next_eligible_at: float | None = None
        self.enabled: bool = False
        self.interval_seconds: int = 30
        self.window_seconds: int = 300
        self.cooldown_seconds: int = 900
        self.configure(enabled, interval_seconds, window_seconds, cooldown_seconds)

    @staticmethod
    def _bounded_seconds(value: int | str, default: int, minimum: int, maximum: int) -> int:
        # bool 是 int 子类，True/False 不应被当成 1/0 秒；非数字与溢出统一回落默认值。
        if isinstance(value, bool):
            value = default
        try:
            number = int(value)
        except ValueError, TypeError, OverflowError:
            number = default
        return max(minimum, min(maximum, number))

    def configure(
        self,
        enabled: bool,
        interval_seconds: int | str = 30,
        window_seconds: int | str = 300,
        cooldown_seconds: int | str = 900,
    ) -> None:
        # 关闭功能会取消活动窗口与冷却，避免用户关掉后重新打开仍被旧状态拦截。
        if not enabled:
            self._active_until = None
            self._next_eligible_at = None
        self.enabled = bool(enabled)
        self.interval_seconds = self._bounded_seconds(interval_seconds, 30, 15, 300)
        self.window_seconds = self._bounded_seconds(window_seconds, 300, 60, 1800)
        self.cooldown_seconds = self._bounded_seconds(cooldown_seconds, 900, 300, 86400)

    def recording_ended(self) -> bool:
        # 录制自然结束/后端失败时调用：开启新窗口并返回 True；冷却期内或未启用返回 False。
        # 重复调用不会续期窗口（_next_eligible_at 已覆盖到冷却结束）。
        if not self.enabled:
            return False
        now = self._clock()
        if self._next_eligible_at is not None and now < self._next_eligible_at:
            return False
        self._active_until = now + self.window_seconds
        self._next_eligible_at = self._active_until + self.cooldown_seconds
        return True

    def window_active(self) -> bool:
        return self.enabled and self._active_until is not None and self._clock() < self._active_until

    def next_delay(self, normal_delay: int) -> int:
        # 返回加速后的等待秒数：窗口内取「原间隔 / 快速间隔 / 距窗口结束剩余秒」的最小值，
        # 最后一次检查可以短于快速间隔；原间隔为 0 时不拖慢（0 表示不等待）。
        if normal_delay <= 0 or not self.window_active():
            return normal_delay
        assert self._active_until is not None
        remaining = self._active_until - self._clock()
        if remaining <= 0:
            return normal_delay
        return min(normal_delay, self.interval_seconds, max(1, math.ceil(remaining)))
