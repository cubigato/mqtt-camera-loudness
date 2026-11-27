"""Tests for MQTT client module."""

import pytest

from unittest.mock import Mock, call, patch

from mqtt_camera_loudness.mqtt_client import MQTTClient


class TestMQTTClient:
    """Test cases for MQTTClient class."""

    def test_init(self):
        """Test MQTT client initialization."""
        data_processor = Mock()
        client = MQTTClient(
            broker_url="mqtt://localhost:1883",
            username="testuser",
            password="testpass",
            data_processor=data_processor,
        )

        assert client.host == "localhost"
        assert client.port == 1883
        assert client.username == "testuser"
        assert client.password == "testpass"
        assert client.data_processor == data_processor
        assert not client.connected
        assert not client.running

    def test_init_with_url_port(self):
        """Test MQTT client initialization with port in URL."""
        client = MQTTClient("mqtt://example.com:8883")

        assert client.host == "example.com"
        assert client.port == 8883

    def test_init_default_port(self):
        """Test MQTT client initialization with default port."""
        client = MQTTClient("mqtt://example.com")

        assert client.host == "example.com"
        assert client.port == 1883

    @pytest.mark.parametrize(
        "url,port",
        [("mqtts://example.com", 8883), ("mqtts://example.com:9883", 9883)],
    )
    @patch("mqtt_camera_loudness.mqtt_client.mqtt.Client")
    def test_secure_url_enables_tls(self, mock_client_class, url, port):
        client = MQTTClient(url)
        client.start()

        broker = mock_client_class.return_value
        assert client.port == port
        broker.tls_set.assert_called_once_with()
        broker.connect.assert_called_once_with("example.com", port, 60)
        tls_setup = broker.mock_calls.index(call.tls_set())
        connect = broker.mock_calls.index(call.connect("example.com", port, 60))
        assert tls_setup < connect

    @patch("mqtt_camera_loudness.mqtt_client.mqtt.Client")
    def test_setup_client(self, mock_client_class):
        """Test client setup."""
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        data_processor = Mock()
        MQTTClient(
            broker_url="mqtt://localhost:1883",
            username="testuser",
            password="testpass",
            data_processor=data_processor,
        )

        # Verify client was created and configured
        mock_client_class.assert_called_once()
        mock_client.username_pw_set.assert_called_once_with("testuser", "testpass")
        mock_client.tls_set.assert_not_called()

        # Verify callbacks were set
        assert mock_client.on_connect is not None
        assert mock_client.on_disconnect is not None
        assert mock_client.on_message is not None
        assert mock_client.on_log is not None

    def test_on_connect_success(self):
        """Test successful connection callback."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        mock_client = Mock()

        # Simulate successful connection (rc=0)
        client._on_connect_impl(mock_client, None, None, 0, None)

        assert client.connected is True
        # Should subscribe to audio topics
        expected_calls = [(("frigate/+/audio/dBFS",),), (("frigate/+/audio/rms",),)]
        mock_client.subscribe.assert_has_calls(expected_calls, any_order=True)

    def test_on_connect_failure(self):
        """Test failed connection callback."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        mock_client = Mock()

        # Simulate failed connection (rc=4 = bad credentials)
        client._on_connect_impl(mock_client, None, None, 4, None)

        assert client.connected is False
        mock_client.subscribe.assert_not_called()

    def test_on_disconnect(self):
        """Test disconnect callback."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)
        client.connected = True

        # Simulate clean disconnect (rc=0)
        client._on_disconnect_impl(None, None, 0, None)

        assert client.connected is False

    def test_on_message_dbfs(self):
        """Test message processing for dBFS data."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        # Create mock message
        mock_msg = Mock()
        mock_msg.topic = "frigate/camera1/audio/dBFS"
        mock_msg.payload.decode.return_value = "-20.5"

        client._on_message_impl(None, None, mock_msg, None)

        # Verify data processor was called
        data_processor.process_loudness_data.assert_called_once_with(
            camera_name="camera1", loudness_value=-20.5, metric_type="dBFS"
        )

    def test_on_message_rms(self):
        """Test message processing for RMS data."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        # Create mock message
        mock_msg = Mock()
        mock_msg.topic = "frigate/camera2/audio/rms"
        mock_msg.payload.decode.return_value = "0.025"

        client._on_message_impl(None, None, mock_msg, None)

        # Verify data processor was called
        data_processor.process_loudness_data.assert_called_once_with(
            camera_name="camera2", loudness_value=0.025, metric_type="rms"
        )

    def test_on_message_json_payload(self):
        """Test message processing with JSON payload."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        # Create mock message with JSON payload
        mock_msg = Mock()
        mock_msg.topic = "frigate/camera1/audio/dBFS"
        mock_msg.payload.decode.return_value = '{"value": -18.5}'

        client._on_message_impl(None, None, mock_msg, None)

        # Verify data processor was called with extracted value
        data_processor.process_loudness_data.assert_called_once_with(
            camera_name="camera1", loudness_value=-18.5, metric_type="dBFS"
        )

    def test_on_message_invalid_topic(self):
        """Test message processing with invalid topic."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        # Create mock message with invalid topic
        mock_msg = Mock()
        mock_msg.topic = "invalid/topic"
        mock_msg.payload.decode.return_value = "-20.5"

        client._on_message_impl(None, None, mock_msg, None)

        # Verify data processor was not called
        data_processor.process_loudness_data.assert_not_called()

    def test_on_message_invalid_payload(self):
        """Test message processing with invalid payload."""
        data_processor = Mock()
        client = MQTTClient("mqtt://localhost:1883", data_processor=data_processor)

        # Create mock message with invalid payload
        mock_msg = Mock()
        mock_msg.topic = "frigate/camera1/audio/dBFS"
        mock_msg.payload.decode.return_value = "invalid_float"

        client._on_message_impl(None, None, mock_msg, None)

        # Verify data processor was not called
        data_processor.process_loudness_data.assert_not_called()

    @patch("mqtt_camera_loudness.mqtt_client.mqtt.Client")
    def test_start(self, mock_client_class):
        """Test starting the MQTT client."""
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        client = MQTTClient("mqtt://localhost:1883")
        client.start()

        assert client.running is True
        mock_client.connect.assert_called_once_with("localhost", 1883, 60)
        mock_client.loop_start.assert_called_once()

    @patch("mqtt_camera_loudness.mqtt_client.mqtt.Client")
    def test_stop(self, mock_client_class):
        """Test stopping the MQTT client."""
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        client = MQTTClient("mqtt://localhost:1883")
        client.running = True
        client.connected = True

        client.stop()

        assert client.running is False
        mock_client.loop_stop.assert_called_once()
        mock_client.disconnect.assert_called_once()

    def test_get_status(self):
        """Test getting client status."""
        client = MQTTClient("mqtt://localhost:1883")
        client.connected = True
        client.running = True

        status = client.get_status()

        expected_status = {
            "connected": True,
            "running": True,
            "broker_host": "localhost",
            "broker_port": 1883,
            "subscribed_topics": ["frigate/+/audio/dBFS", "frigate/+/audio/rms"],
        }

        assert status == expected_status
