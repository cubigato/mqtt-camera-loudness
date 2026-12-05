"""Configuration module for MQTT Camera Loudness Monitor."""

import logging
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


class ConfigurationError(Exception):
    """Custom exception for configuration-related errors."""

    pass


class Config:
    """Configuration loader and validator."""

    def __init__(self, config_path: str = "config.yml"):
        """Initialize configuration loader.

        Args:
            config_path: Path to the configuration file
        """
        self.config_path = config_path
        self._config: Dict[str, Any] = {}
        self.logger = logging.getLogger(__name__)

    def load(self) -> None:
        """Load and validate configuration from YAML file.

        Raises:
            ConfigurationError: If configuration is invalid or file not found
        """
        try:
            config_file = Path(self.config_path)
            if not config_file.exists():
                raise ConfigurationError(
                    f"Configuration file not found: {self.config_path}"
                )

            with open(config_file, "r") as f:
                self._config = yaml.safe_load(f) or {}

            self._validate_config()
            self.logger.info(f"Configuration loaded from {self.config_path}")

        except yaml.YAMLError as e:
            raise ConfigurationError(f"Invalid YAML syntax in {self.config_path}: {e}")
        except Exception as e:
            raise ConfigurationError(f"Failed to load configuration: {e}")

    def _validate_config(self) -> None:
        """Validate the loaded configuration.

        Raises:
            ConfigurationError: If required fields are missing or invalid
        """
        # Validate MQTT configuration
        self._validate_mqtt_config()

        # Validate app configuration
        self._validate_app_config()

    def _validate_mqtt_config(self) -> None:
        """Validate MQTT configuration section."""
        mqtt_config = self._config.get("mqtt", {})

        if not isinstance(mqtt_config, dict):
            raise ConfigurationError("'mqtt' section must be a dictionary")

        # Validate required MQTT server
        server = mqtt_config.get("server")
        if not server:
            raise ConfigurationError("MQTT server is required (mqtt.server)")

        if not isinstance(server, str):
            raise ConfigurationError("MQTT server must be a string")

        # Validate server format (basic check)
        if not (server.startswith("mqtt://") or server.startswith("mqtts://")):
            raise ConfigurationError(
                "MQTT server must start with 'mqtt://' or 'mqtts://'"
            )

        # Username and password are optional but must be strings if provided
        user = mqtt_config.get("user")
        if user is not None and not isinstance(user, str):
            raise ConfigurationError("MQTT user must be a string")

        password = mqtt_config.get("password")
        if password is not None and not isinstance(password, str):
            raise ConfigurationError("MQTT password must be a string")

    def _validate_app_config(self) -> None:
        """Validate app configuration section."""
        app_config = self._config.get("app", {})

        if not isinstance(app_config, dict):
            raise ConfigurationError("'app' section must be a dictionary")

        duration = self.get_analysis_window_seconds()
        if type(duration) is not int or not 10 <= duration <= 3600 or duration % 10:
            raise ConfigurationError(
                "analysis_window_seconds must be a multiple of 10 between 10 and 3600"
            )
        thresholds = self.get_activity_thresholds()
        if not isinstance(thresholds, dict) or any(
            not isinstance(name, str)
            or type(value) not in (int, float)
            or not -160 <= value <= 0
            for name, value in thresholds.items()
        ):
            raise ConfigurationError(
                "activity_thresholds_dbfs must map camera names to dBFS thresholds (-160 to 0)"
            )

        # Validate database_path
        db_path = app_config.get("database_path")
        if db_path is not None and not isinstance(db_path, str):
            raise ConfigurationError("database_path must be a string")

        if self.get_storage_mode() not in ("sqlite", "memory"):
            raise ConfigurationError("storage_mode must be sqlite or memory")

        history_hours = self.get_memory_history_hours()
        if type(history_hours) is not int or not 1 <= history_hours <= 720:
            raise ConfigurationError("memory_history_hours must be between 1 and 720")

        stale_seconds = self.get_metrics_stale_after_seconds()
        if type(stale_seconds) is not int or stale_seconds < 1:
            raise ConfigurationError(
                "metrics_stale_after_seconds must be a positive integer"
            )

        # Validate web_port
        web_port = app_config.get("web_port")
        if web_port is not None:
            if not isinstance(web_port, int):
                raise ConfigurationError("web_port must be an integer")
            if web_port < 1 or web_port > 65535:
                raise ConfigurationError("web_port must be between 1 and 65535")

        # Validate buffer_duration_minutes
        buffer_duration = app_config.get("buffer_duration_minutes")
        if buffer_duration is not None:
            if not isinstance(buffer_duration, (int, float)):
                raise ConfigurationError("buffer_duration_minutes must be a number")
            if buffer_duration <= 0:
                raise ConfigurationError("buffer_duration_minutes must be positive")

        # Validate data_retention_days
        retention_days = self.get_data_retention_days()
        if type(retention_days) is not int or retention_days < 0:
            raise ConfigurationError(
                "data_retention_days must be a non-negative integer"
            )

        # Validate log_level
        log_level = app_config.get("log_level")
        if log_level is not None:
            if not isinstance(log_level, str):
                raise ConfigurationError("log_level must be a string")
            valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
            if log_level.upper() not in valid_levels:
                raise ConfigurationError(
                    f"log_level must be one of: {', '.join(valid_levels)}"
                )

    @property
    def mqtt(self) -> Dict[str, Any]:
        """Get MQTT configuration section."""
        return self._config.get("mqtt", {})

    @property
    def app(self) -> Dict[str, Any]:
        """Get app configuration section."""
        return self._config.get("app", {})

    def get_mqtt_server(self) -> str:
        """Get MQTT server URL."""
        return self.mqtt.get("server", "mqtt://localhost:1883")

    def get_mqtt_user(self) -> Optional[str]:
        """Get MQTT username."""
        return self.mqtt.get("user")

    def get_mqtt_password(self) -> Optional[str]:
        """Get MQTT password."""
        return self.mqtt.get("password")

    def get_analysis_window_seconds(self):
        return self.app.get("analysis_window_seconds", 300)

    def get_activity_thresholds(self):
        return self.app.get("activity_thresholds_dbfs", {})

    def get_database_path(self) -> str:
        """Get database file path."""
        return self.app.get("database_path", "./loudness.db")

    def get_storage_mode(self) -> str:
        """Get the history storage backend."""
        return self.app.get("storage_mode", "sqlite")

    def get_memory_history_hours(self) -> int:
        """Get the amount of history to keep in RAM."""
        return self.app.get("memory_history_hours", 24)

    def get_metrics_stale_after_seconds(self) -> int:
        """Get the maximum age of exported camera readings."""
        return self.app.get("metrics_stale_after_seconds", 120)

    def get_web_port(self) -> int:
        """Get web server port."""
        return self.app.get("web_port", 8080)

    def get_buffer_duration_minutes(self) -> int:
        """Get buffer duration in minutes."""
        return self.app.get("buffer_duration_minutes", 10)

    def get_data_retention_days(self) -> int:
        """Get data retention period in days."""
        retention_days = self.app.get("data_retention_days")
        return 30 if retention_days is None else retention_days

    def get_log_level(self) -> str:
        """Get logging level."""
        return self.app.get("log_level", "INFO")

    def to_dict(self) -> Dict[str, Any]:
        """Return the complete configuration as a dictionary."""
        return self._config.copy()
