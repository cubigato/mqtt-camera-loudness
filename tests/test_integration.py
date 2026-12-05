"""MQTT payloads through both history backends and the HTTP API."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from mqtt_camera_loudness.data_processor import DataProcessor
from mqtt_camera_loudness.memory_storage import MemoryStorage
from mqtt_camera_loudness.metrics import LiveMetrics
from mqtt_camera_loudness.mqtt_client import MQTTClient
from mqtt_camera_loudness.storage import StorageManager
from mqtt_camera_loudness.web_server import WebServer


@pytest.mark.parametrize("mode", ["memory", "sqlite"])
def test_mqtt_to_dashboard_history_and_exporter(tmp_path, mode):
    path = tmp_path / "monitor.db"
    history = MemoryStorage(24) if mode == "memory" else StorageManager(str(path))
    metrics = LiveMetrics()
    processor = DataProcessor(history, 10, {"street": -10}, metrics)
    mqtt = MQTTClient("mqtt://localhost", data_processor=processor)
    client = WebServer(history, metrics=metrics).app.test_client()
    start = int(datetime.now(timezone.utc).timestamp()) // 10 * 10 - 10

    def send(payload, topic="frigate/street/audio/rms", retain=False):
        msg = SimpleNamespace(topic=topic, payload=payload, retain=retain)
        mqtt._on_message_impl(None, None, msg, None)

    with patch("mqtt_camera_loudness.data_processor.datetime") as clock:
        for second in range(10):
            clock.now.return_value = datetime.fromtimestamp(
                start + second, timezone.utc
            )
            send(b'{"value": 16384}' if second % 2 else b"0")
            send(b"32768", retain=True)
            send(b"-10", topic="frigate/street/audio/dBFS")
            send(b"invalid")
            send(b"true")
            send(b'{"value": false}')
        clock.now.return_value = datetime.fromtimestamp(start + 10, timezone.utc)
        send(b"5", topic="frigate/quiet/audio/rms")
        processor.flush_completed()
    rows = client.get("/api/loudness/windows?camera=street").json["data"]
    assert len(rows) == 1
    assert rows[0]["sample_count"] == 10
    assert rows[0]["mean_square"] == pytest.approx(0.125)
    assert rows[0]["activity_ratio"] == 0.5
    assert rows[0]["window_end"] == start + 10
    assert client.get("/api/loudness/windows?end=2001-01-01").json["count"] == 0
    assert client.get("/api/loudness/windows?limit=0").status_code == 400
    assert (
        client.get("/api/loudness/raw?metric_type=rms&camera=street").json["count"] == 1
    )
    assert client.get("/api/cameras").json["cameras"] == ["quiet", "street"]
    assert 'activity_ratio{camera="street"} 0.5' in client.get("/metrics").text
    if mode == "sqlite":
        reopened = StorageManager(str(path))
        assert reopened.get_windows(None, None, None, 10) == rows
        expired = dict(rows[0], window_end=start - 86400 * 3, camera_name="old")
        reopened.store_window(expired)
        assert reopened.cleanup_old_data(1) == 1
    else:
        assert not path.exists()
        history.store_window(
            dict(rows[0], window_end=start - 86400 * 3, camera_name="old")
        )
        assert history.get_windows("old", None, None, 1) == []
