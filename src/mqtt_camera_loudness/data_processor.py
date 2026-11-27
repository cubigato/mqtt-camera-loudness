"""Data processor module for handling loudness data buffering and averaging."""

import logging
import math
import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from .metrics import LiveMetrics


class DataProcessor:
    """Processes loudness data from MQTT and manages averaging intervals."""

    def __init__(
        self,
        storage_manager,
        buffer_duration_minutes: int = 10,
        metrics: Optional[LiveMetrics] = None,
    ):
        """Initialize data processor.

        Args:
            storage_manager: Dashboard history backend
            buffer_duration_minutes: Duration in minutes for averaging intervals
            metrics: Live scraper readings
        """
        self.logger = logging.getLogger(__name__)
        self.storage_manager = storage_manager
        self.metrics = metrics
        self.buffer_duration_minutes = buffer_duration_minutes
        self.buffer_duration_seconds = buffer_duration_minutes * 60

        # In-memory buffers for each camera
        # Structure: {camera_name: {"buffer": deque, "last_average_time": datetime}}
        self.camera_buffers: Dict[str, Dict] = defaultdict(
            lambda: {"buffer": deque(), "last_average_time": None}
        )

        # Keep independent 10-second storage intervals per camera and metric.
        self.last_storage_times: Dict[str, Dict[str, datetime]] = defaultdict(dict)

        # Thread safety
        self.lock = threading.RLock()

        # Background processing
        self.running = False
        self._stop_processing = threading.Event()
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
            metric_key = metric_type.lower()
            if not math.isfinite(loudness_value):
                self.logger.warning(
                    "Ignoring non-finite %s reading for %s", metric_type, camera_name
                )
                return

            with self.lock:
                current_time = datetime.now(timezone.utc)
                if self.metrics is not None:
                    self.metrics.observe(
                        camera_name, metric_key, loudness_value, current_time
                    )

                # Check if we should store raw data (10-second throttling)
                should_store = self._should_store_raw_data(
                    camera_name, metric_key, current_time
                )

                if should_store:
                    # Store raw data with 10-second throttling
                    self.storage_manager.store_raw_loudness(
                        camera_name=camera_name,
                        timestamp=current_time,
                        loudness_value=loudness_value,
                        metric_type=metric_type,
                    )
                    self.last_storage_times[camera_name][metric_key] = current_time

                if metric_key == "dbfs":
                    # Finish the previous window before adding and pruning samples.
                    self._check_and_process_averages(camera_name, current_time)
                    self._add_to_buffer(camera_name, current_time, loudness_value)

                self.logger.debug(
                    f"Processed loudness data: {camera_name} = {loudness_value} {metric_type}"
                    f" (stored: {should_store})"
                )

        except Exception as e:
            self.logger.error(f"Error processing loudness data: {e}")

    def _should_store_raw_data(
        self, camera_name: str, metric_key: str, current_time: datetime
    ) -> bool:
        """Check if raw data should be stored based on 10-second throttling.

        Args:
            camera_name: Name of the camera
            metric_key: Lowercase name of the metric
            current_time: Current timestamp

        Returns:
            True if data should be stored, False otherwise
        """
        last_storage_time = self.last_storage_times[camera_name].get(metric_key)
        if last_storage_time is None:
            return True

        time_since_last_storage = (current_time - last_storage_time).total_seconds()

        return time_since_last_storage >= 10.0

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
        self._prune_buffer(buffer_data["buffer"], timestamp)

    def _prune_buffer(self, buffer, timestamp: datetime) -> None:
        # Remove old data points (older than buffer duration)
        cutoff_time = timestamp - timedelta(seconds=self.buffer_duration_seconds * 2)
        while buffer:
            buffer_timestamp = buffer[0][0]
            # Ensure buffer timestamp is timezone-aware for comparison
            if buffer_timestamp.tzinfo is None:
                buffer_timestamp = buffer_timestamp.replace(tzinfo=timezone.utc)
            if buffer_timestamp < cutoff_time:
                buffer.popleft()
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
        if last_average_time is None:
            buffer_data["last_average_time"] = current_time
            return

        # Ensure last_average_time is timezone-aware for comparison
        if last_average_time.tzinfo is None:
            last_average_time = last_average_time.replace(tzinfo=timezone.utc)

        period_end_time = last_average_time + timedelta(
            seconds=self.buffer_duration_seconds
        )
        if current_time >= period_end_time:
            self._calculate_and_store_average(
                camera_name, last_average_time, period_end_time
            )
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
        # Use <= for start_time to include data exactly at the start,
        # and < for end_time to exclude the end
        period_data = []
        for timestamp, value in buffer:
            # Convert timezone-naive timestamps to UTC for comparison
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            if start_time <= timestamp < end_time:
                period_data.append((timestamp, value))

        if not period_data:
            self.logger.debug(
                f"No data in averaging period [{start_time}, {end_time}) for camera {camera_name}"
            )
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

        self._stop_processing.clear()
        self.running = True
        self.processing_thread = threading.Thread(
            target=self._background_processing_loop, daemon=True
        )
        self.processing_thread.start()
        self.logger.info("Background processing started")

    def stop_background_processing(self) -> None:
        """Stop background processing thread."""
        if not self.running:
            return

        self.running = False
        self._stop_processing.set()
        if self.processing_thread is not None:
            self.processing_thread.join()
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
        while not self._stop_processing.is_set():
            wait_seconds = self.processing_interval
            try:
                with self.lock:
                    current_time = datetime.now(timezone.utc)
                    for camera_name, buffer_data in self.camera_buffers.items():
                        if buffer_data["buffer"]:
                            self._check_and_process_averages(camera_name, current_time)
                            self._prune_buffer(buffer_data["buffer"], current_time)
            except Exception as e:
                self.logger.error(f"Error in background processing: {e}")
                wait_seconds = max(60, self.processing_interval * 2)
            self._stop_processing.wait(wait_seconds)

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
                    "last_storage_time": max(
                        self.last_storage_times.get(camera_name, {}).values(),
                        default=None,
                    ),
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
            self.last_storage_times.pop(camera_name, None)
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
            # Also clear all storage throttling timestamps
            self.last_storage_times.clear()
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
                        period_start_time = current_time - timedelta(
                            seconds=self.buffer_duration_seconds
                        )
                        period_end_time = current_time
                    else:
                        # Ensure last_average_time is timezone-aware
                        if last_average_time.tzinfo is None:
                            last_average_time = last_average_time.replace(
                                tzinfo=timezone.utc
                            )
                        # For subsequent averages, use the period since the last average
                        period_start_time = last_average_time
                        period_end_time = current_time

                    self._calculate_and_store_average(
                        camera_name, period_start_time, period_end_time
                    )
                    buffer_data["last_average_time"] = current_time
        self.logger.info("Forced calculation of averages for all cameras")
