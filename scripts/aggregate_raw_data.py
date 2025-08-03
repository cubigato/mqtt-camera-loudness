#!/usr/bin/env python3
"""
Data aggregation utility to consolidate existing high-frequency raw data to 10-second intervals.

This script processes existing raw loudness data and aggregates it to 10-second intervals
to reduce database size while preserving temporal resolution for monitoring.

Usage:
    python scripts/aggregate_raw_data.py [--database-path PATH] [--dry-run] [--backup]

    Or make executable and run directly:
    chmod +x scripts/aggregate_raw_data.py
    ./scripts/aggregate_raw_data.py [options]
"""

import argparse
import sqlite3
import sys
import tempfile
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Tuple
import logging


def setup_logging(verbose: bool = False) -> None:
    """Setup logging configuration."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def backup_database(db_path: str) -> str:
    """Create a backup of the database before aggregation.

    Args:
        db_path: Path to the database file

    Returns:
        Path to the backup file
    """
    backup_path = f"{db_path}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    shutil.copy2(db_path, backup_path)
    logging.info(f"Database backed up to: {backup_path}")
    return backup_path


def get_database_stats(cursor: sqlite3.Cursor) -> Dict[str, int]:
    """Get current database statistics.

    Args:
        cursor: Database cursor

    Returns:
        Dictionary with database statistics
    """
    cursor.execute("SELECT COUNT(*) FROM loudness_raw")
    raw_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(DISTINCT camera_name) FROM loudness_raw")
    camera_count = cursor.fetchone()[0]

    cursor.execute("SELECT MIN(timestamp), MAX(timestamp) FROM loudness_raw")
    time_range = cursor.fetchone()

    return {
        "raw_count": raw_count,
        "camera_count": camera_count,
        "earliest_time": time_range[0],
        "latest_time": time_range[1],
    }


def get_cameras_with_high_frequency_data(cursor: sqlite3.Cursor) -> List[str]:
    """Get list of cameras that have high-frequency data (more than 6 records per minute).

    Args:
        cursor: Database cursor

    Returns:
        List of camera names with high-frequency data
    """
    # Find cameras with more than 6 records per minute on average
    query = """
    SELECT camera_name, 
           COUNT(*) as total_records,
           (JULIANDAY(MAX(timestamp)) - JULIANDAY(MIN(timestamp))) * 24 * 60 as duration_minutes
    FROM loudness_raw 
    GROUP BY camera_name
    HAVING duration_minutes > 0 AND (total_records / duration_minutes) > 6
    ORDER BY camera_name
    """

    cursor.execute(query)
    cameras = []

    for row in cursor.fetchall():
        camera_name, total_records, duration_minutes = row
        frequency = total_records / duration_minutes if duration_minutes > 0 else 0
        logging.info(
            f"Camera {camera_name}: {total_records} records over {duration_minutes:.1f} minutes "
            f"({frequency:.1f} records/min)"
        )
        cameras.append(camera_name)

    return cameras


def aggregate_camera_data(
    cursor: sqlite3.Cursor, camera_name: str, dry_run: bool = False
) -> Tuple[int, int]:
    """Aggregate raw data for a specific camera to 10-second intervals.

    Args:
        cursor: Database cursor
        camera_name: Name of the camera to process
        dry_run: If True, only simulate the aggregation

    Returns:
        Tuple of (original_count, aggregated_count)
    """
    logging.info(f"Processing camera: {camera_name}")

    # Get all raw data for this camera, ordered by timestamp
    cursor.execute(
        """
        SELECT id, timestamp, loudness_value, metric_type
        FROM loudness_raw 
        WHERE camera_name = ? 
        ORDER BY timestamp
    """,
        (camera_name,),
    )

    raw_data = cursor.fetchall()
    original_count = len(raw_data)

    if original_count == 0:
        logging.warning(f"No data found for camera {camera_name}")
        return 0, 0

    logging.info(f"Found {original_count} raw records for {camera_name}")

    # Group data into 10-second intervals
    intervals = {}  # timestamp_interval -> list of (timestamp, value, metric_type)

    for record_id, timestamp_str, loudness_value, metric_type in raw_data:
        # Parse timestamp
        try:
            if timestamp_str.endswith("Z"):
                timestamp = datetime.fromisoformat(timestamp_str[:-1]).replace(
                    tzinfo=timezone.utc
                )
            else:
                timestamp = datetime.fromisoformat(timestamp_str)
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
        except ValueError as e:
            logging.error(f"Invalid timestamp format: {timestamp_str}, error: {e}")
            continue

        # Calculate 10-second interval (round down to nearest 10-second boundary)
        interval_seconds = int(timestamp.timestamp()) // 10 * 10
        interval_key = (interval_seconds, metric_type)

        if interval_key not in intervals:
            intervals[interval_key] = []

        intervals[interval_key].append((timestamp, loudness_value, record_id))

    logging.info(f"Grouped into {len(intervals)} 10-second intervals")

    if dry_run:
        # Calculate what would be aggregated
        total_aggregated = sum(len(records) for records in intervals.values())
        intervals_count = len(intervals)
        logging.info(
            f"[DRY RUN] Would aggregate {total_aggregated} records into {intervals_count} intervals"
        )
        return original_count, intervals_count

    # Process each interval
    aggregated_records = []
    records_to_delete = []

    for (interval_seconds, metric_type), records in intervals.items():
        if len(records) <= 1:
            # No aggregation needed for single records
            continue

        # Calculate average
        values = [loudness_value for _, loudness_value, _ in records]
        avg_value = sum(values) / len(values)

        # Use the latest timestamp in the interval as representative
        latest_timestamp = max(timestamp for timestamp, _, _ in records)

        # Keep track of which records to aggregate
        record_ids = [record_id for _, _, record_id in records]
        records_to_delete.extend(record_ids[:-1])  # Delete all but the latest

        # Update the latest record with the averaged value
        latest_record_id = record_ids[-1]
        aggregated_records.append(
            (avg_value, latest_timestamp.isoformat(), latest_record_id)
        )

    if not aggregated_records:
        logging.info(
            f"No aggregation needed for {camera_name} (all intervals have single records)"
        )
        return original_count, original_count

    # Update database
    try:
        # Update records with aggregated values
        for avg_value, timestamp_iso, record_id in aggregated_records:
            cursor.execute(
                """
                UPDATE loudness_raw 
                SET loudness_value = ?, timestamp = ?
                WHERE id = ?
            """,
                (avg_value, timestamp_iso, record_id),
            )

        # Delete redundant records
        if records_to_delete:
            placeholders = ",".join("?" * len(records_to_delete))
            cursor.execute(
                f"""
                DELETE FROM loudness_raw 
                WHERE id IN ({placeholders})
            """,
                records_to_delete,
            )

        # Get final count
        cursor.execute(
            "SELECT COUNT(*) FROM loudness_raw WHERE camera_name = ?", (camera_name,)
        )
        final_count = cursor.fetchone()[0]

        logging.info(
            f"Aggregated {camera_name}: {original_count} -> {final_count} records "
            f"({original_count - final_count} records removed)"
        )

        return original_count, final_count

    except Exception as e:
        logging.error(f"Error aggregating data for {camera_name}: {e}")
        raise


def main():
    """Main aggregation function."""
    parser = argparse.ArgumentParser(
        description="Aggregate high-frequency loudness data to 10-second intervals"
    )
    parser.add_argument(
        "--database-path",
        default="./loudness.db",
        help="Path to the SQLite database (default: ./loudness.db)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate aggregation without making changes",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        default=True,
        help="Create database backup before aggregation (default: True)",
    )
    parser.add_argument(
        "--no-backup", action="store_false", dest="backup", help="Skip database backup"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable verbose logging"
    )

    args = parser.parse_args()

    setup_logging(args.verbose)

    db_path = Path(args.database_path)
    if not db_path.exists():
        logging.error(f"Database file not found: {db_path}")
        sys.exit(1)

    logging.info(f"Starting data aggregation for database: {db_path}")

    # Create backup if requested
    backup_path = None
    if args.backup and not args.dry_run:
        backup_path = backup_database(str(db_path))

    try:
        with sqlite3.connect(str(db_path)) as conn:
            cursor = conn.cursor()

            # Get initial statistics
            initial_stats = get_database_stats(cursor)
            logging.info(
                f"Initial database stats: {initial_stats['raw_count']:,} records for "
                f"{initial_stats['camera_count']} cameras"
            )

            if initial_stats["raw_count"] == 0:
                logging.info("No raw data found in database")
                return

            # Find cameras with high-frequency data
            cameras_to_process = get_cameras_with_high_frequency_data(cursor)

            if not cameras_to_process:
                logging.info(
                    "No cameras found with high-frequency data (>6 records/min)"
                )
                return

            logging.info(
                f"Found {len(cameras_to_process)} cameras with high-frequency data"
            )

            # Process each camera
            total_original = 0
            total_aggregated = 0

            for camera_name in cameras_to_process:
                try:
                    original_count, aggregated_count = aggregate_camera_data(
                        cursor, camera_name, args.dry_run
                    )
                    total_original += original_count
                    total_aggregated += aggregated_count

                except Exception as e:
                    logging.error(f"Failed to process camera {camera_name}: {e}")
                    continue

            if not args.dry_run:
                # Commit changes
                conn.commit()

                # Get final statistics
                final_stats = get_database_stats(cursor)

                # Calculate reduction
                records_removed = initial_stats["raw_count"] - final_stats["raw_count"]
                reduction_percentage = (
                    records_removed / initial_stats["raw_count"]
                ) * 100

                logging.info(f"Aggregation completed successfully!")
                logging.info(f"Records before: {initial_stats['raw_count']:,}")
                logging.info(f"Records after: {final_stats['raw_count']:,}")
                logging.info(
                    f"Records removed: {records_removed:,} ({reduction_percentage:.1f}% reduction)"
                )

                # Vacuum database to reclaim space
                logging.info("Vacuuming database to reclaim space...")
                cursor.execute("VACUUM")

            else:
                estimated_reduction = total_original - total_aggregated
                estimated_percentage = (
                    (estimated_reduction / total_original) * 100
                    if total_original > 0
                    else 0
                )

                logging.info(f"[DRY RUN] Estimated aggregation results:")
                logging.info(f"Would process {total_original:,} records")
                logging.info(f"Would result in {total_aggregated:,} records")
                logging.info(
                    f"Would remove {estimated_reduction:,} records ({estimated_percentage:.1f}% reduction)"
                )

    except Exception as e:
        logging.error(f"Aggregation failed: {e}")
        if backup_path and not args.dry_run:
            logging.info(f"Database backup available at: {backup_path}")
        sys.exit(1)

    logging.info("Data aggregation completed successfully")


if __name__ == "__main__":
    main()
