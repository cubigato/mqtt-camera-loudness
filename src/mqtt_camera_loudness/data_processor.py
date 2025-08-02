"""Data processor module for handling loudness data buffering and averaging."""

import logging
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional


class DataProcessor:
    """Processes loudness data from MQTT and manages averaging intervals."""

    def __init__(self, storage_manager, buffer_duration_minutes: int = 10):
        """Initialize data processor.

        Args:
            storage_manager: Storage manager instance for database operations
            buffer_duration_minutes: Duration in minutes for averaging intervals
        """
        self.logger = logging.getLogger(__name__)
        self.storage_manager = storage_manager
        self.buffer_duration_minutes = buffer_duration_minutes
        self.buffer_duration_seconds = buffer_duration_minutes * 60

        # In-memory buffers for each camera
        # Structure: {camera_name: {"buffer": deque, "last_average_time": datetime}}
        self.camera_buffers: Dict[str, Dict] = defaultdict(
            lambda: {"buffer": deque(), "last_average_time": None}
        )

        # Thread safety
        self.lock = threading.RLock()

        # Background processing
        self.running = False
        self.processing_thread: Optional[threading.Thread] = None
        self.processing_interval = 30  # seconds between background processing cycles

        self.logger.info(
            f"Data processor initialized with {buffer_duration_minutes}min intervals"
        )

    def process_loudness_data(
        self, camera_name: str, loudness_value: float, metric_type: str = "dBFS"
    ) -> None:
        """Process incoming loudness data.

        Args:
            camera_name: Name of the camera
            loudness_value: Loudness value in dBFS or RMS
            metric_type: Type of metric (dBFS or rms)
        """
        try:
            current_time = datetime.now(timezone.utc)

            with self.lock:
                # Store raw data immediately
                self.storage_manager.store_raw_loudness(
                    camera_name=camera_name,
                    timestamp=current_time,
                    loudness_value=loudness_value,
                    metric_type=metric_type,
                )

                # Add to buffer for averaging (only process dBFS for now)
                if metric_type.lower() == "dbfs":
                    self._add_to_buffer(camera_name, current_time, loudness_value)
                    self._check_and_process_averages(camera_name, current_time)

                self.logger.debug(
                    f"Processed loudness data: {camera_name} = {loudness_value} {metric_type}"
                )

        except Exception as e:
            self.logger.error(f"Error processing loudness data: {e}")

    def _add_to_buffer(
        self, camera_name: str, timestamp: datetime, loudness_value: float
    ) -> None:
        """Add data point to camera buffer.

        Args:
            camera_name: Name of the camera
            timestamp: Timestamp of the measurement
            loudness_value: Loudness value
        """
        # Ensure timestamp is timezone-aware (convert to UTC if naive)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        buffer_data = self.camera_buffers[camera_name]
        buffer_data["buffer"].append((timestamp, loudness_value))

        # Remove old data points (older than buffer duration)
        cutoff_time = timestamp - timedelta(seconds=self.buffer_duration_seconds * 2)
        while buffer_data["buffer"]:
            buffer_timestamp = buffer_data["buffer"][0][0]
            # Ensure buffer timestamp is timezone-aware for comparison
            if buffer_timestamp.tzinfo is None:
                buffer_timestamp = buffer_timestamp.replace(tzinfo=timezone.utc)
            if buffer_timestamp < cutoff_time:
                buffer_data["buffer"].popleft()
            else:
                break

    def _check_and_process_averages(
        self, camera_name: str, current_time: datetime
    ) -> None:
        """Check if it's time to calculate and store averages.

        Args:
            camera_name: Name of the camera
            current_time: Current timestamp
        """
        # Ensure current_time is timezone-aware
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)

        buffer_data = self.camera_buffers[camera_name]
        last_average_time = buffer_data["last_average_time"]

        # Ensure last_average_time is timezone-aware for comparison
        if last_average_time is not None and last_average_time.tzinfo is None:
            last_average_time = last_average_time.replace(tzinfo=timezone.utc)

        # Check if we need to calculate a new average
        if (
            last_average_time is None
            or (current_time - last_average_time).total_seconds()
            >= self.buffer_duration_seconds
        ):
            # Calculate start and end times for the averaging period
            if last_average_time is None:
                # For the first average, use a full buffer period back from current time
                period_end_time = current_time
                period_start_time = current_time - timedelta(seconds=self.buffer_duration_seconds)
            else:
                # For subsequent averages, use the period since the last average
                period_start_time = last_average_time
                period_end_time = current_time

            self._calculate_and_store_average(camera_name, period_start_time, period_end_time)
            buffer_data["last_average_time"] = current_time

    def _calculate_and_store_average(
        self, camera_name: str, start_time: datetime, end_time: datetime
    ) -> None:
        """Calculate average for the specified time period and store it.

        Args:
            camera_name: Name of the camera
            start_time: Start time for the averaging period
            end_time: End time for the averaging period
        """
        # Ensure timestamps are timezone-aware
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)

        buffer_data = self.camera_buffers[camera_name]
        buffer = buffer_data["buffer"]

        if not buffer:
            self.logger.debug(f"No data in buffer for camera {camera_name}")
            return

        # Filter data points within the averaging period
        # Use <= for start_time to include data exactly at the start, and < for end_time to exclude the end
        period_data = []
        for timestamp, value in buffer:
            # Convert timezone-naive timestamps to UTC for comparison
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            if start_time <= timestamp < end_time:
                period_data.append((timestamp, value))

        if not period_data:
            self.logger.debug(f"No data in averaging period [{start_time}, {end_time}) for camera {camera_name}")
            return

        # Calculate average
        values = [value for _, value in period_data]
        average_loudness = sum(values) / len(values)
        sample_count = len(values)

        # Use the middle timestamp of the period as the representative timestamp
        period_duration = (end_time - start_time).total_seconds()
        average_timestamp = start_time + timedelta(seconds=period_duration / 2)

        try:
            # Store the average
            self.storage_manager.store_loudness_average(
                camera_name=camera_name,
                timestamp=average_timestamp,
                average_loudness=average_loudness,
                sample_count=sample_count,
            )

            self.logger.info(
                f"Calculated {self.buffer_duration_minutes}min average for {camera_name}: "
                f"{average_loudness:.2f} dBFS (from {sample_count} samples)"
            )

        except Exception as e:
            self.logger.error(f"Error storing average for {camera_name}: {e}")

    def start_background_processing(self) -> None:
        """Start background processing thread for calculating averages."""
        if self.running:
            self.logger.warning("Background processing already running")
            return

        self.running = True
        self.processing_thread = threading.Thread(
            target=self._background_processing_loop, daemon=True
        )
        self.processing_thread.start()
        self.logger.info("Background processing started")
        self.logger.info("Started background processing thread")

    def stop_background_processing(self) -> None:
        """Stop background processing thread."""
        if not self.running:
            return

        self.running = False
        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join(timeout=5.0)
        self.logger.info("Background processing stopped")

    @property
    def background_thread_running(self) -> bool:
        """Check if background processing thread is running."""
        return (
            self.running 
            and self.processing_thread is not None 
            and self.processing_thread.is_alive()
        )

    def _background_processing_loop(self) -> None:
        """Background processing loop for periodic maintenance tasks."""
        while self.running:
            try:
                # Process any pending averages for cameras that haven't received data recently
                current_time = datetime.now(timezone.utc)
                with self.lock:
                    for camera_name, buffer_data in self.camera_buffers.items():
                        last_average_time = buffer_data["last_average_time"]
                        if (
                            buffer_data["buffer"]
                            and last_average_time
                            and (current_time - last_average_time).total_seconds()
                            >= self.buffer_duration_seconds
                        ):
                            # Ensure last_average_time is timezone-aware
                            if last_average_time.tzinfo is None:
                                last_average_time = last_average_time.replace(tzinfo=timezone.utc)

                            period_start_time = last_average_time
                            period_end_time = current_time
                            self._calculate_and_store_average(camera_name, period_start_time, period_end_time)
                            buffer_data["last_average_time"] = current_time

                # Sleep for a reasonable interval
                time.sleep(self.processing_interval)

            except Exception as e:
                self.logger.error(f"Error in background processing: {e}")
                time.sleep(max(60, self.processing_interval * 2))  # Wait longer on error

    def get_buffer_status(self) -> Dict[str, Dict]:
        """Get current buffer status for all cameras.

        Returns:
            Dictionary with buffer status for each camera
        """
        with self.lock:
            status = {}
            for camera_name, buffer_data in self.camera_buffers.items():
                buffer = buffer_data["buffer"]
                buffer_len = len(buffer)
                status[camera_name] = {
                    "buffer_size": buffer_len,
                    "count": buffer_len,  # Alias for test compatibility
                    "last_average_time": buffer_data["last_average_time"],
                    "oldest_data": buffer[0][0] if buffer else None,
                    "newest_data": buffer[-1][0] if buffer else None,
                }
            return status

    def clear_camera_buffer(self, camera_name: str) -> None:
        """Clear buffer for a specific camera.

        Args:
            camera_name: Name of the camera
        """
        with self.lock:
            if camera_name in self.camera_buffers:
                self.camera_buffers[camera_name]["buffer"].clear()
                self.camera_buffers[camera_name]["last_average_time"] = None
                self.logger.info(f"Cleared buffer for camera {camera_name}")

    def clear_all_buffers(self) -> None:
        """Clear all camera buffers."""
        with self.lock:
            for camera_name in self.camera_buffers:
                self.camera_buffers[camera_name]["buffer"].clear()
                self.camera_buffers[camera_name]["last_average_time"] = None
            self.logger.info("Cleared all camera buffers")

    def force_calculate_averages(self) -> None:
        """Force calculation of averages for all cameras."""
        current_time = datetime.now(timezone.utc)
        with self.lock:
            for camera_name, buffer_data in self.camera_buffers.items():
                if buffer_data["buffer"]:
                    last_average_time = buffer_data["last_average_time"]
                    if last_average_time is None:
                        # For the first average, use a full buffer period back from current time
                        period_start_time = current_time - timedelta(seconds=self.buffer_duration_seconds)
                        period_end_time = current_time
                    else:
                        # Ensure last_average_time is timezone-aware
                        if last_average_time.tzinfo is None:
                            last_average_time = last_average_time.replace(tzinfo=timezone.utc)
                        # For subsequent averages, use the period since the last average
                        period_start_time = last_average_time
                        period_end_time = current_time

                    self._calculate_and_store_average(camera_name, period_start_time, period_end_time)
                    buffer_data["last_average_time"] = current_time
        self.logger.info("Forced calculation of averages for all cameras")
