"""Bounded, in-process dashboard history with no SQLite connections."""

from array import array
from collections import deque
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from heapq import merge
from itertools import count, islice
from sys import maxsize
from threading import Lock
from typing import Dict, Optional, Tuple

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MICROSECOND = timedelta(microseconds=1)


def _timestamp(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (value - EPOCH) // MICROSECOND


def _isoformat(value: Optional[int]) -> Optional[str]:
    return (EPOCH + value * MICROSECOND).isoformat() if value is not None else None


class _Series:
    """Store each column in a packed array, with timestamps in ascending order."""

    def __init__(self, averaged: bool):
        self.timestamps = array("q")
        self.values = array("d")
        self.ids = array("Q")
        self.columns = [self.timestamps, self.values, self.ids]
        if averaged:
            self.columns.extend([array("Q"), array("q")])  # count, insertion time
        self.first = 0

    def insert(self, *record) -> None:
        if not self.timestamps or record[0] >= self.timestamps[-1]:
            for column, value in zip(self.columns, record):
                column.append(value)
        else:
            index = bisect_right(self.timestamps, record[0], lo=self.first)
            for column, value in zip(self.columns, record):
                column.insert(index, value)

    def expire(self, cutoff: int) -> bool:
        self.first = bisect_left(self.timestamps, cutoff, lo=self.first)
        if self.first == len(self.timestamps):
            return False
        # Avoid shifting every array on every new measurement.
        if self.first >= 1024 or self.first * 2 >= len(self.timestamps):
            for column in self.columns:
                del column[: self.first]
            self.first = 0
        return True

    def rows(self, camera: str, metric: str, start, end, newest_first: bool):
        lo = (
            self.first
            if start is None
            else bisect_left(self.timestamps, start, lo=self.first)
        )
        hi = (
            len(self.timestamps)
            if end is None
            else bisect_right(self.timestamps, end, lo=lo)
        )
        indexes = range(hi - 1, lo - 1, -1) if newest_first else range(lo, hi)
        for index in indexes:
            yield tuple(column[index] for column in self.columns), camera, metric

    def iter_values(self):
        return islice(self.values, self.first, None)


class MemoryStorage:
    """Provide the dashboard storage operations using finite time-based retention."""

    def __init__(self, history_hours: int):
        self.history_hours = history_hours
        self._retention = timedelta(hours=history_hours) // MICROSECOND
        self._raw: Dict[Tuple[str, str], _Series] = {}
        self._averages: Dict[Tuple[str, str], _Series] = {}
        self._windows = {}
        self._raw_ids = count(1)
        self._average_ids = count(1)
        self._lock = Lock()

    def store_raw_loudness(
        self,
        camera_name: str,
        timestamp: datetime,
        loudness_value: float,
        metric_type: str = "dBFS",
    ) -> None:
        key = (camera_name, metric_type.lower())
        with self._lock:
            if key not in self._raw:
                self._raw[key] = _Series(averaged=False)
            self._raw[key].insert(
                _timestamp(timestamp), loudness_value, next(self._raw_ids)
            )

    def store_loudness_average(
        self,
        camera_name: str,
        timestamp: datetime,
        average_loudness: float,
        sample_count: int,
    ) -> None:
        key = (camera_name, "dbfs")
        with self._lock:
            if key not in self._averages:
                self._averages[key] = _Series(averaged=True)
            self._averages[key].insert(
                _timestamp(timestamp),
                average_loudness,
                next(self._average_ids),
                sample_count,
                _timestamp(datetime.now(timezone.utc)),
            )

    def prune(self) -> None:
        """Release expired history, including measurements from inactive cameras."""
        with self._lock:
            self._prune_locked()

    def _prune_locked(self) -> None:
        cutoff = _timestamp(datetime.now(timezone.utc)) - self._retention
        for camera, rows in list(self._windows.items()):
            while rows and rows[0]["window_end"] * 1000000 < cutoff:
                rows.popleft()
            if not rows:
                del self._windows[camera]
        for table in (self._raw, self._averages):
            for key in list(table):
                if not table[key].expire(cutoff):
                    del table[key]

    def _get_rows(self, table, camera_name, start_time, end_time, limit, metric_type):
        newest_first = table is self._raw
        start = _timestamp(start_time) if start_time is not None else None
        end = _timestamp(end_time) if end_time is not None else None
        metric_filter = metric_type.lower() if metric_type is not None else None

        with self._lock:
            self._prune_locked()
            sources = [
                series.rows(camera, metric, start, end, newest_first)
                for (camera, metric), series in table.items()
                if (not camera_name or camera == camera_name)
                and (metric_filter is None or metric == metric_filter)
            ]
            rows = merge(*sources, key=lambda entry: entry[0][0], reverse=newest_first)
            return list(islice(rows, min(limit, maxsize) if limit else None))

    def iter_raw_loudness(
        self,
        camera_name: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: Optional[int] = None,
        metric_type: Optional[str] = None,
    ):
        """Take a snapshot, then format records without holding the storage lock."""
        rows = self._get_rows(
            self._raw, camera_name, start_time, end_time, limit, metric_type
        )
        return len(rows), (self._raw_record(*row) for row in rows)

    @staticmethod
    def _raw_record(row, camera, metric):
        timestamp, value, record_id = row
        timestamp_text = _isoformat(timestamp)
        return {
            "id": record_id,
            "camera_name": camera,
            "timestamp": timestamp_text,
            "loudness_value": value,
            "metric_type": "dBFS" if metric == "dbfs" else metric,
            "created_at": timestamp_text,
        }

    def get_loudness_averages(
        self,
        camera_name: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: Optional[int] = None,
    ):
        rows = self._get_rows(
            self._averages, camera_name, start_time, end_time, limit, None
        )
        return [
            {
                "id": record_id,
                "camera_name": camera,
                "timestamp": _isoformat(timestamp),
                "average_loudness": value,
                "sample_count": sample_count,
                "created_at": _isoformat(created_at),
            }
            for (
                timestamp,
                value,
                record_id,
                sample_count,
                created_at,
            ), camera, _ in rows
        ]

    def store_window(self, row):
        with self._lock:
            rows = self._windows.setdefault(row["camera_name"], deque())
            if rows and rows[-1]["window_end"] == row["window_end"]:
                rows.pop()
            rows.append(row.copy())

    def get_windows(self, camera, start, end, limit):
        with self._lock:
            self._prune_locked()
            streams = [
                reversed(rows)
                for name, rows in sorted(self._windows.items())
                if not camera or name == camera
            ]
            ordered = merge(*streams, key=lambda row: row["window_end"], reverse=True)
            selected = (
                row
                for row in ordered
                if (start is None or row["window_end"] >= start)
                and (end is None or row["window_end"] <= end)
            )
            return list(islice(selected, limit))

    def get_available_cameras(self):
        with self._lock:
            self._prune_locked()
            return sorted(
                {camera for camera, _ in self._raw.keys() | self._averages.keys()}
                | self._windows.keys()
            )

    def get_data_statistics(self, camera_name=None):
        with self._lock:
            self._prune_locked()
            return {
                "raw_data": self._statistics(self._raw, camera_name, averaged=False),
                "averaged_data": self._statistics(
                    self._averages, camera_name, averaged=True
                ),
            }

    @staticmethod
    def _statistics(table, camera_name, averaged: bool):
        series = [
            data
            for (camera, metric), data in table.items()
            if metric == "dbfs" and (not camera_name or camera == camera_name)
        ]
        size = sum(len(data.values) - data.first for data in series)
        stats = {
            "count": size,
            "oldest": _isoformat(
                min((data.timestamps[data.first] for data in series), default=None)
            ),
            "newest": _isoformat(
                max((data.timestamps[-1] for data in series), default=None)
            ),
            "avg_loudness": (
                sum(sum(data.iter_values()) for data in series) / size if size else None
            ),
            "min_loudness": min(
                (min(data.iter_values()) for data in series), default=None
            ),
            "max_loudness": max(
                (max(data.iter_values()) for data in series), default=None
            ),
        }
        if averaged:
            stats["total_samples"] = (
                sum(sum(islice(data.columns[3], data.first, None)) for data in series)
                if size
                else None
            )
        return stats

    def get_storage_info(self):
        with self._lock:
            self._prune_locked()
            return {
                "mode": "memory",
                "history_hours": self.history_hours,
                "raw_count": sum(
                    len(data.timestamps) - data.first for data in self._raw.values()
                ),
                "window_count": sum(map(len, self._windows.values())),
                "averaged_count": sum(
                    len(data.timestamps) - data.first
                    for data in self._averages.values()
                ),
            }

    def close(self) -> None:
        with self._lock:
            self._windows.clear()
            self._raw.clear()
            self._averages.clear()
