"""Fixed-window RMS analysis, coverage, freshness and concurrency."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest

from mqtt_camera_loudness.data_processor import DataProcessor, Window
from mqtt_camera_loudness.metrics import LiveMetrics


def test_default_window_uses_every_block_and_finish_is_idempotent():
    storage = Mock()
    p = DataProcessor(storage, thresholds={"street": -20})
    # 300s UTC boundary, with a different value in successive blocks.
    with patch("mqtt_camera_loudness.data_processor.datetime") as clock:
        for i in range(300):
            clock.now.return_value = datetime.fromtimestamp(3000 + i, timezone.utc)
            p.process_loudness_data("street", 16384 if i % 2 else 0)
        clock.now.return_value = datetime.fromtimestamp(3300, timezone.utc)
        p.process_loudness_data("street", 32768)
        p.flush_completed()
        p.stop_background_processing()
    row = storage.store_window.call_args.args[0]
    assert storage.store_window.call_count == 1
    assert row == pytest.approx(
        dict(
            row,
            sample_count=300,
            window_end=3300,
            duration_seconds=300,
            threshold_dbfs=-20,
            activity_ratio=0.5,
            mean_square=0.125,
            coverage_ratio=0.975,
        )
    )
    assert storage.store_raw_loudness.call_count == 31


@pytest.mark.parametrize("value", [-1, 32769, float("inf"), float("nan")])
def test_invalid_rms_ignored(value):
    storage = Mock()
    processor = DataProcessor(storage)
    processor.process_loudness_data("camera", value)
    assert not processor.windows
    assert not storage.mock_calls


def test_burst_cannot_cover_missing_slots_and_sparse_output_expires(monkeypatch):
    window = Window(0, -30)
    for _ in range(1000):
        window.add(16384, 0)
    row = window.result("street", 300)
    assert row["coverage_ratio"] == pytest.approx(1 / 30)
    assert row["activity_ratio"] is row["mean_square"] is None
    metrics = LiveMetrics()
    metrics.observe_window(row)
    monkeypatch.setattr("mqtt_camera_loudness.metrics.time", lambda: 301)
    text = metrics.render(False)[0].decode()
    assert 'mqtt_camera_loudness_coverage_ratio{camera="street"}' in text
    assert "mqtt_camera_loudness_activity_ratio{" not in text
    monkeypatch.setattr("mqtt_camera_loudness.metrics.time", lambda: 603)
    assert (
        "mqtt_camera_loudness_coverage_ratio{" not in metrics.render(False)[0].decode()
    )


def test_silence_is_observed_and_exported(monkeypatch):
    w = Window(0, -66.3)
    for i in range(10):
        w.add(0, i)
    row = w.result("street", 10)
    assert row["mean_square"] == row["activity_ratio"] == 0
    metrics = LiveMetrics()
    metrics.observe_window(row)
    monkeypatch.setattr("mqtt_camera_loudness.metrics.time", lambda: 11)
    assert 'energy_dbfs{camera="street"} -Inf' in metrics.render(True)[0].decode()


def test_concurrent_updates_and_storage_retry():
    storage = Mock()
    processor = DataProcessor(storage, window_seconds=10)
    with patch("mqtt_camera_loudness.data_processor.datetime") as clock:
        clock.now.return_value = datetime.fromtimestamp(100, timezone.utc)
        with ThreadPoolExecutor(4) as pool:
            list(
                pool.map(
                    lambda n: processor.process_loudness_data(str(n % 2), 5), range(100)
                )
            )
        assert storage.store_raw_loudness.call_count == 2
        clock.now.return_value = datetime.fromtimestamp(110, timezone.utc)
        storage.store_window.side_effect = [OSError(), None, None]
        with pytest.raises(OSError):
            processor.flush_completed()
        processor.flush_completed()
        assert not processor.windows
        assert all(
            call.args[0]["sample_count"] == 50
            for call in storage.store_window.call_args_list
        )
    processor.start_background_processing()
    thread = processor.thread
    processor.start_background_processing()
    assert processor.thread is thread
    processor.stop_background_processing()
    assert not processor.background_thread_running
