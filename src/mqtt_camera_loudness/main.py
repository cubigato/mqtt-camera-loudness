"""Main entry point for MQTT Camera Loudness Monitor."""

import argparse
import logging
import signal
import sys
import threading
import time
from typing import TYPE_CHECKING, Optional

from . import config, data_processor, mqtt_client, storage, web_server


class Application:
    """Main application class that orchestrates all components."""

    def __init__(self, config_path: str = "config.yml"):
        """Initialize the application with configuration."""
        self.config = config.Config(config_path)
        self.logger = logging.getLogger(__name__)
        self.running = False

        # Components
        self.storage_manager: Optional[storage.StorageManager] = None
        self.data_processor_instance: Optional[data_processor.DataProcessor] = None
        self.mqtt_client_instance: Optional[mqtt_client.MQTTClient] = None
        self.web_server_instance: Optional[web_server.WebServer] = None

        # Threads
        self.web_thread: Optional[threading.Thread] = None

    def load_config(self) -> None:
        """Load configuration from YAML file."""
        try:
            self.config.load()
        except config.ConfigurationError as e:
            self.logger.error(f"Configuration error: {e}")
            sys.exit(1)
        except Exception as e:
            self.logger.error(f"Failed to load configuration: {e}")
            sys.exit(1)

    def setup_logging(self) -> None:
        """Configure logging for the application."""
        log_level = self.config.get_log_level()

        logging.basicConfig(
            level=getattr(logging, log_level.upper()),
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            handlers=[
                logging.StreamHandler(),
                logging.FileHandler("mqtt-camera-loudness.log"),
            ],
        )

        self.logger.info("Logging configured")

    def initialize_components(self) -> None:
        """Initialize all application components."""
        try:
            # Initialize storage
            db_path = self.config.get_database_path()
            self.storage_manager = storage.StorageManager(db_path)

            # Initialize data processor
            buffer_duration = self.config.get_buffer_duration_minutes()
            self.data_processor_instance = data_processor.DataProcessor(
                storage_manager=self.storage_manager,
                buffer_duration_minutes=buffer_duration,
            )

            # Initialize MQTT client
            self.mqtt_client_instance = mqtt_client.MQTTClient(
                broker_url=self.config.get_mqtt_server(),
                username=self.config.get_mqtt_user(),
                password=self.config.get_mqtt_password(),
                data_processor=self.data_processor_instance,
            )

            # Initialize web server
            web_port = self.config.get_web_port()
            self.web_server_instance = web_server.WebServer(
                storage_manager=self.storage_manager, port=web_port
            )

            self.logger.info("All components initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize components: {e}")
            sys.exit(1)

    def start(self) -> None:
        """Start the application."""
        self.logger.info("Starting MQTT Camera Loudness Monitor")
        self.running = True

        try:
            # Start MQTT client
            if self.mqtt_client_instance is not None:
                self.mqtt_client_instance.start()
            else:
                raise RuntimeError("MQTT client not initialized")

            # Start web server in separate thread
            if self.web_server_instance is not None:
                self.web_thread = threading.Thread(
                    target=self.web_server_instance.start, daemon=True
                )
                self.web_thread.start()
            else:
                raise RuntimeError("Web server not initialized")

            self.logger.info("Application started successfully")

            # Main loop
            while self.running:
                time.sleep(1)

        except KeyboardInterrupt:
            self.logger.info("Received interrupt signal")
        except Exception as e:
            self.logger.error(f"Application error: {e}")
        finally:
            self.stop()

    def stop(self) -> None:
        """Stop the application gracefully."""
        if not self.running:
            return

        self.logger.info("Stopping application")
        self.running = False

        # Stop MQTT client
        if self.mqtt_client_instance:
            self.mqtt_client_instance.stop()

        # Stop web server
        if self.web_server_instance:
            self.web_server_instance.stop()

        # Close storage
        if self.storage_manager:
            self.storage_manager.close()

        self.logger.info("Application stopped")

    def signal_handler(self, signum, frame):
        """Handle system signals for graceful shutdown."""
        self.logger.info(f"Received signal {signum}")
        self.stop()


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(description="MQTT Camera Loudness Monitor")
    parser.add_argument(
        "-c",
        "--config",
        default="config.yml",
        help="Path to configuration file (default: config.yml)",
    )
    parser.add_argument(
        "--web-only",
        action="store_true",
        help="Run only the web server (no MQTT monitoring)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"mqtt-camera-loudness {__import__('mqtt_camera_loudness').__version__}",
    )

    args = parser.parse_args()

    # Create application
    app = Application(args.config)

    # Load configuration
    app.load_config()

    # Setup logging
    app.setup_logging()

    # Setup signal handlers
    signal.signal(signal.SIGINT, app.signal_handler)
    signal.signal(signal.SIGTERM, app.signal_handler)

    # Initialize and start
    app.initialize_components()

    if args.web_only:
        # Start only web server
        app.logger.info("Starting in web-only mode")
        if app.web_server_instance is not None:
            app.web_server_instance.start()
        else:
            raise RuntimeError("Web server not initialized")
    else:
        # Start full application
        app.start()


if __name__ == "__main__":
    main()
