"""Tests for main application module."""

import pytest
import tempfile
import signal
import sqlite3
from pathlib import Path
from unittest.mock import ANY, Mock, patch

from mqtt_camera_loudness.main import (
    Application,
    RETENTION_CLEANUP_INTERVAL_SECONDS,
    RETENTION_CLEANUP_RETRY_SECONDS,
)
from mqtt_camera_loudness.config import ConfigurationError


class TestApplication:
    """Test cases for Application class."""

    @pytest.fixture
    def temp_config(self):
        """Create a temporary config file for testing."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883
  user: testuser
  password: testpass

app:
  database_path: ./test.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write(config_content)
            config_path = f.name
        yield config_path
        # Cleanup
        Path(config_path).unlink(missing_ok=True)

    @pytest.fixture
    def app(self, temp_config):
        """Create an Application instance for testing."""
        return Application(temp_config)

    def test_init(self, temp_config):
        """Test application initialization."""
        app = Application(temp_config)

        assert app.config is not None
        assert app.running is False
        assert app.storage_manager is None
        assert app.data_processor_instance is None
        assert app.mqtt_client_instance is None
        assert app.web_server_instance is None
        assert app.web_thread is None

    def test_init_default_config(self):
        """Test initialization with default config path."""
        app = Application()
        assert app.config is not None

    def test_load_config_success(self, app):
        """Test successful configuration loading."""
        app.load_config()

        # Should not raise any exception
        assert app.config.get_mqtt_server() == "mqtt://localhost:1883"
        assert app.config.get_mqtt_user() == "testuser"

    def test_load_config_configuration_error(self, app):
        """Test configuration error handling."""
        with patch.object(
            app.config, "load", side_effect=ConfigurationError("Test error")
        ):
            with pytest.raises(SystemExit) as exc_info:
                app.load_config()
            assert exc_info.value.code == 1

    def test_load_config_general_error(self, app):
        """Test general error handling during config loading."""
        with patch.object(app.config, "load", side_effect=Exception("Test error")):
            with pytest.raises(SystemExit) as exc_info:
                app.load_config()
            assert exc_info.value.code == 1

    @patch("mqtt_camera_loudness.main.logging.basicConfig")
    def test_setup_logging(self, mock_logging, app):
        """Test logging setup."""
        app.load_config()
        app.setup_logging()

        mock_logging.assert_called_once()
        args, kwargs = mock_logging.call_args
        assert kwargs["level"] == 20  # INFO level

    @patch("mqtt_camera_loudness.main.storage.StorageManager")
    @patch("mqtt_camera_loudness.main.data_processor.DataProcessor")
    @patch("mqtt_camera_loudness.main.mqtt_client.MQTTClient")
    @patch("mqtt_camera_loudness.main.web_server.WebServer")
    def test_initialize_components(
        self, mock_web_class, mock_mqtt_class, mock_dp_class, mock_storage_class, app
    ):
        """Test component initialization."""
        mock_storage = Mock()
        mock_dp = Mock()
        mock_mqtt = Mock()
        mock_web = Mock()

        mock_storage_class.return_value = mock_storage
        mock_dp_class.return_value = mock_dp
        mock_mqtt_class.return_value = mock_mqtt
        mock_web_class.return_value = mock_web

        app.load_config()
        app.initialize_components()

        # Check storage manager
        assert app.storage_manager == mock_storage
        mock_storage_class.assert_called_once_with("./test.db")

        # Check data processor
        assert app.data_processor_instance == mock_dp
        mock_dp_class.assert_called_once_with(
            storage_manager=mock_storage, window_seconds=300, thresholds={}, metrics=ANY
        )

        # Check MQTT client
        assert app.mqtt_client_instance == mock_mqtt
        mock_mqtt_class.assert_called_once_with(
            broker_url="mqtt://localhost:1883",
            username="testuser",
            password="testpass",
            data_processor=mock_dp,
        )

        # Check web server
        assert app.web_server_instance == mock_web
        mock_web_class.assert_called_once_with(
            storage_manager=mock_storage,
            port=8080,
            metrics=mock_dp_class.call_args.kwargs["metrics"],
        )

    def test_initialize_components_error(self, app):
        """Test component initialization with error."""
        app.load_config()

        with patch(
            "mqtt_camera_loudness.main.storage.StorageManager",
            side_effect=Exception("Storage error"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                app.initialize_components()
            assert exc_info.value.code == 1

    def test_start_and_stop(self, app):
        """Test application start and stop."""
        # Setup mocks
        mock_mqtt = Mock()
        mock_web = Mock()
        mock_storage = Mock()

        app.mqtt_client_instance = mock_mqtt
        app.web_server_instance = mock_web
        app.storage_manager = mock_storage
        app.data_processor_instance = Mock()

        # Mock the main loop to exit immediately
        with patch(
            "mqtt_camera_loudness.main.time.sleep", side_effect=KeyboardInterrupt()
        ):
            app.start()

        # Verify components were started and stopped
        mock_mqtt.start.assert_called_once()
        mock_mqtt.stop.assert_called_once()
        mock_web.stop.assert_called_once()
        mock_storage.close.assert_called_once()
        app.data_processor_instance.start_background_processing.assert_called_once()
        app.data_processor_instance.stop_background_processing.assert_called_once()

    def test_mqtt_startup_error_propagates(self, app):
        app.mqtt_client_instance = Mock()
        app.mqtt_client_instance.start.side_effect = ConnectionRefusedError
        app.storage_manager = Mock()

        with pytest.raises(ConnectionRefusedError):
            app.start()

        assert app.running is False
        app.storage_manager.close.assert_called_once()

    def test_stop_when_not_running(self, app):
        """Test stop when application is not running."""
        app.running = False
        app.stop()  # Should not raise any errors

    @pytest.mark.parametrize(
        "retention_days,first_result,delay,expected_counts",
        [
            (30, 0, RETENTION_CLEANUP_INTERVAL_SECONDS, [1, 1, 2]),
            (
                30,
                sqlite3.OperationalError("database is locked"),
                RETENTION_CLEANUP_RETRY_SECONDS,
                [1, 1, 2],
            ),
            (0, 0, RETENTION_CLEANUP_INTERVAL_SECONDS, [0, 0, 0]),
        ],
        ids=["hourly", "retry-after-lock", "disabled"],
    )
    def test_retention_schedule(
        self, app, monkeypatch, retention_days, first_result, delay, expected_counts
    ):
        app.mqtt_client_instance = Mock()
        app.web_server_instance = Mock()
        app.storage_manager = Mock()
        cleanup = app.storage_manager.cleanup_old_data
        cleanup.side_effect = [first_result, 0]
        observed_counts = []
        elapsed = 0
        steps = iter((delay - 1, 1))

        def advance_time(_seconds):
            nonlocal elapsed
            observed_counts.append(cleanup.call_count)
            step = next(steps, None)
            if step is None:
                raise KeyboardInterrupt
            elapsed += step

        clock = Mock(monotonic=lambda: elapsed, sleep=advance_time)
        monkeypatch.setattr("mqtt_camera_loudness.main.time", clock)
        monkeypatch.setattr(
            app.config, "get_data_retention_days", lambda: retention_days
        )
        app.start()

        assert observed_counts == expected_counts
        assert all(call.args == (retention_days,) for call in cleanup.call_args_list)

    def test_stop_with_missing_components(self, app):
        """Test stop with some missing components."""
        app.running = True
        app.stop()
        # Should not raise errors even with None components

    def test_signal_during_cleanup_defers_shutdown(self, app):
        app.mqtt_client_instance = Mock()
        app.web_server_instance = Mock()
        app.storage_manager = Mock()
        stopped_during_cleanup = []

        def request_shutdown(_retention_days):
            app.signal_handler(signal.SIGINT, None)
            stopped_during_cleanup.append(app.mqtt_client_instance.stop.called)

        app.storage_manager.cleanup_old_data.side_effect = request_shutdown
        with patch(
            "mqtt_camera_loudness.main.time.sleep",
            side_effect=[None, KeyboardInterrupt],
        ) as sleep:
            app.start()

        assert stopped_during_cleanup == [False]
        sleep.assert_called_once()
        app.mqtt_client_instance.stop.assert_called_once()


class TestMainFunction:
    """Test the main function."""

    @patch("sys.argv", ["mqtt-camera-loudness"])
    @patch("mqtt_camera_loudness.main.Application")
    def test_main_function_basic(self, mock_app_class):
        """Test the main function with basic arguments."""
        from mqtt_camera_loudness.main import main

        mock_app = Mock()
        mock_app_class.return_value = mock_app

        # Mock the methods that would be called
        mock_app.load_config = Mock()
        mock_app.setup_logging = Mock()
        mock_app.initialize_components = Mock()
        mock_app.start = Mock()

        main()

        mock_app_class.assert_called_once_with("config.yml")
        mock_app.load_config.assert_called_once()
        mock_app.setup_logging.assert_called_once()
        mock_app.initialize_components.assert_called_once()
        mock_app.start.assert_called_once()

    @patch("sys.argv", ["mqtt-camera-loudness", "--config", "custom.yml"])
    @patch("mqtt_camera_loudness.main.Application")
    def test_main_with_custom_config(self, mock_app_class):
        """Test main function with custom config."""
        from mqtt_camera_loudness.main import main

        mock_app = Mock()
        mock_app_class.return_value = mock_app

        # Mock the methods
        mock_app.load_config = Mock()
        mock_app.setup_logging = Mock()
        mock_app.initialize_components = Mock()
        mock_app.start = Mock()

        main()

        mock_app_class.assert_called_once_with("custom.yml")

    @patch("sys.argv", ["mqtt-camera-loudness", "--web-only"])
    @patch("mqtt_camera_loudness.main.signal.signal")
    @patch("mqtt_camera_loudness.main.Application")
    def test_main_web_only_mode(self, mock_app_class, mock_signal):
        """Test main function in web-only mode."""
        from mqtt_camera_loudness.main import main

        mock_app = Mock()
        mock_app_class.return_value = mock_app

        # Mock the methods
        mock_app.load_config = Mock()
        mock_app.setup_logging = Mock()
        mock_app.initialize_components = Mock()
        mock_web_server = Mock()
        mock_app.web_server_instance = mock_web_server

        main()

        mock_app_class.assert_called_once_with("config.yml")
        mock_app.load_config.assert_called_once()
        mock_app.setup_logging.assert_called_once()
        mock_app.initialize_components.assert_called_once()
        mock_web_server.start.assert_called_once()
        mock_signal.assert_called_once_with(signal.SIGTERM, signal.default_int_handler)
        mock_app.storage_manager.close.assert_called_once()
        # start() should not be called in web-only mode
        mock_app.start.assert_not_called()

    @patch("sys.argv", ["mqtt-camera-loudness"])
    @patch("mqtt_camera_loudness.main.signal.signal")
    @patch("mqtt_camera_loudness.main.Application")
    def test_signal_handlers_setup(self, mock_app_class, mock_signal):
        """Test that signal handlers are set up correctly."""
        from mqtt_camera_loudness.main import main

        mock_app = Mock()
        mock_app_class.return_value = mock_app

        # Mock the methods
        mock_app.load_config = Mock()
        mock_app.setup_logging = Mock()
        mock_app.initialize_components = Mock()
        mock_app.start = Mock()

        main()

        # Verify signal handlers were registered
        assert mock_signal.call_count == 2
        signal_calls = mock_signal.call_args_list

        # Check SIGINT and SIGTERM were registered
        registered_signals = [call[0][0] for call in signal_calls]
        assert signal.SIGINT in registered_signals
        assert signal.SIGTERM in registered_signals
