"""Tests for web server module."""

import json
import pytest
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from mqtt_camera_loudness.web_server import WebServer
from mqtt_camera_loudness.storage import StorageManager


class TestWebServer:
    """Test cases for WebServer class."""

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
    def web_server(self, storage_manager):
        """Create a WebServer instance for testing."""
        return WebServer(storage_manager, port=8081)

    @pytest.fixture
    def client(self, web_server):
        """Create a test client for the Flask app."""
        with web_server.app.test_client() as client:
            yield client

    def test_init(self, storage_manager):
        """Test web server initialization."""
        server = WebServer(storage_manager, port=9000)

        assert server.storage_manager == storage_manager
        assert server.port == 9000
        assert server.running is False
        assert server.server_thread is None
        assert server.app is not None

    def test_cors_headers(self, client):
        """Test CORS headers are set correctly."""
        response = client.get("/api/cameras")

        assert response.headers.get("Access-Control-Allow-Origin") == "*"
        assert "Content-Type" in response.headers.get("Access-Control-Allow-Headers")
        assert "GET" in response.headers.get("Access-Control-Allow-Methods")

    def test_options_preflight(self, client):
        """Test OPTIONS preflight requests."""
        response = client.options("/api/test")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["status"] == "ok"

    def test_index_route(self, client):
        """Test index route serves HTML file."""
        # Mock the static file serving since we don't have actual static files in tests
        with patch("mqtt_camera_loudness.web_server.send_from_directory") as mock_send:
            mock_send.return_value = "HTML content"

            response = client.get("/")

            mock_send.assert_called_once()
            args, _ = mock_send.call_args
            assert args[1] == "index.html"

    def test_static_files_route(self, client):
        """Test static files route."""
        # The Flask test client handles the route and returns 200 even without actual files
        response = client.get("/static/style.css")

        # Flask's send_from_directory handles missing files gracefully in test mode
        assert response.status_code == 200

    def test_api_cameras_success(self, client, storage_manager):
        """Test successful cameras API endpoint."""
        # Add test data
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)
        storage_manager.store_raw_loudness("camera2", timestamp, -25.0)

        response = client.get("/api/cameras")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert set(data["cameras"]) == {"camera1", "camera2"}

    def test_api_cameras_empty(self, client):
        """Test cameras API endpoint with no cameras."""
        response = client.get("/api/cameras")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["cameras"] == []

    def test_api_cameras_error(self, client, web_server):
        """Test cameras API endpoint with storage error."""
        web_server.storage_manager.get_available_cameras = Mock(
            side_effect=Exception("Database error")
        )

        response = client.get("/api/cameras")

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Database error" in data["error"]

    def test_api_loudness_raw_basic(self, client, storage_manager):
        """Test raw loudness API endpoint with basic query."""
        # Add test data
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0, "dBFS")

        response = client.get("/api/loudness/raw")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 1
        assert len(data["data"]) == 1
        assert data["data"][0]["camera_name"] == "camera1"
        assert data["data"][0]["loudness_value"] == -20.0

    def test_api_loudness_raw_with_camera_filter(self, client, storage_manager):
        """Test raw loudness API endpoint with camera filter."""
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)
        storage_manager.store_raw_loudness("camera2", timestamp, -25.0)

        response = client.get("/api/loudness/raw?camera=camera1")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 1
        assert data["data"][0]["camera_name"] == "camera1"

    def test_api_loudness_raw_with_time_range(self, client, storage_manager):
        """Test raw loudness API endpoint with time range."""
        now = datetime.now(timezone.utc)
        old_time = now - timedelta(hours=2)
        recent_time = now - timedelta(minutes=30)

        # Add test data
        storage_manager.store_raw_loudness("camera1", old_time, -20.0)
        storage_manager.store_raw_loudness("camera1", recent_time, -25.0)

        # Query for last hour only
        start_time = (now - timedelta(hours=1)).isoformat() + "Z"

        response = client.get(f"/api/loudness/raw?start={start_time}")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 1  # Only recent data should be returned

    def test_api_loudness_raw_with_limit(self, client, storage_manager):
        """Test raw loudness API endpoint with limit."""
        timestamp = datetime.now(timezone.utc)

        # Add multiple test records
        for i in range(5):
            storage_manager.store_raw_loudness("camera1", timestamp, -20.0 - i)

        response = client.get("/api/loudness/raw?limit=2")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 2

    def test_api_loudness_raw_timestamp_conversion(self, client, storage_manager):
        """Test timestamp conversion in raw loudness API."""
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)

        response = client.get("/api/loudness/raw")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True

        # Check timestamp is properly formatted
        returned_timestamp = data["data"][0]["timestamp"]
        assert isinstance(returned_timestamp, str)
        # Should be able to parse as ISO format
        parsed_time = datetime.fromisoformat(returned_timestamp.replace("Z", "+00:00"))
        assert isinstance(parsed_time, datetime)

    def test_api_loudness_raw_error(self, client, web_server):
        """Test raw loudness API endpoint with storage error."""
        web_server.storage_manager.get_raw_loudness = Mock(
            side_effect=Exception("Database error")
        )

        response = client.get("/api/loudness/raw")

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Database error" in data["error"]

    def test_api_loudness_averaged_basic(self, client, storage_manager):
        """Test averaged loudness API endpoint."""
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_loudness_average("camera1", timestamp, -20.0, 100)

        response = client.get("/api/loudness/averaged")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 1
        assert data["data"][0]["camera_name"] == "camera1"
        assert data["data"][0]["average_loudness"] == -20.0
        assert data["data"][0]["sample_count"] == 100

    def test_api_loudness_averaged_with_filters(self, client, storage_manager):
        """Test averaged loudness API endpoint with filters."""
        now = datetime.now(timezone.utc)
        start_time = now - timedelta(hours=1)

        # Add test data
        storage_manager.store_loudness_average("camera1", start_time, -20.0, 50)
        storage_manager.store_loudness_average("camera2", now, -25.0, 100)

        # Query with camera filter
        response = client.get("/api/loudness/averaged?camera=camera1")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["count"] == 1
        assert data["data"][0]["camera_name"] == "camera1"

    def test_api_loudness_averaged_error(self, client, web_server):
        """Test averaged loudness API endpoint with storage error."""
        web_server.storage_manager.get_loudness_averages = Mock(
            side_effect=Exception("Database error")
        )

        response = client.get("/api/loudness/averaged")

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Database error" in data["error"]

    def test_api_stats_basic(self, client, storage_manager):
        """Test stats API endpoint."""
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)
        storage_manager.store_loudness_average("camera1", timestamp, -20.0, 100)

        response = client.get("/api/stats")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert "stats" in data

        stats = data["stats"]
        assert "raw_data" in stats
        assert "averaged_data" in stats

    def test_api_stats_with_camera_filter(self, client, storage_manager):
        """Test stats API endpoint with camera filter."""
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)
        storage_manager.store_raw_loudness("camera2", timestamp, -25.0)

        response = client.get("/api/stats?camera=camera1")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True

    def test_api_stats_error(self, client, web_server):
        """Test stats API endpoint with storage error."""
        web_server.storage_manager.get_data_statistics = Mock(
            side_effect=Exception("Database error")
        )

        response = client.get("/api/stats")

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Database error" in data["error"]

    def test_api_status_success(self, client, storage_manager):
        """Test status API endpoint."""
        response = client.get("/api/status")

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert data["status"] == "running"
        assert "database" in data

    def test_api_status_error(self, client, web_server):
        """Test status API endpoint with storage error."""
        web_server.storage_manager.get_database_info = Mock(
            side_effect=Exception("Database error")
        )

        response = client.get("/api/status")

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Database error" in data["error"]

    def test_datetime_parameter_parsing(self, client, storage_manager):
        """Test datetime parameter parsing with different formats."""
        timestamp = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -20.0)

        starts = [
            "2025-01-01T12:00:00Z",
            "2025-01-01T12:00:00",
            "2025-01-01T14:00:00+02:00",
        ]
        for start in starts:
            response = client.get("/api/loudness/raw", query_string={"start": start})
            assert response.status_code == 200
            assert response.json["count"] == 1

        storage_manager.store_raw_loudness(
            "camera1", timestamp.replace(tzinfo=None), -30
        )
        response = client.get("/api/loudness/raw", query_string={"start": starts[1]})
        assert response.status_code == 200
        assert response.json["count"] == 2

    @pytest.mark.parametrize("endpoint", ["raw", "averaged"])
    @pytest.mark.parametrize(
        "query,field",
        [
            ({"start": "not-a-date"}, "start"),
            ({"end": "not-a-date"}, "end"),
            ({"start": "2025-01-02", "end": "2025-01-01"}, "start"),
            ({"limit": "invalid"}, "limit"),
            ({"limit": "0"}, "limit"),
            ({"limit": "-1"}, "limit"),
            ({"limit": str(2**63)}, "limit"),
        ],
    )
    def test_invalid_loudness_query(self, client, endpoint, query, field):
        response = client.get(f"/api/loudness/{endpoint}", query_string=query)

        assert response.status_code == 400
        assert response.json["success"] is False
        assert field in response.json["error"]

    def test_raw_metric_filter_and_statistics(self, client, storage_manager):
        timestamp = datetime.now(timezone.utc)
        storage_manager.store_raw_loudness("camera1", timestamp, -40, "dbfs")
        storage_manager.store_raw_loudness("camera1", timestamp, 0.25, "rms")
        storage_manager.store_raw_loudness("camera2", timestamp, -80, "dBFS")

        raw_url = "/api/loudness/raw"
        assert client.get(raw_url, query_string={"camera": "camera1"}).json["count"] == 2
        response = client.get(
            raw_url, query_string={"camera": "camera1", "metric_type": "dBFS"}
        )
        assert response.status_code == 200
        assert response.json["count"] == 1
        assert response.json["data"][0]["loudness_value"] == -40
        assert client.get(raw_url, query_string={"metric_type": "invalid"}).status_code == 400

        stats = client.get("/api/stats", query_string={"camera": "camera1"}).json["stats"]
        assert stats["raw_data"]["count"] == 1
        assert stats["raw_data"]["avg_loudness"] == -40

    def test_server_lifecycle(self, storage_manager):
        """Test server start/stop lifecycle."""
        server = WebServer(storage_manager, port=8082)

        assert not server.is_running()

        # Test that calling stop when not running doesn't cause issues
        server.stop()
        assert not server.is_running()

    @patch("mqtt_camera_loudness.web_server.Flask.run")
    def test_start_server(self, mock_run, storage_manager):
        """Test starting the web server."""
        server = WebServer(storage_manager, port=8083)

        # Mock successful start
        mock_run.return_value = None

        # Start server (this will block, so we need to mock)
        server.start()

        mock_run.assert_called_once_with(
            host="0.0.0.0", port=8083, debug=False, threaded=True
        )

    @patch("mqtt_camera_loudness.web_server.Flask.run")
    def test_start_server_already_running(self, mock_run, storage_manager):
        """Test starting server when already running."""
        server = WebServer(storage_manager, port=8084)
        server.running = True

        server.start()

        # Should not call Flask.run if already running
        mock_run.assert_not_called()

    @patch("mqtt_camera_loudness.web_server.Flask.run")
    def test_start_server_failure(self, mock_run, storage_manager):
        """Test server start failure."""
        server = WebServer(storage_manager, port=8085)

        # Mock start failure
        mock_run.side_effect = Exception("Port already in use")

        with pytest.raises(Exception, match="Port already in use"):
            server.start()

        assert not server.running

    def test_json_configuration(self, web_server):
        """Test Flask JSON configuration."""
        assert web_server.app.config["JSON_SORT_KEYS"] is False
