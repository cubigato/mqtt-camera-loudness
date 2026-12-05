"""MQTT client module for receiving loudness data from Frigate cameras."""

import json
import logging
import threading
import time
from typing import Optional, TYPE_CHECKING, Any, Union
from urllib.parse import urlparse

import paho.mqtt.client as mqtt

if TYPE_CHECKING:
    from . import data_processor


class MQTTClient:
    """MQTT client for subscribing to Frigate camera audio levels."""

    def __init__(
        self,
        broker_url: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        data_processor: Optional["data_processor.DataProcessor"] = None,
    ):
        """Initialize MQTT client.

        Args:
            broker_url: MQTT broker URL (e.g., mqtt://localhost:1883)
            username: MQTT username (optional)
            password: MQTT password (optional)
            data_processor: Data processor instance to send received data to
        """
        self.logger = logging.getLogger(__name__)
        self.data_processor = data_processor

        # Parse broker URL
        parsed = urlparse(broker_url)
        self.host = parsed.hostname or "localhost"
        self.use_tls = parsed.scheme == "mqtts"
        self.port = parsed.port or (8883 if self.use_tls else 1883)
        self.username = username
        self.password = password

        # Client state
        self.client: Optional[mqtt.Client] = None
        self.connected = False
        self.running = False
        self.reconnect_thread: Optional[threading.Thread] = None

        # Reconnection settings
        self.reconnect_delay = 1.0  # Start with 1 second
        self.max_reconnect_delay = 60.0  # Max 60 seconds
        self.reconnect_backoff = 2.0  # Exponential backoff factor

        # Topic patterns
        self.audio_topics = ["frigate/+/audio/rms"]

        self._setup_client()

    def _setup_client(self) -> None:
        """Setup MQTT client with callbacks."""
        # Check if new API is available, fallback to old API for compatibility
        if hasattr(mqtt, "CallbackAPIVersion"):
            # New API (paho-mqtt >= 2.0) - use VERSION2 for modern callbacks
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)  # type: ignore
        else:
            # Old API (paho-mqtt < 2.0)
            self.client = mqtt.Client()

        # Ensure client was created successfully
        if self.client is not None:
            if self.use_tls:
                self.client.tls_set()

            # Set credentials if provided
            if self.username and self.password:
                self.client.username_pw_set(self.username, self.password)

            # Set callbacks based on API version
            if hasattr(mqtt, "CallbackAPIVersion"):
                # VERSION2 callbacks
                self.client.on_connect = self._on_connect_v2  # type: ignore
                self.client.on_disconnect = self._on_disconnect_v2  # type: ignore
                self.client.on_message = self._on_message_v2  # type: ignore
            else:
                # VERSION1 callbacks
                self.client.on_connect = self._on_connect_v1  # type: ignore
                self.client.on_disconnect = self._on_disconnect_v1  # type: ignore
                self.client.on_message = self._on_message_v1  # type: ignore
            self.client.on_log = self._on_log

            # Configure client options
            self.client.reconnect_delay_set(min_delay=1, max_delay=120)
        else:
            raise RuntimeError("Failed to create MQTT client")

    def _on_connect_v1(self, client, userdata, flags, rc):
        """VERSION1 callback wrapper."""
        self._on_connect_impl(client, userdata, flags, rc, None)

    def _on_connect_v2(self, client, userdata, flags, reason_code, properties):
        """VERSION2 callback wrapper."""
        # Convert ReasonCode to int with multiple fallback strategies
        try:
            if hasattr(reason_code, "value"):
                rc = reason_code.value
            elif hasattr(reason_code, "_value"):
                rc = reason_code._value
            else:
                rc = int(reason_code)
        except (TypeError, ValueError, AttributeError):
            # Fallback: treat as 0 (success) if conversion fails
            self.logger.warning(
                f"Could not convert reason_code {reason_code}, assuming success"
            )
            rc = 0
        self._on_connect_impl(client, userdata, flags, rc, properties)

    def _on_connect_impl(self, client, userdata, flags, rc, properties):
        """Internal connect handler for both API versions."""
        if rc == 0:
            self.connected = True
            self.reconnect_delay = 1.0  # Reset reconnect delay
            self.logger.info(f"Connected to MQTT broker at {self.host}:{self.port}")

            # Subscribe to audio topics
            for topic in self.audio_topics:
                client.subscribe(topic)
                self.logger.info(f"Subscribed to topic: {topic}")
        else:
            self.connected = False
            error_messages = {
                1: "Connection refused - incorrect protocol version",
                2: "Connection refused - invalid client identifier",
                3: "Connection refused - server unavailable",
                4: "Connection refused - bad username or password",
                5: "Connection refused - not authorised",
            }
            error_msg = error_messages.get(rc, f"Connection failed with code {rc}")
            self.logger.error(f"Failed to connect to MQTT broker: {error_msg}")

    def _on_disconnect_v1(self, client, userdata, rc):
        """VERSION1 callback wrapper."""
        self._on_disconnect_impl(client, userdata, rc, None)

    def _on_disconnect_v2(self, client, userdata, flags, reason_code, properties):
        """VERSION2 callback wrapper."""
        # Convert ReasonCode to int with multiple fallback strategies
        try:
            if hasattr(reason_code, "value"):
                rc = reason_code.value
            elif hasattr(reason_code, "_value"):
                rc = reason_code._value
            else:
                rc = int(reason_code)
        except (TypeError, ValueError, AttributeError):
            # Fallback: treat as non-zero (error) for disconnect
            self.logger.warning(
                f"Could not convert reason_code {reason_code}, assuming error"
            )
            rc = 1
        self._on_disconnect_impl(client, userdata, rc, properties)

    def _on_disconnect_impl(self, client, userdata, rc, properties):
        """Internal disconnect handler for both API versions."""
        self.connected = False
        if rc != 0:
            self.logger.warning(f"Unexpected disconnect from MQTT broker (code {rc})")
            if self.running:
                self._schedule_reconnect()
        else:
            self.logger.info("Disconnected from MQTT broker")

    def _on_message_v1(self, client, userdata, msg):
        """VERSION1 callback wrapper."""
        self._on_message_impl(client, userdata, msg, None)

    def _on_message_v2(self, client, userdata, msg):
        """VERSION2 callback wrapper."""
        self._on_message_impl(client, userdata, msg, None)

    def _on_message_impl(self, client, userdata, msg, properties):
        """Internal message handler for both API versions."""
        try:
            # Parse topic to extract camera name and metric type
            topic_parts = msg.topic.split("/")
            if (
                len(topic_parts) == 4
                and topic_parts[0] == "frigate"
                and topic_parts[1]
                and topic_parts[2:] == ["audio", "rms"]
                and not msg.retain
            ):
                camera_name = topic_parts[1]
                metric_type = topic_parts[3]

                # Parse message payload
                try:
                    # Try to parse as JSON first
                    payload_str = msg.payload.decode("utf-8")
                    payload: Union[dict, Any] = json.loads(payload_str)

                    if isinstance(payload, dict) and "value" in payload:
                        value = payload["value"]
                        if type(value) in (int, float, str):
                            loudness_value = float(value)
                        else:
                            raise ValueError(f"Invalid value type: {type(value)}")
                    elif type(payload) in (int, float, str):
                        loudness_value = float(payload)
                    else:
                        raise ValueError(f"Unexpected payload format: {type(payload)}")
                except (json.JSONDecodeError, KeyError, ValueError):
                    # Fall back to parsing as plain float
                    try:
                        loudness_value = float(msg.payload.decode("utf-8"))
                    except (ValueError, UnicodeDecodeError) as parse_error:
                        self.logger.error(f"Failed to parse payload: {parse_error}")
                        return

                self.logger.debug(
                    f"Received audio data: camera={camera_name}, "
                    f"type={metric_type}, value={loudness_value}"
                )

                # Forward to data processor
                if self.data_processor:
                    self.data_processor.process_loudness_data(
                        camera_name=camera_name,
                        loudness_value=loudness_value,
                        metric_type=metric_type,
                    )

        except (ValueError, TypeError, UnicodeDecodeError) as e:
            self.logger.warning(f"Failed to parse message from topic {msg.topic}: {e}")
        except Exception as e:
            self.logger.error(
                f"Unexpected error processing message from {msg.topic}: {e}"
            )

    def _on_log(self, client, userdata, level, buf) -> None:
        """Callback for MQTT client logging."""
        # Only log errors and warnings to avoid spam
        if level <= mqtt.MQTT_LOG_WARNING:
            self.logger.debug(f"MQTT: {buf}")

    def _schedule_reconnect(self) -> None:
        """Schedule reconnection attempt with exponential backoff."""
        if not self.running:
            return

        if self.reconnect_thread and self.reconnect_thread.is_alive():
            return  # Reconnection already in progress

        self.reconnect_thread = threading.Thread(
            target=self._reconnect_loop, daemon=True
        )
        self.reconnect_thread.start()

    def _reconnect_loop(self) -> None:
        """Reconnection loop with exponential backoff."""
        while self.running and not self.connected:
            self.logger.info(
                f"Attempting to reconnect in {self.reconnect_delay} seconds..."
            )
            time.sleep(self.reconnect_delay)

            if not self.running:
                break

            try:
                self.logger.info("Attempting to reconnect to MQTT broker...")
                if self.client is not None:
                    self.client.reconnect()
                    # If reconnect() doesn't raise an exception, connection callback
                    # will handle the rest
                    break
                else:
                    self.logger.error("MQTT client is None, cannot reconnect")
                    break
            except Exception as e:
                self.logger.warning(f"Reconnection attempt failed: {e}")
                # Increase delay for next attempt (exponential backoff)
                new_delay = self.reconnect_delay * self.reconnect_backoff
                self.reconnect_delay = min(new_delay, self.max_reconnect_delay)

    def start(self) -> None:
        """Start the MQTT client."""
        if self.running:
            self.logger.warning("MQTT client is already running")
            return

        self.running = True
        self.logger.info(f"Starting MQTT client, connecting to {self.host}:{self.port}")

        try:
            if self.client is not None:
                self.client.connect(self.host, self.port, 60)
                self.client.loop_start()
            else:
                raise RuntimeError("MQTT client not initialized")
        except Exception as e:
            self.logger.error(f"Failed to start MQTT client: {e}")
            self.running = False
            raise

    def stop(self) -> None:
        """Stop the MQTT client."""
        if not self.running:
            return

        self.logger.info("Stopping MQTT client")
        self.running = False

        if self.client:
            self.client.loop_stop()
            if self.connected:
                self.client.disconnect()

        # Wait for reconnect thread to finish
        if self.reconnect_thread and self.reconnect_thread.is_alive():
            self.reconnect_thread.join(timeout=5.0)

    def is_connected(self) -> bool:
        """Check if client is connected to broker."""
        return self.connected

    def get_status(self) -> dict:
        """Get current client status."""
        return {
            "connected": self.connected,
            "running": self.running,
            "broker_host": self.host,
            "broker_port": self.port,
            "subscribed_topics": self.audio_topics,
        }
