"""Regression coverage for exporter negotiation and RAM-only monitoring."""

import math
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from prometheus_client.openmetrics.parser import text_string_to_metric_families

from mqtt_camera_loudness.config import Config, ConfigurationError
from mqtt_camera_loudness.main import Application, MEMORY_CLEANUP_INTERVAL_SECONDS
from mqtt_camera_loudness.memory_storage import MemoryStorage


@pytest.fixture
def monitoring_app(tmp_path, monkeypatch):
    config_file = tmp_path / "monitor.yml"
    config_file.write_text(
        "mqtt:\n  server: mqtt://localhost\n"
        "app:\n  storage_mode: memory\n  memory_history_hours: 6\n"
        "  metrics_stale_after_seconds: 30\n"
        f"  database_path: {tmp_path / 'must-not-open.db'}\n"
    )
    sqlite_connect = Mock(
        side_effect=AssertionError("SQLite connection in memory mode")
    )
    monkeypatch.setattr("sqlite3.connect", sqlite_connect)
    app = Application(str(config_file))
    app.config.load()
    app.initialize_components()
    yield app
    sqlite_connect.assert_not_called()


def test_exporter_observes_unthrottled_samples_and_negotiates_formats(
    monitoring_app, monkeypatch
):
    app = monitoring_app
    client = app.web_server_instance.app.test_client()
    clock = Mock(return_value=10.0)
    monkeypatch.setattr("mqtt_camera_loudness.metrics.monotonic", clock)
    name = 'cam"\\é'
    dbfs_name = "mqtt_camera_loudness_dbfs"
    assert dbfs_name + "{" not in client.get("/metrics").get_data(as_text=True)

    app.mqtt_client_instance.connected = True
    app.data_processor_instance.process_loudness_data(name, 10.0, "rms")
    app.data_processor_instance.process_loudness_data(name, 0.0, "rms")
    app.data_processor_instance.process_loudness_data(name, 0.3, "rms")
    app.data_processor_instance.process_loudness_data(name, float("nan"), "rms")
    assert client.get("/api/loudness/raw?metric_type=rms").json["count"] == 1

    openmetrics = "application/openmetrics-text; version=1.0.0"
    response = client.get("/metrics", headers={"Accept": openmetrics})
    assert response.status_code == 200
    assert response.content_type.startswith(openmetrics)
    assert response.headers["Vary"] == "Accept"
    body = response.get_data(as_text=True)
    assert body.endswith("# EOF\n")
    samples = [
        sample
        for family in text_string_to_metric_families(body)
        for sample in family.samples
    ]
    by_name = {sample.name: sample for sample in samples}
    assert by_name[dbfs_name].labels == {"camera": name}
    assert by_name[dbfs_name].value == pytest.approx(20 * math.log10(0.3 / 32768))
    assert by_name["mqtt_camera_loudness_rms"].value == 0.3
    assert by_name["mqtt_camera_loudness_mqtt_connected"].value == 1
    timestamps = [
        sample
        for sample in samples
        if sample.name.endswith("_received_timestamp_seconds")
    ]
    assert {sample.labels["metric"] for sample in timestamps} == {"dbfs", "rms"}
    assert all(sample.value > 0 and sample.timestamp is None for sample in timestamps)

    plain = "text/plain; version=0.0.4"
    for accept in ("", f"{openmetrics};q=0.2, {plain};q=0.9", openmetrics + ";q=0"):
        response = client.get("/metrics", headers={"Accept": accept})
        assert response.content_type.startswith(plain)
        assert "# EOF" not in response.get_data(as_text=True)
    assert client.head("/metrics").status_code == 200

    clock.return_value = 40.0
    app.mqtt_client_instance.connected = False
    body = client.get("/metrics").get_data(as_text=True)
    assert dbfs_name + "{" not in body
    assert "mqtt_camera_loudness_mqtt_connected 0.0" in body
    assert client.get("/api/cameras").json["cameras"] == [name]


def test_memory_api_order_filters_statistics_and_expiry(monitoring_app, monkeypatch):
    app = monitoring_app
    history = app.storage_manager
    assert isinstance(history, MemoryStorage)
    now = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    clock = Mock(spec=datetime)
    clock.now.return_value = now
    monkeypatch.setattr("mqtt_camera_loudness.memory_storage.datetime", clock)
    client = app.web_server_instance.app.test_client()

    boundary = now - timedelta(hours=6)
    history.store_raw_loudness("a", now, 0.0)
    history.store_raw_loudness("b", boundary, -20.0, "dbfs")
    history.store_raw_loudness("b", boundary - timedelta(seconds=1), -100.0)
    history.store_raw_loudness("a", now, 0.5, "rms")
    history.store_loudness_average("b", boundary, -25.0, 3)
    history.store_loudness_average("a", now, -15.0, 6)

    response = client.get(
        "/api/loudness/raw",
        query_string={"start": "2026-10-01T08:00:00+02:00", "metric_type": "DBFS"},
    )
    assert [row["loudness_value"] for row in response.json["data"]] == [0.0, -20.0]
    averages = client.get("/api/loudness/averaged?limit=1").json["data"]
    assert [(row["camera_name"], row["sample_count"]) for row in averages] == [("b", 3)]
    stats = client.get("/api/stats").json["stats"]
    assert stats["raw_data"]["avg_loudness"] == -10.0
    assert stats["averaged_data"]["total_samples"] == 9
    status = client.get("/api/status").json
    assert status["database"] is None
    assert status["storage"] == {
        "mode": "memory",
        "history_hours": 6,
        "raw_count": 3,
        "averaged_count": 2,
        "window_count": 0,
    }

    clock.now.return_value = now + timedelta(seconds=1)
    history.prune()
    assert client.get("/api/cameras").json["cameras"] == ["a"]
    clock.now.return_value = now + timedelta(hours=7)
    history.prune()
    assert client.get("/api/cameras").json["cameras"] == []
    assert client.get("/api/stats").json["stats"]["raw_data"]["avg_loudness"] is None


def test_memory_prunes_on_schedule_without_requests(monitoring_app, monkeypatch):
    app = monitoring_app
    app.mqtt_client_instance = Mock()
    app.web_server_instance = Mock()
    app.data_processor_instance = Mock()
    prune = Mock(wraps=app.storage_manager.prune)
    monkeypatch.setattr(app.storage_manager, "prune", prune)
    clock = Mock()
    clock.monotonic.side_effect = [0, 0, 0, 29, MEMORY_CLEANUP_INTERVAL_SECONDS, 30]
    clock.sleep.side_effect = [None, None, KeyboardInterrupt]
    monkeypatch.setattr("mqtt_camera_loudness.main.time", clock)
    app.start()
    assert prune.call_count == 2


def test_memory_raw_stream_crosses_batch_boundaries(monitoring_app):
    history = monitoring_app.storage_manager
    now = datetime.now(timezone.utc)
    for index in range(300):
        history.store_raw_loudness("driveway", now - timedelta(seconds=index), -index)

    client = monitoring_app.web_server_instance.app.test_client()
    response = client.get("/api/loudness/raw?limit=280")
    assert response.is_streamed
    data = response.json
    assert data["count"] == len(data["data"]) == 280
    assert [row["loudness_value"] for row in data["data"]] == list(range(0, -280, -1))


@pytest.mark.parametrize(
    "setting,value",
    [
        ("storage_mode", "redis"),
        ("memory_history_hours", "0"),
        ("memory_history_hours", "721"),
        ("metrics_stale_after_seconds", "true"),
        ("analysis_window_seconds", "15"),
        ("analysis_window_seconds", "0"),
        ("activity_thresholds_dbfs", "{street: .nan}"),
        ("activity_thresholds_dbfs", "{street: true}"),
    ],
)
def test_reject_invalid_exporter_and_history_settings(tmp_path, setting, value):
    file = tmp_path / "monitor.yml"
    file.write_text(f"mqtt:\n  server: mqtt://localhost\napp:\n  {setting}: {value}\n")
    with pytest.raises(ConfigurationError, match=setting):
        Config(str(file)).load()
