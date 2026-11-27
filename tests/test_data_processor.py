"""Tests for data processor module."""

import pytest
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from mqtt_camera_loudness.data_processor import DataProcessor
from mqtt_camera_loudness.storage import StorageManager


class TestDataProcessor:
    """Test cases for DataProcessor class."""

    @pytest.fixture
    def temp_db(self):
        """Create a temporary database for testing."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        yield db_path
        # Cleanup
        Path(db_path).unlink(missing_ok=True)

    @pytest.fixture
    def storage_manager(self, temp_db):
        """Create a StorageManager instance for testing."""
        return StorageManager(temp_db)

    @pytest.fixture
    def data_processor(self, storage_manager):
        """Create a DataProcessor instance for testing."""
        return DataProcessor(
            storage_manager, buffer_duration_minutes=1
        )  # 1 min for faster tests

    def test_init(self, storage_manager):
        """Test data processor initialization."""
        processor = DataProcessor(storage_manager, buffer_duration_minutes=5)

        assert processor.storage_manager == storage_manager
        assert processor.buffer_duration_minutes == 5
        assert processor.buffer_duration_seconds == 300
        assert processor.camera_buffers == {}
        assert processor.running is False
        assert processor.processing_thread is None

    def test_process_loudness_data_stores_raw_data(self, data_processor):
        """Test that raw loudness data is stored immediately."""
        # Process some data
        data_processor.process_loudness_data("camera1", -25.5, "dBFS")

        # Verify raw data was stored
        raw_data = data_processor.storage_manager.get_raw_loudness(
            camera_name="camera1"
        )
        assert len(raw_data) == 1
        assert raw_data[0]["camera_name"] == "camera1"
        assert raw_data[0]["loudness_value"] == -25.5
        assert raw_data[0]["metric_type"] == "dBFS"

    def test_process_loudness_data_adds_to_buffer(self, data_processor):
        """Test that dBFS data is added to in-memory buffer."""
        # Process some data
        data_processor.process_loudness_data("camera1", -25.5, "dBFS")

        # Check buffer
        assert "camera1" in data_processor.camera_buffers
        buffer_data = data_processor.camera_buffers["camera1"]
        assert len(buffer_data["buffer"]) == 1

        timestamp, value = buffer_data["buffer"][0]
        assert value == -25.5
        assert isinstance(timestamp, datetime)

    def test_process_loudness_data_ignores_non_dbfs(self, data_processor):
        """Test that non-dBFS data is stored but not buffered."""
        # Process RMS data
        data_processor.process_loudness_data("camera1", -25.5, "rms")

        # Verify raw data was stored
        raw_data = data_processor.storage_manager.get_raw_loudness(
            camera_name="camera1"
        )
        assert len(raw_data) == 1
        assert raw_data[0]["metric_type"] == "rms"

        # Verify buffer is empty (RMS not buffered)
        assert (
            "camera1" not in data_processor.camera_buffers
            or len(data_processor.camera_buffers["camera1"]["buffer"]) == 0
        )

    def test_buffer_cleanup_prevents_memory_leaks(self, data_processor):
        """Test that old data is removed from buffer to prevent memory leaks."""
        now = datetime.now()

        # Add data spanning more than 2x buffer duration (should trigger cleanup)
        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # Add old data
            mock_datetime.now.return_value = now - timedelta(minutes=3)
            data_processor.process_loudness_data("camera1", -20.0, "dBFS")

            # Add recent data (should trigger cleanup of old data)
            mock_datetime.now.return_value = now
            data_processor.process_loudness_data("camera1", -25.0, "dBFS")

        # Check that old data was cleaned up
        buffer_data = data_processor.camera_buffers["camera1"]
        # Should only have the recent data point, old one should be cleaned up
        assert len(buffer_data["buffer"]) == 1
        assert buffer_data["buffer"][0][1] == -25.0

        averages = data_processor.storage_manager.get_loudness_averages("camera1")
        assert len(averages) == 1
        assert averages[0]["average_loudness"] == -20.0
        assert averages[0]["sample_count"] == 1

    def test_handles_multiple_cameras_simultaneously(self, data_processor):
        """Test that multiple cameras can be handled simultaneously."""
        # Process data for multiple cameras
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")
        data_processor.process_loudness_data("camera2", -25.0, "dBFS")
        data_processor.process_loudness_data("camera3", -30.0, "dBFS")

        # Check that all cameras have separate buffers
        assert len(data_processor.camera_buffers) == 3
        assert "camera1" in data_processor.camera_buffers
        assert "camera2" in data_processor.camera_buffers
        assert "camera3" in data_processor.camera_buffers

        # Check that each buffer has correct data
        assert data_processor.camera_buffers["camera1"]["buffer"][0][1] == -20.0
        assert data_processor.camera_buffers["camera2"]["buffer"][0][1] == -25.0
        assert data_processor.camera_buffers["camera3"]["buffer"][0][1] == -30.0

        # Verify raw data was stored for all cameras
        cameras = data_processor.storage_manager.get_available_cameras()
        assert set(cameras) == {"camera1", "camera2", "camera3"}

    def test_calculates_and_stores_averages_automatically(self, data_processor):
        """Test that 10-minute averages are calculated and stored automatically."""
        now = datetime.now()

        # Add data points over time, then trigger average calculation
        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # Add data points
            for i in range(5):
                mock_datetime.now.return_value = now + timedelta(seconds=i * 10)
                data_processor.process_loudness_data("camera1", -20.0 - i, "dBFS")

            # Simulate time passing to trigger average calculation
            mock_datetime.now.return_value = now + timedelta(minutes=1, seconds=1)
            data_processor.process_loudness_data("camera1", -30.0, "dBFS")

        # Check that average was calculated and stored
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 1

        # Verify average calculation
        avg_data = averages[0]
        assert avg_data["camera_name"] == "camera1"
        assert avg_data["sample_count"] >= 5
        # Average should be around -22.0 ((-20 + -21 + -22 + -23 + -24) / 5)
        assert -25.0 <= avg_data["average_loudness"] <= -20.0

    def test_average_calculation_includes_sample_count(self, data_processor):
        """Test that average calculation includes sample count for accuracy."""
        now = datetime.now()

        # Add specific data points
        test_values = [-20.0, -22.0, -24.0]
        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            for i, value in enumerate(test_values):
                mock_datetime.now.return_value = now + timedelta(seconds=i * 10)
                data_processor.process_loudness_data("camera1", value, "dBFS")

            # Trigger average calculation
            mock_datetime.now.return_value = now + timedelta(minutes=1, seconds=1)
            data_processor.process_loudness_data("camera1", -26.0, "dBFS")

        # Verify average calculation includes correct sample count
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 1

        avg_data = averages[0]
        assert avg_data["sample_count"] >= 3
        # The average will include all data points in the buffer during the calculation period
        # Since we have a 1-minute buffer and trigger calculation after 1 minute,
        # it should include all our test values plus the trigger value
        assert (
            avg_data["average_loudness"] <= -20.0
        )  # Should be at least as low as our lowest value

    def test_background_processing_thread(self, data_processor):
        """Test background processing thread functionality."""
        # Start background processing
        data_processor.start_background_processing()
        assert data_processor.running is True
        assert data_processor.processing_thread is not None
        assert data_processor.processing_thread.is_alive()

        # Stop background processing
        data_processor.stop_background_processing()
        assert data_processor.running is False

        assert not data_processor.processing_thread.is_alive()

    def test_background_processing_averages_an_idle_camera(self, data_processor):
        first_sample = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
        storage = data_processor.storage_manager
        store_average = storage.store_loudness_average
        average_saved = threading.Event()

        def record_average(*args, **kwargs):
            store_average(*args, **kwargs)
            average_saved.set()

        with patch("mqtt_camera_loudness.data_processor.datetime") as clock:
            clock.now.return_value = first_sample
            data_processor.process_loudness_data("camera1", -25)

            clock.now.return_value = first_sample + timedelta(minutes=3)
            with patch.object(
                storage, "store_loudness_average", side_effect=record_average
            ):
                data_processor.start_background_processing()
                try:
                    assert average_saved.wait(timeout=2)
                finally:
                    data_processor.stop_background_processing()

        averages = storage.get_loudness_averages("camera1")
        assert len(averages) == 1
        midpoint = first_sample + timedelta(seconds=30)
        assert averages[0]["timestamp"] == midpoint.isoformat()
        assert averages[0]["average_loudness"] == -25

    def test_start_background_processing_already_running(self, data_processor):
        """Test starting background processing when already running."""
        # Start once
        data_processor.start_background_processing()
        first_thread = data_processor.processing_thread

        # Try to start again
        data_processor.start_background_processing()

        # Should be the same thread
        assert data_processor.processing_thread == first_thread

        # Cleanup
        data_processor.stop_background_processing()

    def test_get_buffer_status(self, data_processor):
        """Test getting buffer status for all cameras."""
        # Initially empty
        status = data_processor.get_buffer_status()
        assert status == {}

        # Add data for multiple cameras
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")
        data_processor.process_loudness_data("camera2", -25.0, "dBFS")

        # Check status
        status = data_processor.get_buffer_status()
        assert "camera1" in status
        assert "camera2" in status

        camera1_status = status["camera1"]
        assert camera1_status["buffer_size"] == 1
        assert camera1_status["oldest_data"] is not None
        assert camera1_status["newest_data"] is not None
        assert isinstance(camera1_status["oldest_data"], datetime)
        assert isinstance(camera1_status["newest_data"], datetime)

    def test_clear_camera_buffer(self, data_processor):
        """Test clearing buffer for specific camera."""
        # Add data for multiple cameras
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")
        data_processor.process_loudness_data("camera2", -25.0, "dBFS")

        # Clear one camera's buffer
        data_processor.clear_camera_buffer("camera1")

        # Check that only camera1's buffer was cleared
        assert len(data_processor.camera_buffers["camera1"]["buffer"]) == 0
        assert data_processor.camera_buffers["camera1"]["last_average_time"] is None
        assert len(data_processor.camera_buffers["camera2"]["buffer"]) == 1

    def test_clear_all_buffers(self, data_processor):
        """Test clearing all camera buffers."""
        # Add data for multiple cameras
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")
        data_processor.process_loudness_data("camera2", -25.0, "dBFS")

        # Clear all buffers
        data_processor.clear_all_buffers()

        # Check that all buffers were cleared
        for camera_name in data_processor.camera_buffers:
            assert len(data_processor.camera_buffers[camera_name]["buffer"]) == 0
            assert (
                data_processor.camera_buffers[camera_name]["last_average_time"] is None
            )

    def test_force_calculate_averages(self, data_processor):
        """Test forcing calculation of averages for all cameras."""
        # Add data for multiple cameras
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")
        data_processor.process_loudness_data("camera2", -25.0, "dBFS")

        # Force calculate averages
        data_processor.force_calculate_averages()

        # Check that averages were calculated for all cameras
        camera1_averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        camera2_averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera2"
        )

        assert len(camera1_averages) >= 1
        assert len(camera2_averages) >= 1
        assert camera1_averages[0]["average_loudness"] == -20.0
        assert camera2_averages[0]["average_loudness"] == -25.0

    def test_thread_safety(self, data_processor):
        """Test thread safety of data processing."""
        results = []
        errors = []

        def worker(camera_id):
            try:
                for i in range(10):
                    data_processor.process_loudness_data(
                        f"camera_{camera_id}", -20.0 - i, "dBFS"
                    )
                    time.sleep(
                        0.001
                    )  # Small delay to increase chance of race conditions
                results.append(True)
            except Exception as e:
                errors.append(e)

        # Start multiple threads
        threads = []
        for i in range(3):
            t = threading.Thread(target=worker, args=(i,))
            threads.append(t)
            t.start()

        # Wait for all threads
        for t in threads:
            t.join()

        # Check results
        assert len(errors) == 0
        assert len(results) == 3

        # Verify data was stored correctly
        cameras = data_processor.storage_manager.get_available_cameras()
        assert len(cameras) == 3

        # With 10-second throttling, each camera should have only 1 raw data point (the first one)
        # but all data points should be in the buffer for averaging
        for i in range(3):
            camera_data = data_processor.storage_manager.get_raw_loudness(
                camera_name=f"camera_{i}"
            )
            # Only first data point should be stored due to throttling
            assert len(camera_data) == 1

            # All 10 data points should be in buffer for averaging
            buffer_data = data_processor.camera_buffers[f"camera_{i}"]["buffer"]
            assert len(buffer_data) == 10

    def test_error_handling_in_process_loudness_data(self, data_processor):
        """Test error handling when processing loudness data."""
        # Mock storage manager to raise an exception
        data_processor.storage_manager.store_raw_loudness = Mock(
            side_effect=Exception("Storage error")
        )

        # This should not raise an exception (should be caught and logged)
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")

        # Buffer should still be empty since storage failed
        assert (
            "camera1" not in data_processor.camera_buffers
            or len(data_processor.camera_buffers["camera1"]["buffer"]) == 0
        )

    def test_background_processing_error_handling(self, data_processor):
        """Test error handling in background processing loop."""
        # Mock the average calculation to raise an exception
        original_method = data_processor._calculate_and_store_average
        data_processor._calculate_and_store_average = Mock(
            side_effect=Exception("Calculation error")
        )

        # Add some data
        data_processor.process_loudness_data("camera1", -20.0, "dBFS")

        # Start background processing
        data_processor.start_background_processing()

        # Let it run briefly
        time.sleep(0.1)

        # Should still be running despite the error
        assert data_processor.running is True

        # Cleanup
        data_processor.stop_background_processing()
        data_processor._calculate_and_store_average = original_method

    def test_buffer_duration_configuration(self):
        """Test that buffer duration is correctly configured."""
        storage_manager = Mock()

        # Test different buffer durations
        processor_5min = DataProcessor(storage_manager, buffer_duration_minutes=5)
        assert processor_5min.buffer_duration_minutes == 5
        assert processor_5min.buffer_duration_seconds == 300

        processor_15min = DataProcessor(storage_manager, buffer_duration_minutes=15)
        assert processor_15min.buffer_duration_minutes == 15
        assert processor_15min.buffer_duration_seconds == 900

    def test_data_processor_integration_with_storage(self, data_processor):
        """Integration test with actual storage operations."""
        now = datetime.now()

        # Process data over time
        test_data = [
            (now, "camera1", -20.0),
            (now + timedelta(seconds=30), "camera1", -22.0),
            (now + timedelta(seconds=60), "camera1", -24.0),
            (now + timedelta(seconds=90), "camera2", -18.0),
            (now + timedelta(seconds=120), "camera2", -19.0),
        ]

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            for timestamp, camera, value in test_data:
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data(camera, value, "dBFS")

            # Verify raw data storage
            raw_data = data_processor.storage_manager.get_raw_loudness()
            assert len(raw_data) == 5

            # Verify cameras are tracked
            cameras = data_processor.storage_manager.get_available_cameras()
            assert set(cameras) == {"camera1", "camera2"}

            # Force calculate averages - use the last timestamp for consistency
            mock_datetime.now.return_value = now + timedelta(seconds=120)
            data_processor.force_calculate_averages()

        # Verify averages were calculated
        averages = data_processor.storage_manager.get_loudness_averages()
        assert len(averages) >= 2  # At least one for each camera

    def test_timing_logic_with_correct_time_windows(self, data_processor):
        """Test that the timing logic uses correct time windows for averaging."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)  # Noon on Jan 1, 2025

        # Test data points spread over 90 seconds (1.5 minutes)
        test_data = [
            (base_time, -20.0),  # 12:00:00
            (base_time + timedelta(seconds=10), -21.0),  # 12:00:10
            (base_time + timedelta(seconds=20), -22.0),  # 12:00:20
            (base_time + timedelta(seconds=30), -23.0),  # 12:00:30
            (base_time + timedelta(seconds=40), -24.0),  # 12:00:40
            (base_time + timedelta(seconds=50), -25.0),  # 12:00:50
        ]

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # Add data points
            for timestamp, value in test_data:
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data("camera1", value, "dBFS")

            # Trigger average calculation after buffer duration (1 minute + 1 second)
            trigger_time = base_time + timedelta(seconds=61)
            mock_datetime.now.return_value = trigger_time
            data_processor.process_loudness_data("camera1", -26.0, "dBFS")

        # Verify average was calculated and includes all data points in the time window
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 1

        avg_data = averages[0]
        assert avg_data["camera_name"] == "camera1"

        # Should include all 6 data points from the first minute [12:00:00, 12:01:00)
        assert avg_data["sample_count"] == 6

        # Verify the average calculation: (-20 + -21 + -22 + -23 + -24 + -25) / 6 = -22.5
        expected_average = (-20.0 + -21.0 + -22.0 + -23.0 + -24.0 + -25.0) / 6
        assert abs(avg_data["average_loudness"] - expected_average) < 0.01

    def test_subsequent_averages_use_correct_periods(self, data_processor):
        """Test that subsequent averages use correct time periods."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # First batch of data points (minute 1)
            for i in range(3):
                timestamp = base_time + timedelta(seconds=i * 10)
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data("camera1", -20.0 - i, "dBFS")

            # Trigger first average
            first_trigger = base_time + timedelta(seconds=61)
            mock_datetime.now.return_value = first_trigger
            data_processor.process_loudness_data("camera1", -30.0, "dBFS")

            # Second batch of data points (minute 2)
            for i in range(4):
                timestamp = base_time + timedelta(seconds=70 + i * 10)
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data("camera1", -40.0 - i, "dBFS")

            # Trigger second average
            second_trigger = base_time + timedelta(seconds=121)
            mock_datetime.now.return_value = second_trigger
            data_processor.process_loudness_data("camera1", -50.0, "dBFS")

        # Verify we have two averages
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 2

        # First average should include the first 3 data points
        first_avg = averages[0]
        assert first_avg["sample_count"] == 3

        # Second average should include the period between first and second trigger
        second_avg = averages[1]
        assert (
            second_avg["sample_count"] >= 4
        )  # Should include the 4 data points + trigger point

    def test_time_window_boundaries_are_correct(self, data_processor):
        """Test that time window boundaries work correctly (inclusive start, exclusive end)."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # Add data points exactly at boundaries
            boundary_data = [
                (base_time, -20.0),  # Start boundary - should be included
                (
                    base_time + timedelta(seconds=30),
                    -25.0,
                ),  # Middle - should be included
                (
                    base_time + timedelta(seconds=60),
                    -30.0,
                ),  # End boundary - should NOT be included
            ]

            for timestamp, value in boundary_data:
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data("camera1", value, "dBFS")

            # Trigger average exactly at the 60-second mark
            mock_datetime.now.return_value = base_time + timedelta(seconds=60)
            data_processor.process_loudness_data("camera1", -35.0, "dBFS")

        # Verify average calculation
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 1

        avg_data = averages[0]
        # Should include only the first 2 data points (base_time and base_time+30s)
        # The point at base_time+60s should not be included as it's the end boundary
        assert avg_data["sample_count"] == 2

        # Average should be (-20 + -25) / 2 = -22.5
        expected_average = (-20.0 + -25.0) / 2
        assert abs(avg_data["average_loudness"] - expected_average) < 0.01

    def test_force_calculate_averages_with_correct_timing(self, data_processor):
        """Test that force_calculate_averages uses correct timing logic."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)

        # Add some data points without triggering automatic averages
        test_data = [
            (base_time, -20.0),
            (base_time + timedelta(seconds=15), -22.0),
            (base_time + timedelta(seconds=30), -24.0),
            (base_time + timedelta(seconds=45), -26.0),
        ]

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            for timestamp, value in test_data:
                mock_datetime.now.return_value = timestamp
                data_processor.process_loudness_data("camera1", value, "dBFS")

            # Force calculate averages at a specific time
            force_time = base_time + timedelta(seconds=50)
            mock_datetime.now.return_value = force_time
            data_processor.force_calculate_averages()

        # Verify average was calculated
        averages = data_processor.storage_manager.get_loudness_averages(
            camera_name="camera1"
        )
        assert len(averages) >= 1

        avg_data = averages[0]
        # Since this is the first average and no previous last_average_time exists,
        # it should look back one full buffer duration (60 seconds) from force_time
        # So it should include all 4 data points
        assert avg_data["sample_count"] == 4

        # Verify the average calculation
        expected_average = (-20.0 + -22.0 + -24.0 + -26.0) / 4
        assert abs(avg_data["average_loudness"] - expected_average) < 0.01

    def test_10_second_throttling_mechanism(self, data_processor):
        """Test that raw data storage is throttled to 10-second intervals."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # First data point - should always be stored
            mock_datetime.now.return_value = base_time
            data_processor.process_loudness_data("camera1", -20.0, "dBFS")

            # Data points within 10 seconds - should not be stored in raw data
            mock_datetime.now.return_value = base_time + timedelta(seconds=5)
            data_processor.process_loudness_data("camera1", -22.0, "dBFS")

            mock_datetime.now.return_value = base_time + timedelta(seconds=9)
            data_processor.process_loudness_data("camera1", -24.0, "dBFS")

            # Data point after 10 seconds - should be stored
            mock_datetime.now.return_value = base_time + timedelta(seconds=10)
            data_processor.process_loudness_data("camera1", -26.0, "dBFS")

            # Another data point within 10 seconds of the last stored - should not be stored
            mock_datetime.now.return_value = base_time + timedelta(seconds=15)
            data_processor.process_loudness_data("camera1", -28.0, "dBFS")

            # Data point after another 10 seconds - should be stored
            mock_datetime.now.return_value = base_time + timedelta(seconds=20)
            data_processor.process_loudness_data("camera1", -30.0, "dBFS")

        # Verify raw data storage - should only have 3 records (at 0s, 10s, 20s)
        raw_data = data_processor.storage_manager.get_raw_loudness(
            camera_name="camera1"
        )
        assert len(raw_data) == 3

        # Verify the stored values (DESC order due to recent data first optimization)
        stored_values = [record["loudness_value"] for record in raw_data]
        assert stored_values == [-30.0, -26.0, -20.0]

        # Verify all data points are still in buffer for averaging
        buffer_data = data_processor.camera_buffers["camera1"]["buffer"]
        assert len(buffer_data) == 6  # All data points should be in buffer

        # Verify buffer contains all values
        buffer_values = [value for _, value in buffer_data]
        assert buffer_values == [-20.0, -22.0, -24.0, -26.0, -28.0, -30.0]

    def test_throttling_per_camera_independence(self, data_processor):
        """Test that throttling works independently for each camera."""
        base_time = datetime(2025, 1, 1, 12, 0, 0)

        with patch("mqtt_camera_loudness.data_processor.datetime") as mock_datetime:
            # Store data for camera1
            mock_datetime.now.return_value = base_time
            data_processor.process_loudness_data("camera1", -20.0, "dBFS")

            # Store data for camera2 at the same time
            mock_datetime.now.return_value = base_time
            data_processor.process_loudness_data("camera2", -25.0, "dBFS")

            # Add more data within 10 seconds for both cameras
            mock_datetime.now.return_value = base_time + timedelta(seconds=5)
            data_processor.process_loudness_data("camera1", -22.0, "dBFS")
            data_processor.process_loudness_data("camera2", -27.0, "dBFS")

        # Each camera should have only 1 raw data record (throttled)
        camera1_raw = data_processor.storage_manager.get_raw_loudness(
            camera_name="camera1"
        )
        camera2_raw = data_processor.storage_manager.get_raw_loudness(
            camera_name="camera2"
        )

        assert len(camera1_raw) == 1
        assert len(camera2_raw) == 1

        # Verify correct values were stored
        assert camera1_raw[0]["loudness_value"] == -20.0
        assert camera2_raw[0]["loudness_value"] == -25.0

        # Verify both cameras have data in buffers
        assert len(data_processor.camera_buffers["camera1"]["buffer"]) == 2
        assert len(data_processor.camera_buffers["camera2"]["buffer"]) == 2

    def test_throttling_per_metric(self, data_processor):
        base_time = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
        with patch("mqtt_camera_loudness.data_processor.datetime") as clock:
            clock.now.return_value = base_time
            data_processor.process_loudness_data("camera1", 0.25, "rms")
            data_processor.process_loudness_data("camera1", -42, "dBFS")
            clock.now.return_value = base_time + timedelta(seconds=5)
            data_processor.process_loudness_data("camera1", 0.5, "rms")
            data_processor.process_loudness_data("camera1", -80, "dbfs")

        rows = data_processor.storage_manager.get_raw_loudness("camera1")
        assert {(row["metric_type"], row["loudness_value"]) for row in rows} == {
            ("rms", 0.25),
            ("dBFS", -42),
        }
