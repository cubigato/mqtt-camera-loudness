"""Tests for storage module."""

import pytest
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from mqtt_camera_loudness.storage import StorageManager


class TestStorageManager:
    """Test cases for StorageManager class."""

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

    def test_init(self, temp_db):
        """Test storage manager initialization."""
        storage = StorageManager(temp_db)
        assert storage.database_path == Path(temp_db)
        assert Path(temp_db).exists()

    def test_database_schema_creation(self, storage_manager):
        """Test that database tables and indexes are created."""
        with storage_manager._get_connection() as conn:
            cursor = conn.cursor()

            # Check tables exist
            cursor.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type='table' AND name IN ('loudness_raw',
                'loudness_averages', 'schema_version')
            """
            )
            tables = [row[0] for row in cursor.fetchall()]

            assert "loudness_raw" in tables
            assert "loudness_averages" in tables
            assert "schema_version" in tables

            # Check indexes exist
            cursor.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type='index' AND name LIKE 'idx_%'
            """
            )
            indexes = [row[0] for row in cursor.fetchall()]

            assert len(indexes) >= 4  # Should have at least 4 indexes

    def test_store_raw_loudness(self, storage_manager):
        """Test storing raw loudness data."""
        timestamp = datetime.now()

        storage_manager.store_raw_loudness(
            camera_name="test_camera",
            timestamp=timestamp,
            loudness_value=-25.5,
            metric_type="dBFS",
        )

        # Verify data was stored
        data = storage_manager.get_raw_loudness(camera_name="test_camera")
        assert len(data) == 1
        assert data[0]["camera_name"] == "test_camera"
        assert data[0]["loudness_value"] == -25.5
        assert data[0]["metric_type"] == "dBFS"

    def test_store_loudness_average(self, storage_manager):
        """Test storing loudness averages."""
        timestamp = datetime.now()

        storage_manager.store_loudness_average(
            camera_name="test_camera",
            timestamp=timestamp,
            average_loudness=-20.0,
            sample_count=100,
        )

        # Verify data was stored
        data = storage_manager.get_loudness_averages(camera_name="test_camera")
        assert len(data) == 1
        assert data[0]["camera_name"] == "test_camera"
        assert data[0]["average_loudness"] == -20.0
        assert data[0]["sample_count"] == 100

    def test_get_raw_loudness_with_filters(self, storage_manager):
        """Test retrieving raw loudness data with filters."""
        now = datetime.now()

        # Store test data
        for i in range(5):
            storage_manager.store_raw_loudness(
                camera_name=f"camera_{i % 2}",  # camera_0 and camera_1
                timestamp=now - timedelta(hours=i),
                loudness_value=-20.0 - i,
                metric_type="dBFS",
            )

        # Test camera filter
        camera_0_data = storage_manager.get_raw_loudness(camera_name="camera_0")
        assert len(camera_0_data) == 3  # Records 0, 2, 4

        camera_1_data = storage_manager.get_raw_loudness(camera_name="camera_1")
        assert len(camera_1_data) == 2  # Records 1, 3

        # Test time range filter
        start_time = now - timedelta(hours=2)
        recent_data = storage_manager.get_raw_loudness(start_time=start_time)
        assert len(recent_data) == 3  # Records 0, 1, 2

        # Test limit
        limited_data = storage_manager.get_raw_loudness(limit=2)
        assert len(limited_data) == 2

    def test_get_loudness_averages_with_filters(self, storage_manager):
        """Test retrieving loudness averages with filters."""
        now = datetime.now()

        # Store test data
        for i in range(3):
            storage_manager.store_loudness_average(
                camera_name=f"camera_{i % 2}",
                timestamp=now - timedelta(hours=i),
                average_loudness=-15.0 - i,
                sample_count=50 + i,
            )

        # Test camera filter
        camera_0_data = storage_manager.get_loudness_averages(camera_name="camera_0")
        assert len(camera_0_data) == 2  # Records 0, 2

        # Test time range
        start_time = now - timedelta(hours=1)
        recent_data = storage_manager.get_loudness_averages(start_time=start_time)
        assert len(recent_data) == 2  # Records 0, 1

    def test_get_available_cameras(self, storage_manager):
        """Test getting list of available cameras."""
        # Initially no cameras
        cameras = storage_manager.get_available_cameras()
        assert cameras == []

        # Add some data
        timestamp = datetime.now()
        storage_manager.store_raw_loudness("camera_a", timestamp, -20.0)
        storage_manager.store_raw_loudness("camera_b", timestamp, -25.0)
        storage_manager.store_raw_loudness("camera_a", timestamp, -22.0)  # Duplicate

        cameras = storage_manager.get_available_cameras()
        assert set(cameras) == {"camera_a", "camera_b"}
        assert len(cameras) == 2

    def test_get_data_statistics(self, storage_manager):
        """Test getting data statistics."""
        now = datetime.now()

        # Store some test data
        for i in range(5):
            storage_manager.store_raw_loudness(
                camera_name="test_camera",
                timestamp=now - timedelta(minutes=i),
                loudness_value=-20.0 - i,
            )

        storage_manager.store_loudness_average(
            camera_name="test_camera",
            timestamp=now,
            average_loudness=-22.0,
            sample_count=100,
        )

        stats = storage_manager.get_data_statistics()

        assert "raw_data" in stats
        assert "averaged_data" in stats

        raw_stats = stats["raw_data"]
        assert raw_stats["count"] == 5
        assert raw_stats["avg_loudness"] == -22.0  # -20, -21, -22, -23, -24
        assert raw_stats["min_loudness"] == -24.0
        assert raw_stats["max_loudness"] == -20.0

        avg_stats = stats["averaged_data"]
        assert avg_stats["count"] == 1
        assert avg_stats["avg_loudness"] == -22.0
        assert avg_stats["total_samples"] == 100

    def test_cleanup_old_data(self, storage_manager):
        """Test cleaning up old data."""
        now = datetime.now()

        # Store data with different ages
        old_timestamp = now - timedelta(days=35)  # Older than 30 days
        recent_timestamp = now - timedelta(days=15)  # Within 30 days

        # Store old data
        storage_manager.store_raw_loudness("camera1", old_timestamp, -20.0)
        storage_manager.store_loudness_average("camera1", old_timestamp, -20.0, 100)

        # Store recent data
        storage_manager.store_raw_loudness("camera1", recent_timestamp, -25.0)
        storage_manager.store_loudness_average("camera1", recent_timestamp, -25.0, 100)

        assert storage_manager.cleanup_old_data(retention_days=0) == 0

        # Cleanup with 30-day retention
        deleted_count = storage_manager.cleanup_old_data(retention_days=30)
        assert deleted_count == 2  # Should delete 2 old records

        # Verify only recent data remains
        raw_data = storage_manager.get_raw_loudness()
        avg_data = storage_manager.get_loudness_averages()

        assert len(raw_data) == 1
        assert len(avg_data) == 1
        assert raw_data[0]["loudness_value"] == -25.0
        assert avg_data[0]["average_loudness"] == -25.0

    def test_cleanup_preserves_newer_legacy_rows_on_cutoff_day(self, storage_manager):
        cutoff = datetime(2025, 8, 1, 23, tzinfo=timezone.utc)
        expired = (cutoff - timedelta(seconds=1)).astimezone(
            timezone(timedelta(hours=2))
        )
        legacy_row = (cutoff + timedelta(seconds=1)).replace(tzinfo=None)

        storage_manager.store_raw_loudness("camera1", expired, -20.0)
        storage_manager.store_loudness_average("camera1", expired, -20.0, 1)
        with storage_manager._get_connection() as conn:
            conn.execute(
                "INSERT INTO loudness_raw (camera_name, timestamp, loudness_value) "
                "VALUES (?, ?, ?)",
                ("camera1", legacy_row.isoformat(sep=" "), -25.0),
            )
            conn.commit()
        storage_manager.store_loudness_average("camera1", cutoff, -25.0, 1)

        with patch("mqtt_camera_loudness.storage.datetime") as clock:
            clock.now.return_value = cutoff + timedelta(days=30)
            assert storage_manager.cleanup_old_data(retention_days=30) == 2

        assert [
            row["loudness_value"] for row in storage_manager.get_raw_loudness()
        ] == [-25.0]
        assert [
            row["average_loudness"] for row in storage_manager.get_loudness_averages()
        ] == [-25.0]

    def test_get_database_info(self, storage_manager):
        """Test getting database information."""
        info = storage_manager.get_database_info()

        assert "database_path" in info
        assert "database_exists" in info
        assert "database_size_bytes" in info
        assert "tables" in info
        assert "table_counts" in info

        assert info["database_exists"] is True
        assert info["database_size_bytes"] > 0
        assert "loudness_raw" in info["tables"]
        assert "loudness_averages" in info["tables"]

    def test_vacuum_database(self, storage_manager):
        """Test database vacuum operation."""
        # Add some data
        timestamp = datetime.now()
        storage_manager.store_raw_loudness("test", timestamp, -20.0)

        # Vacuum should not raise an error
        storage_manager.vacuum_database()

    def test_connection_context_manager(self, storage_manager):
        """Test database connection context manager."""
        with storage_manager._get_connection() as conn:
            assert isinstance(conn, sqlite3.Connection)
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            assert result[0] == 1

    def test_thread_safety(self, storage_manager):
        """Test basic thread safety with lock."""
        import threading

        results = []
        errors = []

        def worker():
            try:
                timestamp = datetime.now()
                storage_manager.store_raw_loudness(
                    f"camera_{threading.current_thread().ident}", timestamp, -20.0
                )
                results.append(True)
            except Exception as e:
                errors.append(e)

        # Start multiple threads
        threads = []
        for i in range(5):
            t = threading.Thread(target=worker)
            threads.append(t)
            t.start()

        # Wait for all threads
        for t in threads:
            t.join()

        # Check results
        assert len(errors) == 0
        assert len(results) == 5

        # Verify data was stored
        cameras = storage_manager.get_available_cameras()
        assert len(cameras) == 5

    def test_error_handling(self, storage_manager):
        """Test error handling for invalid operations."""
        # Test with invalid timestamp (this should work with SQLite's flexibility)
        # But we can test other error conditions

        # Close the database connection and try to use it
        storage_manager.close()

        # Operations should still work because we create new connections
        timestamp = datetime.now()
        storage_manager.store_raw_loudness("test", timestamp, -20.0)

        data = storage_manager.get_raw_loudness()
        assert len(data) == 1
