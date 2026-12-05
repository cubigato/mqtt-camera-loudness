"""Aggregate Frigate RMS blocks in UTC-aligned windows."""

import logging
import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Frigate decodes signed 16-bit mono audio in equal-duration blocks.
FULL_SCALE = 32768
BLOCK_SECONDS = 0.975
MIN_COVERAGE = 0.8
DEFAULT_THRESHOLD_DBFS = -66.3


@dataclass
class Window:
    start: int
    threshold_dbfs: float
    count: int = 0
    above: int = 0
    power_sum: float = 0
    slots: dict = field(default_factory=dict)

    def add(self, rms, second):
        power = (rms / FULL_SCALE) ** 2
        self.power_sum += power
        self.count += 1
        self.above += power > 10 ** (self.threshold_dbfs / 10)
        slot = (second - self.start) // 10
        self.slots[slot] = self.slots.get(slot, 0) + 1

    def result(self, camera, duration):
        observed = sum(
            min(min(10, duration - slot * 10), count * BLOCK_SECONDS)
            for slot, count in self.slots.items()
        )
        coverage = observed / duration
        valid = coverage >= MIN_COVERAGE
        return dict(
            camera_name=camera,
            window_end=self.start + duration,
            duration_seconds=duration,
            sample_count=self.count,
            threshold_dbfs=self.threshold_dbfs,
            coverage_ratio=coverage,
            activity_ratio=self.above / self.count if valid else None,
            mean_square=self.power_sum / self.count if valid else None,
        )


class DataProcessor:
    def __init__(
        self, storage_manager, window_seconds=300, thresholds=None, metrics=None
    ):
        self.storage_manager = storage_manager
        self.window_seconds = window_seconds
        self.thresholds = thresholds or {}
        self.metrics = metrics
        self.windows = {}
        self.last_raw_slot = {}
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None

    def process_loudness_data(self, camera_name, loudness_value, metric_type="rms"):
        if (
            metric_type != "rms"
            or not math.isfinite(loudness_value)
            or not 0 <= loudness_value <= FULL_SCALE
        ):
            return
        with self.lock:
            now = datetime.now(timezone.utc)
            second = int(now.timestamp())
            start = second - second % self.window_seconds
            window = self.windows.get(camera_name)
            if window and window.start > start:
                return
            if window and window.start < start:
                self._finish(camera_name, window)
                window = None
            if window is None:
                window = Window(
                    start, self.thresholds.get(camera_name, DEFAULT_THRESHOLD_DBFS)
                )
                self.windows[camera_name] = window
            window.add(loudness_value, second)
            if self.metrics is not None:
                self.metrics.observe(camera_name, "rms", loudness_value, now)
            if self.last_raw_slot.get(camera_name) != second // 10:
                self.storage_manager.store_raw_loudness(
                    camera_name, now, loudness_value, "rms"
                )
                self.last_raw_slot[camera_name] = second // 10

    def _finish(self, camera, window):
        row = window.result(camera, self.window_seconds)
        self.storage_manager.store_window(row)
        if self.metrics is not None:
            self.metrics.observe_window(row)
        del self.windows[camera]
        self.last_raw_slot.pop(camera, None)

    def flush_completed(self):
        with self.lock:
            second = datetime.now(timezone.utc).timestamp()
            for camera, window in list(self.windows.items()):
                if window.start + self.window_seconds <= second:
                    self._finish(camera, window)

    def _run(self):
        while not self.stop_event.wait(1):
            try:
                self.flush_completed()
            except Exception:
                logging.getLogger(__name__).exception("Could not finalize RMS window")

    def start_background_processing(self):
        if self.background_thread_running:
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    @property
    def background_thread_running(self):
        return self.thread is not None and self.thread.is_alive()

    def stop_background_processing(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join()
        self.flush_completed()
