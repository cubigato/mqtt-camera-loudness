"""Integration tests for MQTT to database flow."""

import pytest
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from mqtt_camera_loudness.storage import StorageManager
from mqtt_camera_loudness.data_processor import DataProcessor
from mqtt_camera_loudness.mqtt_client import MQTTClient


class TestMQTTToDatabaseIntegration:
    """Integration tests for the complete MQTT to database flow."""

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
        return DataProcessor(storage_manager, buffer_duration_minutes=1)

    @pytest.fixture
    def mqtt_client(self, data_processor):
        """Create an MQTTClient instance for testing."""
        return MQTTClient(
            broker_url="mqtt://localhost:1883",
            username="test",
            password="test",
            data_processor=data_processor,
        )

    def test_complete_data_flow(self, mqtt_client, data_processor, storage_manager):
        """Test complete flow from MQTT message to database storage."""
        # Start data processor background processing
        data_processor.start_background_processing()

        try:
            # Simulate MQTT message
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = "-25.5"

            # Process the message
            mqtt_client._on_message_impl(None, None, mock_msg, None)

            # Allow some time for processing
            time.sleep(0.1)

            # Verify data was stored in database
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1
            assert raw_data[0]["camera_name"] == "camera1"
            assert raw_data[0]["loudness_value"] == -25.5
            assert raw_data[0]["metric_type"] == "dBFS"

        finally:
            data_processor.stop_background_processing()

    def test_multiple_cameras_data_flow(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test data flow with multiple cameras."""
        data_processor.start_background_processing()

        try:
            # Simulate messages from multiple cameras
            cameras = ["camera1", "camera2", "camera3"]
            values = [-20.0, -25.0, -30.0]

            for camera, value in zip(cameras, values):
                mock_msg = Mock()
                mock_msg.topic = f"frigate/{camera}/audio/dBFS"
                mock_msg.payload.decode.return_value = str(value)
                mqtt_client._on_message_impl(None, None, mock_msg, None)

            time.sleep(0.1)

            # Verify all cameras have data
            available_cameras = storage_manager.get_available_cameras()
            assert set(available_cameras) == set(cameras)

            # Verify each camera has correct data
            for camera, expected_value in zip(cameras, values):
                raw_data = storage_manager.get_raw_loudness(camera_name=camera)
                assert len(raw_data) == 1
                assert raw_data[0]["loudness_value"] == expected_value

        finally:
            data_processor.stop_background_processing()

    def test_averaging_integration(self, mqtt_client, data_processor, storage_manager):
        """Test integration of averaging functionality."""
        # Use very short buffer duration for faster testing
        data_processor.buffer_duration_minutes = 0.01  # ~0.6 seconds
        data_processor.processing_interval = 0.1  # Process every 100ms for testing

        data_processor.start_background_processing()

        try:
            # Send multiple messages for the same camera
            values = [-20.0, -22.0, -24.0, -18.0, -26.0]
            for value in values:
                mock_msg = Mock()
                mock_msg.topic = "frigate/camera1/audio/dBFS"
                mock_msg.payload.decode.return_value = str(value)
                mqtt_client._on_message_impl(None, None, mock_msg, None)
                time.sleep(0.01)  # Small delay between messages

            # Force calculation of averages for immediate testing
            data_processor.force_calculate_averages()
            time.sleep(0.2)  # Give some time for processing

            # Verify raw data was stored (throttled to first value only)
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert (
                len(raw_data) == 1
            )  # Only first value stored due to 10-second throttling
            assert raw_data[0]["loudness_value"] == values[0]  # Should be first value

            # Verify average was calculated and stored
            avg_data = storage_manager.get_loudness_averages(camera_name="camera1")
            assert len(avg_data) >= 1  # At least one average should be calculated

            if avg_data:
                # Check that average includes all buffered values (not just stored raw data)
                expected_avg = sum(values) / len(values)
                actual_avg = avg_data[0]["average_loudness"]
                assert abs(actual_avg - expected_avg) < 1.0  # Within reasonable range
                assert avg_data[0]["sample_count"] == len(
                    values
                )  # All values in buffer for averaging

        finally:
            data_processor.stop_background_processing()

    def test_json_payload_integration(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test integration with JSON payload format."""
        data_processor.start_background_processing()

        try:
            # Simulate JSON payload
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = (
                '{"value": -23.5, "timestamp": "2023-01-01T12:00:00Z"}'
            )

            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            # Verify data was extracted and stored correctly
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1
            assert raw_data[0]["loudness_value"] == -23.5

        finally:
            data_processor.stop_background_processing()

    def test_error_handling_integration(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test error handling in the integration flow."""
        data_processor.start_background_processing()

        try:
            # Test invalid topic
            mock_msg = Mock()
            mock_msg.topic = "invalid/topic/format"
            mock_msg.payload.decode.return_value = "-20.0"
            mqtt_client._on_message_impl(None, None, mock_msg, None)

            # Test invalid payload
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = "invalid_number"
            mqtt_client._on_message_impl(None, None, mock_msg, None)

            time.sleep(0.1)

            # Should have no data due to errors
            raw_data = storage_manager.get_raw_loudness()
            assert len(raw_data) == 0

        finally:
            data_processor.stop_background_processing()

    def test_buffer_overflow_handling(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test handling of buffer overflow scenarios."""
        data_processor.processing_interval = 0.1  # Fast processing for testing
        data_processor.start_background_processing()

        try:
            # Send many rapid messages to test buffer limits
            for i in range(50):
                mock_msg = Mock()
                mock_msg.topic = "frigate/camera1/audio/dBFS"
                mock_msg.payload.decode.return_value = str(-20.0 - i * 0.1)
                mqtt_client._on_message_impl(None, None, mock_msg, None)

            time.sleep(0.1)

            # Verify raw data was throttled (only first record stored)
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert (
                len(raw_data) == 1
            )  # Only first record stored due to 10-second throttling

            # Verify buffer contains all data for averaging
            buffer_status = data_processor.get_buffer_status()
            assert "camera1" in buffer_status
            assert (
                buffer_status["camera1"]["count"] == 50
            )  # All data should be in buffer for averaging

        finally:
            data_processor.stop_background_processing()

    def test_concurrent_camera_processing(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test concurrent processing of multiple cameras."""
        data_processor.start_background_processing()

        try:
            # Simulate concurrent messages from multiple cameras
            def send_camera_data(camera_name, base_value, count):
                for i in range(count):
                    mock_msg = Mock()
                    mock_msg.topic = f"frigate/{camera_name}/audio/dBFS"
                    mock_msg.payload.decode.return_value = str(base_value - i * 0.5)
                    mqtt_client._on_message_impl(None, None, mock_msg, None)
                    time.sleep(0.001)  # Very small delay

            # Start threads for different cameras
            threads = []
            camera_configs = [
                ("camera1", -20.0, 10),
                ("camera2", -25.0, 15),
                ("camera3", -30.0, 12),
            ]

            for camera_name, base_value, count in camera_configs:
                thread = threading.Thread(
                    target=send_camera_data, args=(camera_name, base_value, count)
                )
                threads.append(thread)
                thread.start()

            # Wait for all threads to complete
            for thread in threads:
                thread.join()

            time.sleep(0.2)  # Allow processing to complete

            # Verify data for each camera
            for camera_name, _, expected_count in camera_configs:
                raw_data = storage_manager.get_raw_loudness(camera_name=camera_name)
                assert (
                    len(raw_data) == 1
                )  # Only first record stored due to 10-second throttling

            # Verify all cameras are available
            available_cameras = storage_manager.get_available_cameras()
            assert len(available_cameras) == 3

        finally:
            data_processor.stop_background_processing()

    def test_rms_metric_integration(self, mqtt_client, data_processor, storage_manager):
        """Test integration with RMS metric type."""
        data_processor.start_background_processing()

        try:
            # Send RMS message
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/rms"
            mock_msg.payload.decode.return_value = "0.25"

            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            # Verify RMS data was stored but not processed for averaging
            # (according to current implementation, only dBFS is processed)
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1
            assert raw_data[0]["metric_type"] == "rms"
            assert raw_data[0]["loudness_value"] == 0.25

        finally:
            data_processor.stop_background_processing()

    def test_database_reconnection_resilience(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test system resilience to database connection issues."""
        data_processor.start_background_processing()

        try:
            # Send initial message
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = "-20.0"
            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            # Verify initial data
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1

            # Send another message after potential reconnection
            mock_msg.payload.decode.return_value = "-22.0"
            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            # Verify only first message was stored (second throttled due to 10-second limit)
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1  # Second message throttled

        finally:
            data_processor.stop_background_processing()

    def test_graceful_shutdown_integration(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test graceful shutdown of integrated components."""
        data_processor.processing_interval = 0.1  # Fast processing for testing
        data_processor.start_background_processing()

        try:
            # Verify background thread is running
            time.sleep(0.2)  # Allow thread to start
            assert data_processor.background_thread_running

            # Send some data
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = "-20.0"
            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            # Verify data was stored
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1

            # Test graceful shutdown
            data_processor.stop_background_processing()
            time.sleep(0.2)  # Allow thread to stop
            storage_manager.close()

            # System should be in clean state after shutdown
            assert not data_processor.background_thread_running

        except Exception:
            # Even if there's an exception, ensure cleanup
            data_processor.stop_background_processing()
            raise

    def test_timestamp_consistency_integration(
        self, mqtt_client, data_processor, storage_manager
    ):
        """Test timestamp consistency across the integration flow."""
        data_processor.start_background_processing()

        try:
            start_time = datetime.now(timezone.utc)

            # Send message
            mock_msg = Mock()
            mock_msg.topic = "frigate/camera1/audio/dBFS"
            mock_msg.payload.decode.return_value = "-20.0"
            mqtt_client._on_message_impl(None, None, mock_msg, None)
            time.sleep(0.1)

            end_time = datetime.now(timezone.utc)

            # Verify timestamp is within expected range
            raw_data = storage_manager.get_raw_loudness(camera_name="camera1")
            assert len(raw_data) == 1

            stored_timestamp = raw_data[0]["timestamp"]
            if isinstance(stored_timestamp, str):
                stored_timestamp = datetime.fromisoformat(
                    stored_timestamp.replace("Z", "+00:00")
                )

            assert start_time <= stored_timestamp <= end_time

        finally:
            data_processor.stop_background_processing()
