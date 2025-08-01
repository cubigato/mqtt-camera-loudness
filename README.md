# MQTT Camera Loudness Monitor

A Python service that monitors loudness levels from Frigate NVR cameras via MQTT, stores the data in a SQLite database, and provides a web dashboard for visualization.

## Features

- **Real-time MQTT monitoring** of Frigate camera audio levels
- **SQLite database storage** for both raw data and 10-minute averages
- **Web dashboard** with interactive charts and statistics
- **Configurable buffering** and data retention
- **Multiple camera support** with individual tracking
- **RESTful API** for data access

## Architecture

The system consists of several components:

- **MQTT Client**: Connects to your MQTT broker and subscribes to Frigate audio topics
- **Data Processor**: Buffers incoming data and calculates rolling averages
- **Storage Manager**: Handles SQLite database operations
- **Web Server**: Provides dashboard and REST API endpoints
- **Frontend**: Separate HTML, CSS, and JavaScript files for clean code organization

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed technical documentation.

## Installation

### Prerequisites

- Python 3.8 or higher
- [uv](https://docs.astral.sh/uv/) package manager (recommended)
- A running Frigate NVR instance with audio level reporting enabled
- Access to the MQTT broker used by Frigate

### Install uv (if not already installed)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Install the package

1. Clone the repository:
```bash
git clone <repository-url>
cd mqtt-camera-loudness
```

2. Install dependencies:
```bash
uv sync
```

3. Install the package:
```bash
uv pip install -e .
```

## Configuration

Create a `config.yml` file in your working directory:

```yaml
mqtt:
  server: mqtt://your-mqtt-broker:1883
  user: your_mqtt_username
  password: your_mqtt_password

app:
  database_path: ./loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
```

### Configuration Options

- `mqtt.server`: MQTT broker URL (format: `mqtt://host:port`)
- `mqtt.user`: MQTT username (optional)
- `mqtt.password`: MQTT password (optional)
- `app.database_path`: Path to SQLite database file
- `app.web_port`: Port for the web dashboard
- `app.buffer_duration_minutes`: Interval for calculating averages (default: 10)
- `app.data_retention_days`: How long to keep data (default: 30)
- `app.log_level`: Logging level (DEBUG, INFO, WARNING, ERROR)

## Usage

### Full Application

Run the complete monitoring system:

```bash
mqtt-camera-loudness
```

Or with a custom config file:

```bash
mqtt-camera-loudness -c /path/to/config.yml
```

### Web Dashboard Only

If you only want to view existing data without MQTT monitoring:

```bash
mqtt-camera-loudness-web
```

Or:

```bash
mqtt-camera-loudness --web-only
```

### Using uv

You can also run directly with uv:

```bash
uv run mqtt-camera-loudness
uv run mqtt-camera-loudness-web
```

## Web Dashboard

Access the dashboard at `http://localhost:8080` (or your configured port).

Features:
- **Camera selection**: Choose specific cameras or view all
- **Time range filtering**: 1 hour to 30 days
- **Real-time updates**: Optional auto-refresh every 30 seconds
- **Multiple data views**: Raw data and 10-minute averages
- **Statistics**: Data counts, averages, and time ranges

## API Endpoints

The web server provides REST API endpoints:

### Get Available Cameras
```
GET /api/cameras
```

### Get Raw Loudness Data
```
GET /api/loudness/raw?camera=CAMERA_NAME&start=ISO_TIMESTAMP&end=ISO_TIMESTAMP&limit=1000
```

### Get Averaged Loudness Data
```
GET /api/loudness/averaged?camera=CAMERA_NAME&start=ISO_TIMESTAMP&end=ISO_TIMESTAMP&limit=1000
```

### Get Statistics
```
GET /api/stats?camera=CAMERA_NAME
```

### Get System Status
```
GET /api/status
```

## Frigate Integration

This monitor expects Frigate to publish audio level data to MQTT topics in the following format:

- `frigate/CAMERA_NAME/audio/dBFS` - Audio level in dBFS
- `frigate/CAMERA_NAME/audio/rms` - RMS audio level (optional)


## Development

### Running Tests

```bash
uv run pytest
```

### Code Formatting

```bash
uv run black .
```

### Linting

```bash
uv run flake8
```

### Development Installation

```bash
uv sync --dev
uv pip install -e .
```

## Data Storage

The system uses SQLite for data storage with two main tables:

- `loudness_raw`: Individual measurements as received from MQTT
- `loudness_averages`: 10-minute averaged values with sample counts

Data is automatically cleaned up based on the `data_retention_days` setting.

## Troubleshooting

### Common Issues

1. **Connection refused to MQTT broker**
   - Check your `config.yml` MQTT settings
   - Verify the broker is accessible
   - Check username/password if authentication is required

2. **No data appearing in dashboard**
   - Verify Frigate is publishing audio data to MQTT
   - Check the MQTT topics match the expected format
   - Review application logs for errors

3. **Web dashboard not accessible**
   - Check if the port is already in use
   - Verify firewall settings
   - Try a different port in the configuration

### Logging

Logs are written to both console and `mqtt-camera-loudness.log` file. Increase log level to `DEBUG` for more detailed information.

### Database Issues

If you encounter database issues, you can:

1. Check database integrity:
```bash
sqlite3 loudness.db "PRAGMA integrity_check;"
```

2. Backup and recreate:
```bash
cp loudness.db loudness.db.backup
rm loudness.db
# Restart the application to recreate the database
```

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Run the test suite
6. Submit a pull request

## Support

For issues and questions:

1. Check the troubleshooting section above
2. Review existing issues on GitHub
3. Create a new issue with detailed information about your setup and the problem
