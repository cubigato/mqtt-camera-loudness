"""Tests for configuration module."""

import pytest
import tempfile
import os


from mqtt_camera_loudness.config import Config, ConfigurationError


class TestConfig:
    """Test configuration loading and validation."""

    def create_temp_config(self, content: str) -> str:
        """Create a temporary config file with given content."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            f.write(content)
            return f.name

    def teardown_method(self):
        """Clean up temporary files."""
        # This will be called after each test method
        pass

    def test_load_valid_config(self):
        """Test loading a valid configuration."""
        config_content = """
mqtt:
  server: mqtt://test.example.com:1883
  user: testuser
  password: testpass

app:
  database_path: ./test.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            config.load()

            # Test MQTT settings
            assert config.get_mqtt_server() == "mqtt://test.example.com:1883"
            assert config.get_mqtt_user() == "testuser"
            assert config.get_mqtt_password() == "testpass"

            # Test app settings
            assert config.get_database_path() == "./test.db"
            assert config.get_web_port() == 8080
            assert config.get_buffer_duration_minutes() == 10
            assert config.get_data_retention_days() == 30
            assert config.get_log_level() == "INFO"

        finally:
            os.unlink(config_file)

    def test_load_minimal_config(self):
        """Test loading configuration with only required fields."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            config.load()

            # Required field
            assert config.get_mqtt_server() == "mqtt://localhost:1883"

            # Optional fields should have defaults
            assert config.get_mqtt_user() is None
            assert config.get_mqtt_password() is None
            assert config.get_database_path() == "./loudness.db"
            assert config.get_web_port() == 8080
            assert config.get_buffer_duration_minutes() == 10
            assert config.get_data_retention_days() == 30
            assert config.get_log_level() == "INFO"

        finally:
            os.unlink(config_file)

    def test_file_not_found(self):
        """Test error when configuration file doesn't exist."""
        config = Config("nonexistent.yml")

        with pytest.raises(ConfigurationError, match="Configuration file not found"):
            config.load()

    @pytest.mark.parametrize("retention_days", ["-1", "1.5", "false"])
    def test_invalid_data_retention(self, tmp_path, retention_days):
        config_file = tmp_path / "retention.yml"
        config_file.write_text(
            "mqtt:\n  server: mqtt://localhost\n"
            f"app:\n  data_retention_days: {retention_days}\n"
        )

        with pytest.raises(ConfigurationError, match="data_retention_days"):
            Config(str(config_file)).load()

    @pytest.mark.parametrize("setting,expected", [("0", 0), ("null", 30)])
    def test_data_retention_configuration(self, tmp_path, setting, expected):
        config_file = tmp_path / "retention.yml"
        config_file.write_text(
            "mqtt:\n  server: mqtt://localhost\n"
            f"app:\n  data_retention_days: {setting}\n"
        )
        config = Config(str(config_file))
        config.load()

        assert config.get_data_retention_days() == expected

    def test_invalid_yaml(self):
        """Test error with invalid YAML syntax."""
        config_content = """
mqtt:
  server: mqtt://test.com
  invalid: [unclosed list
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="Invalid YAML syntax"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_missing_mqtt_server(self):
        """Test error when MQTT server is missing."""
        config_content = """
mqtt:
  user: testuser
  password: testpass
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="MQTT server is required"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_invalid_mqtt_server_format(self):
        """Test error with invalid MQTT server format."""
        config_content = """
mqtt:
  server: invalid-url
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="MQTT server must start with"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_invalid_web_port(self):
        """Test error with invalid web port."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883

app:
  web_port: 99999
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(
                ConfigurationError, match="web_port must be between 1 and 65535"
            ):
                config.load()
        finally:
            os.unlink(config_file)

    def test_invalid_web_port_type(self):
        """Test error when web port is not an integer."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883

app:
  web_port: "8080"
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="web_port must be an integer"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_invalid_buffer_duration(self):
        """Test error with invalid buffer duration."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883

app:
  buffer_duration_minutes: -5
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(
                ConfigurationError, match="buffer_duration_minutes must be positive"
            ):
                config.load()
        finally:
            os.unlink(config_file)

    def test_invalid_log_level(self):
        """Test error with invalid log level."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883

app:
  log_level: INVALID
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="log_level must be one of"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_mqtts_server_valid(self):
        """Test that MQTTS URLs are accepted."""
        config_content = """
mqtt:
  server: mqtts://secure.example.com:8883
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            config.load()  # Should not raise
            assert config.get_mqtt_server() == "mqtts://secure.example.com:8883"
        finally:
            os.unlink(config_file)

    def test_mqtt_section_not_dict(self):
        """Test error when mqtt section is not a dictionary."""
        config_content = """
mqtt: "not a dict"
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(
                ConfigurationError, match="'mqtt' section must be a dictionary"
            ):
                config.load()
        finally:
            os.unlink(config_file)

    def test_app_section_not_dict(self):
        """Test error when app section is not a dictionary."""
        config_content = """
mqtt:
  server: mqtt://localhost:1883

app: "not a dict"
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(
                ConfigurationError, match="'app' section must be a dictionary"
            ):
                config.load()
        finally:
            os.unlink(config_file)

    def test_to_dict(self):
        """Test converting configuration to dictionary."""
        config_content = """
mqtt:
  server: mqtt://test.com:1883
  user: testuser

app:
  web_port: 9000
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            config.load()

            config_dict = config.to_dict()
            assert config_dict["mqtt"]["server"] == "mqtt://test.com:1883"
            assert config_dict["mqtt"]["user"] == "testuser"
            assert config_dict["app"]["web_port"] == 9000

        finally:
            os.unlink(config_file)

    def test_empty_config_file(self):
        """Test handling of empty configuration file."""
        config_content = ""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            with pytest.raises(ConfigurationError, match="MQTT server is required"):
                config.load()
        finally:
            os.unlink(config_file)

    def test_config_properties(self):
        """Test configuration property accessors."""
        config_content = """
mqtt:
  server: mqtt://test.com:1883
  user: testuser
  password: testpass

app:
  database_path: ./custom.db
  web_port: 9090
"""
        config_file = self.create_temp_config(config_content)

        try:
            config = Config(config_file)
            config.load()

            # Test property accessors
            mqtt_config = config.mqtt
            assert mqtt_config["server"] == "mqtt://test.com:1883"
            assert mqtt_config["user"] == "testuser"

            app_config = config.app
            assert app_config["database_path"] == "./custom.db"
            assert app_config["web_port"] == 9090

        finally:
            os.unlink(config_file)
