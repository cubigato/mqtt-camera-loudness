# Configuration Documentation

This document provides comprehensive information about configuring the MQTT Camera Loudness Monitor.

## Configuration File Format

The application uses a YAML configuration file (`config.yml`) for all settings. The file should be placed in the working directory where you run the application.

## Complete Configuration Example

```yaml
mqtt:
  server: mqtt://mqtt-broker.local:1883
  user: mqtt_username
  password: mqtt_password
  
app:
  storage_mode: sqlite
  database_path: ./loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  memory_history_hours: 24
  metrics_stale_after_seconds: 120
  log_level: INFO
```

## Configuration Sections

### MQTT Section

Controls connection to your MQTT broker where Frigate publishes audio level data.

```yaml
mqtt:
  server: mqtt://host:port
  user: username
  password: password
```

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `server` | string | Yes | Broker URL using `mqtt://` or `mqtts://` |
| `user` | string | No | MQTT username for authentication |
| `password` | string | No | MQTT password for authentication |

**Examples:**

```yaml
# Local broker without authentication
mqtt:
  server: mqtt://localhost:1883

# Remote broker with authentication
mqtt:
  server: mqtt://192.168.1.100:1883
  user: homeassistant
  password: secure_password

# Using default MQTT port (1883)
mqtt:
  server: mqtt://mqtt.example.com

# Custom port
mqtt:
  server: mqtt://mqtt.example.com:18830

# TLS with the default port (8883)
mqtt:
  server: mqtts://mqtt.example.com
```

**Notes:**
- `mqtt://` defaults to port 1883 and `mqtts://` defaults to port 8883
- For `mqtts://`, the broker hostname and certificate must validate against the
  system trust store. Install your CA certificate there if you use a private CA.
- If `user` and `password` are omitted, anonymous connection is attempted
- The application subscribes to topics: `frigate/+/audio/dBFS` and `frigate/+/audio/rms`

### Application Section

Controls application behavior, storage, and web interface settings.

```yaml
app:
  database_path: ./loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
```

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `storage_mode` | string | No | `sqlite` | Use persistent SQLite history or `memory` for RAM-only history |
| `database_path` | string | No | `./loudness.db` | Path to SQLite database file in `sqlite` mode |
| `web_port` | integer | No | `8080` | Port for web dashboard and API |
| `buffer_duration_minutes` | integer | No | `10` | Interval for calculating averages |
| `data_retention_days` | integer | No | `30` | Days of SQLite history before cleanup |
| `memory_history_hours` | integer | No | `24` | Hours of RAM history, from 1 through 720 |
| `metrics_stale_after_seconds` | integer | No | `120` | Maximum age of an MQTT reading on `/metrics` |
| `log_level` | string | No | `INFO` | Logging verbosity level |

## Detailed Parameter Documentation

### RAM-only dashboard history

Set these options in the existing `app` section to keep the dashboard history in RAM.

```yaml
app:
  storage_mode: memory
  memory_history_hours: 24
```

RAM mode starts with empty history on each restart. It leaves any existing SQLite
database untouched and expires old raw and averaged records even when MQTT is idle.
`database_path` and `data_retention_days` apply to SQLite mode. Run the MQTT
monitor and dashboard together in RAM mode so both share the same process.
The dashboard offers the configured history window, and VictoriaMetrics can
retain scrapes for longer independently.

The table shows a synthetic measurement on Linux with CPython 3.13, ten cameras,
both dBFS and RMS stored every ten seconds, and one dBFS average per camera every
ten minutes. Process RSS growth was measured from an empty history after filling
the window and pruning expired samples.

| History | Raw readings | Packed history arrays | Process RSS growth |
|---------|--------------|-----------------------|--------------------|
| 6 hours | 43,200 | 1.1 MiB | 1.5 MiB |
| 24 hours | 172,800 | 4.2 MiB | 5.4 MiB |
| 7 days | 1,209,600 | 29.2 MiB | 36.8 MiB |
| 30 days | 5,184,000 | 125.1 MiB | 139.6 MiB |

These measurements cover stored history. The pending-average buffer also uses
RAM based on the MQTT publish rate. In the 24-hour test, an all-camera raw
request streamed 14.7 MiB of JSON and raised peak RSS by about 18 MiB.
The dashboard loads only the selected chart and defaults to averaged data.
Select one camera for detailed raw views across longer windows. The dashboard
raw request returns at most 200,000 of the most recent matching readings.

### Metrics freshness

The exporter takes the latest MQTT reading per camera and metric. After
`metrics_stale_after_seconds` without an update, that reading and its receive
timestamp disappear from subsequent scrapes. Set the threshold higher than
the expected gap between MQTT publications. See [scraper setup](API.md#metrics).

### database_path

Specifies where the SQLite database file is stored.

**Examples:**
```yaml
# Relative path (current directory)
database_path: ./loudness.db

# Absolute path
database_path: /var/lib/mqtt-camera-loudness/loudness.db

# Different filename
database_path: ./audio_monitoring.db
```

**Notes:**
- Directory must exist and be writable
- Database file will be created automatically if it doesn't exist
- Use absolute paths for production deployments

### web_port

Port number for the web dashboard and REST API.

**Examples:**
```yaml
# Standard web port
web_port: 8080

# Alternative port
web_port: 3000

# High port number
web_port: 9001
```

**Notes:**
- Must be between 1-65535
- Port must not be in use by another application
- Consider firewall rules for remote access

### buffer_duration_minutes

Time interval for calculating averaged loudness values.

**Examples:**
```yaml
# Default 10-minute averages
buffer_duration_minutes: 10

# 5-minute intervals for more granular data
buffer_duration_minutes: 5

# 30-minute intervals for less storage
buffer_duration_minutes: 30
```

**Notes:**
- Affects storage space requirements
- Shorter intervals = more detailed data but larger database
- Cannot be changed without affecting existing averaged data

### data_retention_days

Number of days to keep loudness data before automatic cleanup.

**Examples:**
```yaml
# Keep data for 30 days
data_retention_days: 30

# Keep data for 7 days (minimal storage)
data_retention_days: 7

# Keep data for 1 year
data_retention_days: 365

# Disable cleanup (keep forever)
data_retention_days: 0
```

**Notes:**
- Set to `0` to disable automatic cleanup
- Cleanup runs at startup and hourly during full MQTT monitoring
- Both raw and averaged data are affected

### log_level

Controls the verbosity of application logging.

**Valid Values:**
- `DEBUG` - Very detailed logging (development only)
- `INFO` - General information (recommended for production)
- `WARNING` - Only warnings and errors
- `ERROR` - Only error messages

**Examples:**
```yaml
# Recommended for production
log_level: INFO

# For troubleshooting
log_level: DEBUG

# Minimal logging
log_level: ERROR
```

## Environment-Specific Configurations

### Development Environment

```yaml
mqtt:
  server: mqtt://localhost:1883
  
app:
  database_path: ./dev_loudness.db
  web_port: 8080
  buffer_duration_minutes: 5
  data_retention_days: 7
  log_level: DEBUG
```

### Production Environment

```yaml
mqtt:
  server: mqtt://production-mqtt:1883
  user: mqtt_service
  password: ${MQTT_PASSWORD}
  
app:
  database_path: /var/lib/mqtt-camera-loudness/loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 90
  log_level: INFO
```

### Docker Environment

```yaml
mqtt:
  server: mqtt://mqtt-broker:1883
  user: mqtt_user
  password: mqtt_pass
  
app:
  database_path: /data/loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  log_level: INFO
```

**Docker-specific considerations:**
- Use `/data/loudness.db` as database path for persistent volume
- Health check automatically tests ports 8080 and 8081
- If using custom ports, update Docker port mapping accordingly
- Production build uses non-editable installation for security

## Configuration Validation

The application validates configuration on startup and will exit with an error if:

- `config.yml` file is missing or invalid YAML
- Required `mqtt.server` parameter is missing
- Port number is invalid (not 1-65535)
- Database path directory doesn't exist or isn't writable
- Invalid log level specified

## Environment Variables

Currently, the application doesn't support environment variable substitution in configuration files. All values must be specified directly in the YAML file.

For sensitive information like passwords, consider:
- Using file permissions to protect `config.yml`
- Storing the config file outside the application directory
- Using container secrets in Docker environments

## Configuration File Location

The application looks for `config.yml` in the following order:

1. Path specified with `-c` or `--config` command line argument
2. `config.yml` in the current working directory
3. `config.yml` in the application installation directory

**Examples:**
```bash
# Use specific config file
mqtt-camera-loudness -c /etc/mqtt-camera-loudness/config.yml

# Use config.yml in current directory
mqtt-camera-loudness

# Web-only mode with custom config
mqtt-camera-loudness-web -c ./production-config.yml
```

## Storage Requirements

Storage space depends on your configuration:

**Raw Data:**
- Typical size: ~100 bytes per measurement
- 1 measurement per second = ~8.6 MB per day per camera
- 10 cameras for 30 days ≈ 2.6 GB

**Averaged Data:**
- Typical size: ~80 bytes per average
- 10-minute intervals = 144 records per day per camera
- 10 cameras for 30 days ≈ 3.5 MB

**Database Overhead:**
- SQLite indexes and metadata: ~10-20% additional space

## Performance Tuning

### High-Volume Environments

For systems with many cameras or frequent updates:

```yaml
app:
  buffer_duration_minutes: 15  # Reduce averaging frequency
  data_retention_days: 14      # Shorter retention
```

### Low-Resource Systems

For systems with limited storage or processing power:

```yaml
app:
  buffer_duration_minutes: 30  # Less frequent processing
  data_retention_days: 7       # Minimal storage
  log_level: WARNING           # Reduce logging overhead
```

## Security Considerations

### File Permissions

```bash
# Secure config file (readable only by owner)
chmod 600 config.yml
chown mqtt-loudness:mqtt-loudness config.yml
```

### Network Security

- Use MQTT authentication when possible
- Consider VPN or firewall rules for remote access
- The web interface has no built-in authentication

### Database Security

- SQLite database file should be readable only by the application user
- Consider regular backups of the database file
- Database contains no sensitive information (only loudness measurements)

## Troubleshooting Configuration Issues

### Common Error Messages

**"Configuration file not found"**
- Ensure `config.yml` exists in the working directory
- Check file permissions are readable
- Use `-c` flag to specify custom location

**"Invalid MQTT server URL"**
- Verify format: `mqtt://hostname:port`
- Check hostname resolution
- Verify port accessibility

**"Permission denied accessing database"**
- Check directory permissions for database path
- Ensure user has write access to database directory
- Verify disk space availability

**"Port already in use"**
- Another application is using the specified web port
- Use `netstat -ln` or `ss -ln` to check port usage
- Change `web_port` to an available port

### Docker Configuration Validation

For Docker deployments, you can validate your configuration:

```bash
# Test configuration by running container with dry-run
docker run --rm \
  -v $(pwd)/config.yml:/app/config.yml:ro \
  mqtt-camera-loudness \
  mqtt-camera-loudness --help

# Check if container can read config file
docker run --rm \
  -v $(pwd)/config.yml:/app/config.yml:ro \
  mqtt-camera-loudness \
  cat /app/config.yml
```

### Configuration Testing

Test your configuration without starting the full application:

```bash
# Test MQTT connection only
mqtt-camera-loudness --test-mqtt

# Test database access only
mqtt-camera-loudness --test-database

# Validate configuration file
mqtt-camera-loudness --validate-config
```

Note: These test commands are conceptual - the current application doesn't implement them, but they represent good practices for configuration validation.

### Dockerfile Dependencies

The base image `docker.io/library/python:3.13-slim-trixie` tracks Python 3.13 patch releases on Debian 13. The build stage uses uv 0.13.10 and runs `uv sync --locked --no-dev --no-editable` to install the application and the versions recorded in `uv.lock`.
