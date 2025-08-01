"""Web server module for serving the loudness monitoring dashboard."""

import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, request, send_from_directory


class WebServer:
    """Flask web server for the loudness monitoring dashboard."""

    def __init__(self, storage_manager, port: int = 8080):
        """Initialize web server.

        Args:
            storage_manager: Storage manager instance for database operations
            port: Port to run the web server on
        """
        self.logger = logging.getLogger(__name__)
        self.storage_manager = storage_manager
        self.port = port
        self.app = Flask(__name__)
        self.running = False
        self.server_thread: Optional[threading.Thread] = None

        # Configure Flask
        self.app.config["JSON_SORT_KEYS"] = False

        # Enable CORS for frontend access
        self._setup_cors()

        # Setup routes
        self._setup_routes()

        self.logger.info(f"Web server initialized on port {port}")

    def _setup_cors(self) -> None:
        """Setup CORS headers for all routes."""

        @self.app.after_request
        def after_request(response):
            """Add CORS headers to all responses."""
            response.headers.add("Access-Control-Allow-Origin", "*")
            response.headers.add(
                "Access-Control-Allow-Headers", "Content-Type,Authorization"
            )
            response.headers.add(
                "Access-Control-Allow-Methods", "GET,PUT,POST,DELETE,OPTIONS"
            )
            return response

        @self.app.route("/api/<path:path>", methods=["OPTIONS"])
        def handle_options(path):
            """Handle preflight OPTIONS requests."""
            return jsonify({"status": "ok"}), 200

    def _setup_routes(self) -> None:
        """Setup Flask routes."""

        @self.app.route("/")
        def index():
            """Serve the main dashboard page."""
            static_dir = Path(__file__).parent / "static"
            return send_from_directory(static_dir, "index.html")

        @self.app.route("/static/<path:filename>")
        def static_files(filename):
            """Serve static files."""
            static_dir = Path(__file__).parent / "static"
            return send_from_directory(static_dir, filename)

        @self.app.route("/api/cameras")
        def api_cameras():
            """Get list of available cameras."""
            try:
                cameras = self.storage_manager.get_available_cameras()
                return jsonify({"success": True, "cameras": cameras})
            except Exception as e:
                self.logger.error(f"Error getting cameras: {e}")
                return jsonify({"success": False, "error": str(e)}), 500

        @self.app.route("/api/loudness/raw")
        def api_loudness_raw():
            """Get raw loudness data."""
            try:
                camera_name = request.args.get("camera")
                start_str = request.args.get("start")
                end_str = request.args.get("end")
                limit_str = request.args.get("limit", "1000")

                # Parse parameters
                start_time = None
                end_time = None
                limit = None

                if start_str:
                    start_time = datetime.fromisoformat(
                        start_str.replace("Z", "+00:00")
                    )

                if end_str:
                    end_time = datetime.fromisoformat(end_str.replace("Z", "+00:00"))

                if limit_str:
                    limit = int(limit_str)

                # Get data
                data = self.storage_manager.get_raw_loudness(
                    camera_name=camera_name,
                    start_time=start_time,
                    end_time=end_time,
                    limit=limit,
                )

                # Convert datetime objects to ISO strings for JSON serialization
                for record in data:
                    if "timestamp" in record and record["timestamp"]:
                        if isinstance(record["timestamp"], str):
                            # Already a string, try to parse and reformat
                            try:
                                dt = datetime.fromisoformat(record["timestamp"])
                                record["timestamp"] = dt.isoformat()
                            except:
                                pass  # Keep as-is if parsing fails
                        else:
                            record["timestamp"] = record["timestamp"].isoformat()

                    if "created_at" in record and record["created_at"]:
                        if isinstance(record["created_at"], str):
                            try:
                                dt = datetime.fromisoformat(record["created_at"])
                                record["created_at"] = dt.isoformat()
                            except:
                                pass
                        else:
                            record["created_at"] = record["created_at"].isoformat()

                return jsonify({"success": True, "data": data, "count": len(data)})

            except Exception as e:
                self.logger.error(f"Error getting raw loudness data: {e}")
                return jsonify({"success": False, "error": str(e)}), 500

        @self.app.route("/api/loudness/averaged")
        def api_loudness_averaged():
            """Get averaged loudness data."""
            try:
                camera_name = request.args.get("camera")
                start_str = request.args.get("start")
                end_str = request.args.get("end")
                limit_str = request.args.get("limit", "1000")

                # Parse parameters
                start_time = None
                end_time = None
                limit = None

                if start_str:
                    start_time = datetime.fromisoformat(
                        start_str.replace("Z", "+00:00")
                    )

                if end_str:
                    end_time = datetime.fromisoformat(end_str.replace("Z", "+00:00"))

                if limit_str:
                    limit = int(limit_str)

                # Get data
                data = self.storage_manager.get_loudness_averages(
                    camera_name=camera_name,
                    start_time=start_time,
                    end_time=end_time,
                    limit=limit,
                )

                # Convert datetime objects to ISO strings for JSON serialization
                for record in data:
                    if "timestamp" in record and record["timestamp"]:
                        if isinstance(record["timestamp"], str):
                            try:
                                dt = datetime.fromisoformat(record["timestamp"])
                                record["timestamp"] = dt.isoformat()
                            except:
                                pass
                        else:
                            record["timestamp"] = record["timestamp"].isoformat()

                    if "created_at" in record and record["created_at"]:
                        if isinstance(record["created_at"], str):
                            try:
                                dt = datetime.fromisoformat(record["created_at"])
                                record["created_at"] = dt.isoformat()
                            except:
                                pass
                        else:
                            record["created_at"] = record["created_at"].isoformat()

                return jsonify({"success": True, "data": data, "count": len(data)})

            except Exception as e:
                self.logger.error(f"Error getting averaged loudness data: {e}")
                return jsonify({"success": False, "error": str(e)}), 500

        @self.app.route("/api/stats")
        def api_stats():
            """Get data statistics."""
            try:
                camera_name = request.args.get("camera")
                stats = self.storage_manager.get_data_statistics(
                    camera_name=camera_name
                )

                # Convert datetime objects to ISO strings
                for category in ["raw_data", "averaged_data"]:
                    if category in stats:
                        for key in ["oldest", "newest"]:
                            if key in stats[category] and stats[category][key]:
                                if isinstance(stats[category][key], str):
                                    try:
                                        dt = datetime.fromisoformat(
                                            stats[category][key]
                                        )
                                        stats[category][key] = dt.isoformat()
                                    except:
                                        pass
                                else:
                                    stats[category][key] = stats[category][
                                        key
                                    ].isoformat()

                return jsonify({"success": True, "stats": stats})

            except Exception as e:
                self.logger.error(f"Error getting statistics: {e}")
                return jsonify({"success": False, "error": str(e)}), 500

        @self.app.route("/api/status")
        def api_status():
            """Get server status."""
            try:
                db_info = self.storage_manager.get_database_info()
                return jsonify(
                    {"success": True, "status": "running", "database": db_info}
                )
            except Exception as e:
                self.logger.error(f"Error getting status: {e}")
                return jsonify({"success": False, "error": str(e)}), 500

    def start(self) -> None:
        """Start the web server."""
        if self.running:
            self.logger.warning("Web server is already running")
            return

        self.running = True
        self.logger.info(f"Starting web server on port {self.port}")

        try:
            self.app.run(host="0.0.0.0", port=self.port, debug=False, threaded=True)
        except Exception as e:
            self.logger.error(f"Failed to start web server: {e}")
            self.running = False
            raise

    def stop(self) -> None:
        """Stop the web server."""
        if not self.running:
            return

        self.logger.info("Stopping web server")
        self.running = False

    def is_running(self) -> bool:
        """Check if web server is running."""
        return self.running


def main() -> None:
    """Main entry point for running web server only."""
    import argparse
    import sys
    from pathlib import Path

    # Add parent directory to path to import storage module
    sys.path.insert(0, str(Path(__file__).parent))

    from storage import StorageManager

    parser = argparse.ArgumentParser(
        description="MQTT Camera Loudness Monitor - Web Server Only"
    )
    parser.add_argument(
        "-d",
        "--database",
        default="./loudness.db",
        help="Path to SQLite database file (default: ./loudness.db)",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=8080,
        help="Port to run web server on (default: 8080)",
    )

    args = parser.parse_args()

    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Initialize storage
    storage_manager = StorageManager(args.database)

    # Initialize and start web server
    web_server = WebServer(storage_manager, args.port)

    try:
        web_server.start()
    except KeyboardInterrupt:
        print("\nShutting down web server...")
    finally:
        web_server.stop()
        storage_manager.close()


if __name__ == "__main__":
    main()
