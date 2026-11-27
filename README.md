# MQTT Camera Loudness Monitor

> ⚠️ **Beta Software Notice**: This project is currently in beta. While functional, it may contain bugs and the API may change in future versions. Use in production environments at your own risk.

A Python service that monitors loudness levels from Frigate NVR cameras via MQTT
and provides a web dashboard and a Prometheus-compatible metrics endpoint.

## Screenshots

### Web Dashboard (Dark Mode)
![Dashboard Overview](screenshot_dark.png)

*Real-time monitoring dashboard with interactive charts, camera selection, and time range filtering showing 24-hour loudness trends*

## Features

- **Real-time MQTT monitoring** of Frigate camera audio levels
- **SQLite or RAM-only history** for both raw data and 10-minute averages
- **Prometheus and OpenMetrics** scraping with VictoriaMetrics or Grafana Alloy
- **Web dashboard** with interactive charts and statistics
- **Configurable buffering** and data retention
- **Multiple camera support** with individual tracking
- **RESTful API** for data access
- **Dark mode interface** for comfortable viewing
- **Docker support** for easy deployment

## Quick Start

### Using Docker (Recommended)

1. Create a configuration file:
```bash
cat > config.yml << EOF
mqtt:
  server: mqtt://your-mqtt-broker:1883
  user: your_mqtt_username
  password: your_mqtt_password

app:
  database_path: /data/loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
EOF
```

2. Run with Docker:
```bash
docker run -d \
  --name mqtt-camera-loudness \
  -p 8080:8080 \
  -v $(pwd)/config.yml:/app/config.yml:ro \
  -v mqtt-loudness-data:/data \
  --restart unless-stopped \
  mqtt-camera-loudness
```

3. Access the dashboard at `http://localhost:8080`

### Native Installation

1. Install [uv](https://docs.astral.sh/uv/) package manager:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

2. Clone and install:
```bash
git clone <repository-url>
cd mqtt-camera-loudness
uv sync
uv pip install -e .
```

3. Create configuration and run:
```bash
cp config.yml.example config.yml
# Edit config.yml with your MQTT settings
mqtt-camera-loudness
```

## Architecture

The system consists of several components:

- **MQTT Client**: Connects to your MQTT broker and subscribes to Frigate audio topics
- **Data Processor**: Buffers incoming data and calculates rolling averages
- **Storage Manager**: Handles SQLite database operations
- **Web Server**: Provides dashboard and REST API endpoints
- **Frontend**: Separate HTML, CSS, and JavaScript files for clean code organization

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed technical documentation.

## Documentation

- **[API Documentation](API.md)** - Complete REST API reference
- **[Configuration Guide](CONFIGURATION.md)** - Detailed configuration options
- **[Logging Documentation](LOGGING.md)** - Logging configuration and troubleshooting
- **[Architecture Overview](ARCHITECTURE.md)** - Technical system design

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

### Key Configuration Options

- `mqtt.server`: MQTT broker URL (format: `mqtt://host:port`)
- `mqtt.user`: MQTT username (optional)
- `mqtt.password`: MQTT password (optional)
- `app.database_path`: Path to SQLite database file
- `app.storage_mode`: Use `sqlite` for persistent history or `memory` for RAM-only history
- `app.memory_history_hours`: RAM history window (default: 24)
- `app.web_port`: Port for the web dashboard
- `app.buffer_duration_minutes`: Interval for calculating averages (default: 10)
- `app.data_retention_days`: How long to keep data (default: 30)

See [collector configuration](API.md#metrics) for the `/metrics` endpoint
and [RAM history sizing](CONFIGURATION.md#ram-only-dashboard-history) for
examples with ten cameras.
- `app.log_level`: Logging level (DEBUG, INFO, WARNING, ERROR)

See [CONFIGURATION.md](CONFIGURATION.md) for detailed configuration documentation and examples.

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

## Web Dashboard

Access the dashboard at `http://localhost:8080` (or your configured port).

### Features:
- **Camera selection**: Choose specific cameras or view all
- **Time range filtering**: 1 hour to 30 days
- **Real-time updates**: Optional auto-refresh every 30 seconds
- **Multiple data views**: Raw data and 10-minute averages
- **Statistics**: Data counts, averages, and time ranges
- **Dark/Light mode**: Toggle for comfortable viewing
- **Responsive design**: Works on desktop and mobile devices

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

For complete API documentation with examples and parameter details, see [API.md](API.md).

## Frigate Integration

This monitor expects Frigate to publish audio level data to MQTT topics in the following format:

- `frigate/CAMERA_NAME/audio/dBFS` - Audio level in dBFS
- `frigate/CAMERA_NAME/audio/rms` - RMS audio level (optional)

Ensure your Frigate configuration includes audio monitoring for the cameras you want to track.

## Docker Deployment

### Docker Compose

Create a `docker-compose.yml` file:

```yaml
version: '3.8'

services:
  mqtt-camera-loudness:
    build: .
    container_name: mqtt-camera-loudness
    ports:
      - "8080:8080"
    volumes:
      - ./config.yml:/app/config.yml:ro
      - mqtt-loudness-data:/data
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

volumes:
  mqtt-loudness-data:
```

Run with Docker Compose:

```bash
docker-compose up -d
```

### Docker Image Details

The Docker image is built with:
- **Base**: The official Python 3.13 slim image on Debian 13 (Trixie)
- **Build**: uv 0.13.10 installs the production dependencies from `uv.lock`
- **Runtime**: The installed application and its virtual environment are copied from the build stage
- **Health Check**: Automatically tests API availability
- **Security**: Runs as non-root user `mqtt-loudness`
- **Volumes**: `/data` for persistent database storage

With Podman, use the Docker image format to keep the image health check:

```bash
podman build --format docker -t mqtt-camera-loudness .
```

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

- `loudness_raw`: At most one measurement per camera and metric every 10 seconds
- `loudness_averages`: 10-minute averaged values with sample counts

During MQTT monitoring, startup and hourly cleanup remove rows older than
`data_retention_days` from both tables. A value of `0` disables cleanup.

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

For comprehensive logging documentation, including log formats, rotation, and troubleshooting, see [LOGGING.md](LOGGING.md).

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

## Contributing

We welcome contributions! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Add tests for new functionality
5. Run the test suite (`uv run pytest`)
6. Commit your changes (`git commit -m 'Add amazing feature'`)
7. Push to the branch (`git push origin feature/amazing-feature`)
8. Open a Pull Request

### Development Guidelines

- Follow PEP 8 style guidelines
- Write tests for new features
- Update documentation for API changes
- Use meaningful commit messages

## License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

Copyright 2025 cubigato GmbH

## Support

For issues and questions:

1. Check the troubleshooting section above
2. Review existing issues on GitHub
3. Create a new issue with detailed information about your setup and the problem

### Reporting Bugs

When reporting bugs, please include:
- Your operating system and version
- Python version
- Configuration file (with sensitive data removed)
- Relevant log entries
- Steps to reproduce the issue

## Acknowledgments

- Built for integration with [Frigate NVR](https://frigate.video/)
- Uses [Chart.js](https://www.chartjs.org/) for data visualization
- Powered by [Flask](https://flask.palletsprojects.com/) web framework
