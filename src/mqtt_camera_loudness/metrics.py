"""Prometheus and OpenMetrics exposition of the latest MQTT readings."""

from datetime import datetime
from threading import Lock
from time import monotonic
from typing import Callable, Dict, Optional, Tuple

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.openmetrics import exposition as openmetrics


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
        if metric not in ("dbfs", "rms"):
            return
        now = monotonic()
        with self._lock:
            self._latest[camera, metric] = (value, timestamp.timestamp(), now)
            if now >= self._next_prune:
                self._prune(now)

    def _prune(self, now: float) -> None:
        cutoff = now - self.stale_after_seconds
        self._latest = {
            key: sample for key, sample in self._latest.items() if sample[2] > cutoff
        }
        self._next_prune = now + min(60, self.stale_after_seconds)

    def collect(self):
        """Build a consistent snapshot for one scrape."""
        with self._lock:
            self._prune(monotonic())
            samples = tuple(self._latest.items())

        loudness = {
            "dbfs": GaugeMetricFamily(
                "mqtt_camera_loudness_dbfs",
                "Latest MQTT audio level in decibels relative to full scale.",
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

        yield from loudness.values()
        yield received
        if self.mqtt_connected is not None:
            yield GaugeMetricFamily(
                "mqtt_camera_loudness_mqtt_connected",
                "Whether the MQTT client is connected to its broker.",
                value=int(self.mqtt_connected()),
            )
