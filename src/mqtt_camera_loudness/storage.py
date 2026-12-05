"""Storage module for SQLite database operations."""

import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any


class StorageManager:
    """Manages SQLite database operations for loudness data."""

    def __init__(self, database_path: str = "./loudness.db"):
        """Initialize storage manager.

        Args:
            database_path: Path to SQLite database file
        """
        self.logger = logging.getLogger(__name__)
        self.database_path = Path(database_path)
        self.lock = threading.RLock()

        # Ensure parent directory exists
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize database
        self._initialize_database()

        self.logger.info(f"Storage manager initialized with database: {database_path}")

    def _initialize_database(self) -> None:
        """Initialize database schema."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                # Create tables
                self._create_tables(cursor)

                # Create indexes
                self._create_indexes(cursor)

                conn.commit()
                self.logger.info("Database schema initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize database: {e}")
            raise

    def _create_tables(self, cursor: sqlite3.Cursor) -> None:
        """Create database tables.

        Args:
            cursor: Database cursor
        """
        # Raw loudness data table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS loudness_raw (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                loudness_value REAL NOT NULL,
                metric_type TEXT DEFAULT 'dBFS',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 10-minute averages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS loudness_averages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                average_loudness REAL NOT NULL,
                sample_count INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rms_windows (
                camera_name TEXT NOT NULL, window_end INTEGER NOT NULL,
                duration_seconds INTEGER NOT NULL, sample_count INTEGER NOT NULL,
                threshold_dbfs REAL NOT NULL, coverage_ratio REAL NOT NULL,
                activity_ratio REAL, mean_square REAL,
                PRIMARY KEY (window_end, camera_name)
            )
        """)

        # Schema version table for migrations
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Insert initial schema version
        cursor.execute("""
            INSERT OR IGNORE INTO schema_version (version) VALUES (1)
        """)

    def _create_indexes(self, cursor: sqlite3.Cursor) -> None:
        """Create database indexes.

        Args:
            cursor: Database cursor
        """
        # Indexes for raw data
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_loudness_raw_camera_time
            ON loudness_raw (camera_name, timestamp)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_loudness_raw_timestamp
            ON loudness_raw (timestamp)
        """)

        # Indexes for averages
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_loudness_averages_camera_time
            ON loudness_averages (camera_name, timestamp)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_loudness_averages_timestamp
            ON loudness_averages (timestamp)
        """)

    @contextmanager
    def _get_connection(self):
        """Get database connection with proper cleanup."""
        conn = None
        try:
            conn = sqlite3.connect(
                self.database_path, timeout=30.0, check_same_thread=False
            )
            conn.row_factory = sqlite3.Row  # Enable dict-like access
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            raise e
        finally:
            if conn:
                conn.close()

    def store_raw_loudness(
        self,
        camera_name: str,
        timestamp: datetime,
        loudness_value: float,
        metric_type: str = "dBFS",
    ) -> None:
        """Store raw loudness measurement.

        Args:
            camera_name: Name of the camera
            timestamp: Timestamp of measurement
            loudness_value: Loudness value
            metric_type: Type of metric (dBFS, rms, etc.)
        """
        try:
            with self.lock:
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    # Convert datetime to ISO format string to avoid deprecation warning
                    timestamp_str = (
                        timestamp.isoformat()
                        if isinstance(timestamp, datetime)
                        else timestamp
                    )
                    cursor.execute(
                        """
                        INSERT INTO loudness_raw
                        (camera_name, timestamp, loudness_value, metric_type)
                        VALUES (?, ?, ?, ?)
                    """,
                        (camera_name, timestamp_str, loudness_value, metric_type),
                    )
                    conn.commit()

            self.logger.debug(
                f"Stored raw loudness: {camera_name} = {loudness_value} "
                f"{metric_type} at {timestamp}"
            )

        except Exception as e:
            self.logger.error(f"Failed to store raw loudness data: {e}")
            raise

    def store_loudness_average(
        self,
        camera_name: str,
        timestamp: datetime,
        average_loudness: float,
        sample_count: int,
    ) -> None:
        """Store loudness average.

        Args:
            camera_name: Name of the camera
            timestamp: Timestamp representing the average period
            average_loudness: Calculated average loudness
            sample_count: Number of samples used in average
        """
        try:
            with self.lock:
                with self._get_connection() as conn:
                    cursor = conn.cursor()
                    # Convert datetime to ISO format string to avoid deprecation warning
                    timestamp_str = (
                        timestamp.isoformat()
                        if isinstance(timestamp, datetime)
                        else timestamp
                    )
                    cursor.execute(
                        """
                        INSERT INTO loudness_averages
                        (camera_name, timestamp, average_loudness, sample_count)
                        VALUES (?, ?, ?, ?)
                    """,
                        (camera_name, timestamp_str, average_loudness, sample_count),
                    )
                    conn.commit()

            self.logger.debug(
                f"Stored average loudness: {camera_name} = {average_loudness} "
                f"(from {sample_count} samples) at {timestamp}"
            )

        except Exception as e:
            self.logger.error(f"Failed to store average loudness data: {e}")
            raise

    def get_raw_loudness(
        self,
        camera_name: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: Optional[int] = None,
        metric_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Get raw loudness measurements.

        Args:
            camera_name: Filter by camera name (optional)
            start_time: Start time filter (optional)
            end_time: End time filter (optional)
            limit: Maximum number of records to return (optional)
            metric_type: Filter by metric, ignoring case (optional)

        Returns:
            List of loudness measurements as dictionaries
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                query = "SELECT * FROM loudness_raw WHERE 1=1"
                params = []

                if camera_name:
                    query += " AND camera_name = ?"
                    params.append(camera_name)

                if metric_type is not None:
                    query += " AND metric_type = ? COLLATE NOCASE"
                    params.append(metric_type)

                if start_time:
                    query += " AND timestamp >= ?"
                    start_time_str = (
                        start_time.isoformat()
                        if isinstance(start_time, datetime)
                        else start_time
                    )
                    params.append(start_time_str)

                if end_time:
                    query += " AND timestamp <= ?"
                    end_time_str = (
                        end_time.isoformat()
                        if isinstance(end_time, datetime)
                        else end_time
                    )
                    params.append(end_time_str)

                query += " ORDER BY timestamp DESC"

                if limit:
                    query += " LIMIT ?"
                    params.append(limit)

                cursor.execute(query, params)
                rows = cursor.fetchall()

                return [dict(row) for row in rows]

        except Exception as e:
            self.logger.error(f"Failed to retrieve raw loudness data: {e}")
            raise

    def get_loudness_averages(
        self,
        camera_name: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Get loudness averages.

        Args:
            camera_name: Filter by camera name (optional)
            start_time: Start time filter (optional)
            end_time: End time filter (optional)
            limit: Maximum number of records to return (optional)

        Returns:
            List of loudness averages as dictionaries
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                query = "SELECT * FROM loudness_averages WHERE 1=1"
                params = []

                if camera_name:
                    query += " AND camera_name = ?"
                    params.append(camera_name)

                if start_time:
                    query += " AND timestamp >= ?"
                    start_time_str = (
                        start_time.isoformat()
                        if isinstance(start_time, datetime)
                        else start_time
                    )
                    params.append(start_time_str)

                if end_time:
                    query += " AND timestamp <= ?"
                    end_time_str = (
                        end_time.isoformat()
                        if isinstance(end_time, datetime)
                        else end_time
                    )
                    params.append(end_time_str)

                query += " ORDER BY timestamp ASC"

                if limit:
                    query += " LIMIT ?"
                    params.append(limit)

                cursor.execute(query, params)
                rows = cursor.fetchall()

                return [dict(row) for row in rows]

        except Exception as e:
            self.logger.error(f"Failed to retrieve average loudness data: {e}")
            raise

    def store_window(self, row):
        with self.lock, self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO rms_windows
                (camera_name, window_end, duration_seconds, sample_count,
                 threshold_dbfs, coverage_ratio, activity_ratio, mean_square)
                VALUES (:camera_name, :window_end, :duration_seconds, :sample_count,
                        :threshold_dbfs, :coverage_ratio, :activity_ratio, :mean_square)
            """,
                row,
            )
            conn.commit()

    def get_windows(self, camera, start, end, limit):
        query = "SELECT * FROM rms_windows WHERE 1=1"
        params = []
        if camera:
            query += " AND camera_name = ?"
            params.append(camera)
        if start is not None:
            query += " AND window_end >= ?"
            params.append(start)
        if end is not None:
            query += " AND window_end <= ?"
            params.append(end)
        with self._get_connection() as conn:
            return [
                dict(row)
                for row in conn.execute(
                    query + " ORDER BY window_end DESC, camera_name LIMIT ?",
                    params + [limit],
                )
            ]

    def get_available_cameras(self) -> List[str]:
        """Get list of available cameras.

        Returns:
            List of camera names
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT DISTINCT camera_name
                    FROM loudness_raw
                    UNION SELECT camera_name FROM rms_windows
                    ORDER BY camera_name
                """)
                rows = cursor.fetchall()
                return [row[0] for row in rows]

        except Exception as e:
            self.logger.error(f"Failed to retrieve available cameras: {e}")
            raise

    def get_data_statistics(self, camera_name: Optional[str] = None) -> Dict[str, Any]:
        """Get data statistics.

        Args:
            camera_name: Filter by camera name (optional)

        Returns:
            Dictionary with statistics
        """
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()

                stats = {}

                # The dashboard labels raw loudness statistics in dBFS.
                raw_query = """
                    SELECT
                        COUNT(*) as count,
                        MIN(timestamp) as oldest,
                        MAX(timestamp) as newest,
                        AVG(loudness_value) as avg_loudness,
                        MIN(loudness_value) as min_loudness,
                        MAX(loudness_value) as max_loudness
                    FROM loudness_raw
                    WHERE metric_type = 'dBFS' COLLATE NOCASE
                """
                params = []

                if camera_name:
                    raw_query += " AND camera_name = ?"
                    params.append(camera_name)

                cursor.execute(raw_query, params)
                raw_stats = dict(cursor.fetchone())
                stats["raw_data"] = raw_stats

                # Average data statistics
                avg_query = """
                    SELECT
                        COUNT(*) as count,
                        MIN(timestamp) as oldest,
                        MAX(timestamp) as newest,
                        AVG(average_loudness) as avg_loudness,
                        MIN(average_loudness) as min_loudness,
                        MAX(average_loudness) as max_loudness,
                        SUM(sample_count) as total_samples
                    FROM loudness_averages
                """
                params = []

                if camera_name:
                    avg_query += " WHERE camera_name = ?"
                    params.append(camera_name)

                cursor.execute(avg_query, params)
                avg_stats = dict(cursor.fetchone())
                stats["averaged_data"] = avg_stats

                return stats

        except Exception as e:
            self.logger.error(f"Failed to retrieve data statistics: {e}")
            raise

    def cleanup_old_data(self, retention_days: int = 30) -> int:
        """Clean up old data beyond retention period.

        Args:
            retention_days: Number of days to retain data, or zero to skip cleanup

        Returns:
            Number of records deleted
        """
        if retention_days < 0:
            raise ValueError("retention_days must be non-negative")
        if retention_days == 0:
            return 0

        now = datetime.now(timezone.utc)
        if retention_days >= now.toordinal():
            return 0
        cutoff = now - timedelta(days=retention_days)
        # Keep the timestamp index usable and allow for any stored UTC offset.
        candidate_end = cutoff + timedelta(days=1)
        bounds = (candidate_end.isoformat(), cutoff.isoformat())

        try:
            with self.lock:
                with self._get_connection() as conn:
                    cursor = conn.cursor()

                    # Older databases also contain timestamps with a space separator.
                    cursor.execute(
                        """
                        DELETE FROM loudness_raw
                        WHERE timestamp < ? AND julianday(timestamp) < julianday(?)
                    """,
                        bounds,
                    )
                    raw_deleted = cursor.rowcount

                    # Delete old average data
                    cursor.execute(
                        """
                        DELETE FROM loudness_averages
                        WHERE timestamp < ? AND julianday(timestamp) < julianday(?)
                    """,
                        bounds,
                    )
                    avg_deleted = cursor.rowcount
                    cursor.execute(
                        "DELETE FROM rms_windows WHERE window_end < ?",
                        (cutoff.timestamp(),),
                    )
                    windows_deleted = cursor.rowcount

                    conn.commit()
                    deleted_count = raw_deleted + avg_deleted + windows_deleted

            self.logger.info(
                f"Cleaned up {deleted_count} old records "
                f"(raw: {raw_deleted}, averages: {avg_deleted}, windows: {windows_deleted}) "
                f"older than {retention_days} days"
            )

            return deleted_count

        except Exception as e:
            self.logger.error(f"Failed to cleanup old data: {e}")
            raise

    def vacuum_database(self) -> None:
        """Vacuum database to reclaim space after cleanup."""
        try:
            with self.lock:
                with self._get_connection() as conn:
                    conn.execute("VACUUM")
                    conn.commit()

            self.logger.info("Database vacuumed successfully")

        except Exception as e:
            self.logger.error(f"Failed to vacuum database: {e}")
            raise

    def get_database_info(self) -> Dict[str, Any]:
        """Get database information.

        Returns:
            Dictionary with database information
        """
        try:
            info = {
                "database_path": str(self.database_path),
                "database_exists": self.database_path.exists(),
                "database_size_bytes": (
                    self.database_path.stat().st_size
                    if self.database_path.exists()
                    else 0
                ),
            }

            if info["database_exists"]:
                with self._get_connection() as conn:
                    cursor = conn.cursor()

                    # Get table information
                    cursor.execute("""
                        SELECT name FROM sqlite_master
                        WHERE type='table' AND name NOT LIKE 'sqlite_%'
                    """)
                    tables = [row[0] for row in cursor.fetchall()]
                    info["tables"] = tables

                    # Get row counts
                    table_counts = {}
                    for table in tables:
                        cursor.execute(f"SELECT COUNT(*) FROM {table}")
                        table_counts[table] = cursor.fetchone()[0]
                    info["table_counts"] = table_counts

            return info

        except Exception as e:
            self.logger.error(f"Failed to get database info: {e}")
            raise

    def close(self) -> None:
        """Close database connections and cleanup."""
        self.logger.info("Storage manager closed")
