"""Prometheus and OpenMetrics exposition of the latest MQTT readings."""

import math
from datetime import datetime
from threading import Lock
from time import monotonic, time
from typing import Callable, Dict, Optional, Tuple

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.openmetrics import exposition as openmetrics


from .data_processor import FULL_SCALE


class LiveMetrics:
    """Keep one observation per active camera and audio metric."""

    def __init__(
        self,
        stale_after_seconds: int = 120,
        mqtt_connected: Optional[Callable[[], bool]] = None,
    ):
        self.stale_after_seconds = stale_after_seconds
        self.mqtt_connected = mqtt_connected
        self._latest: Dict[Tuple[str, str], Tuple[float, float, float]] = {}
        self._windows = {}
        self._lock = Lock()
        self._next_prune = 0.0
        self._registry = CollectorRegistry()
        self._registry.register(self)

    def render(self, use_openmetrics: bool) -> Tuple[bytes, str]:
        if use_openmetrics:
            return (
                openmetrics.generate_latest(self._registry),
                openmetrics.CONTENT_TYPE_LATEST,
            )
        return (
            generate_latest(self._registry),
            "text/plain; version=0.0.4; charset=utf-8",
        )

    def observe(
        self, camera: str, metric: str, value: float, timestamp: datetime
    ) -> None:
        if metric != "rms":
            return
        now = monotonic()
        with self._lock:
            self._latest[camera, metric] = (value, timestamp.timestamp(), now)
            dbfs = 20 * math.log10(value / FULL_SCALE) if value > 0 else -math.inf
            self._latest[camera, "dbfs"] = (dbfs, timestamp.timestamp(), now)
            if now >= self._next_prune:
                self._prune(now)

    def _prune(self, now: float) -> None:
        cutoff = now - self.stale_after_seconds
        self._latest = {
            key: sample for key, sample in self._latest.items() if sample[2] > cutoff
        }
        self._next_prune = now + min(60, self.stale_after_seconds)

    def observe_window(self, row):
        with self._lock:
            self._windows[row["camera_name"]] = row.copy()

    def collect(self):
        """Build a consistent snapshot for one scrape."""
        with self._lock:
            self._prune(monotonic())
            samples = tuple(self._latest.items())
            now = time()
            self._windows = {
                camera: row
                for camera, row in self._windows.items()
                if now < row["window_end"] + row["duration_seconds"] + 2
            }
            windows = tuple(self._windows.values())

        loudness = {
            "dbfs": GaugeMetricFamily(
                "mqtt_camera_loudness_dbfs",
                "Latest digital level derived from Frigate RMS.",
                labels=["camera"],
            ),
            "rms": GaugeMetricFamily(
                "mqtt_camera_loudness_rms",
                "Latest MQTT root mean square audio level as reported by Frigate.",
                labels=["camera"],
            ),
        }
        received = GaugeMetricFamily(
            "mqtt_camera_loudness_last_received_timestamp_seconds",
            "Unix time when the exporter received the latest audio reading.",
            labels=["camera", "metric"],
        )
        for (camera, metric), (value, timestamp, _) in samples:
            loudness[metric].add_metric([camera], value)
            received.add_metric([camera, metric], timestamp)

        for field, help_text in (
            (
                "activity_ratio",
                "Fraction of observed RMS blocks above the camera threshold.",
            ),
            ("energy_dbfs", "Energy-equivalent digital level of the completed window."),
            (
                "coverage_ratio",
                "Observed fraction of the window, capped per ten-second slot.",
            ),
            ("threshold_dbfs", "Camera activity threshold used for this window."),
            ("window_end_timestamp_seconds", "UTC end of the completed window."),
        ):
            family = GaugeMetricFamily(
                "mqtt_camera_loudness_" + field, help_text, labels=["camera"]
            )
            for row in windows:
                if field == "energy_dbfs":
                    power = row["mean_square"]
                    value = (
                        None
                        if power is None
                        else (10 * math.log10(power) if power else -math.inf)
                    )
                elif field == "window_end_timestamp_seconds":
                    value = row["window_end"]
                else:
                    value = row[field]
                if value is not None:
                    family.add_metric([row["camera_name"]], value)
            yield family
        yield from loudness.values()
        yield received
        if self.mqtt_connected is not None:
            yield GaugeMetricFamily(
                "mqtt_camera_loudness_mqtt_connected",
                "Whether the MQTT client is connected to its broker.",
                value=int(self.mqtt_connected()),
            )
