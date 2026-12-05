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
  analysis_window_seconds: 300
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
- The application subscribes to `frigate/+/audio/rms` and derives dBFS locally.

### Application Section

Controls application behavior, storage, and web interface settings.

```yaml
app:
  database_path: ./loudness.db
  web_port: 8080
  analysis_window_seconds: 300
  data_retention_days: 30
  log_level: INFO
```

**Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `storage_mode` | string | No | `sqlite` | Use persistent SQLite history or `memory` for RAM-only history |
| `database_path` | string | No | `./loudness.db` | Path to SQLite database file in `sqlite` mode |
| `web_port` | integer | No | `8080` | Port for web dashboard and API |
| `analysis_window_seconds` | integer | No | `300` | Duration of fixed RMS analysis windows |
| `activity_thresholds_dbfs` | map | No | `{}` | Per-camera overrides for the −66.3 dBFS activity threshold |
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
database untouched and expires old raw readings and windows even when MQTT is idle.
`database_path` and `data_retention_days` apply to SQLite mode. Run the MQTT
monitor and dashboard together in RAM mode so both share the same process.
The dashboard offers the configured history window, and VictoriaMetrics can
retain scrapes for longer independently.

With ten cameras and continuous input, each hour holds 3,600 raw RMS readings and
120 five-minute windows. The following synthetic measurement used CPython 3.13
on Linux and compared process RSS before and after filling history. Budget
additional RAM for the interpreter, server and concurrent dashboard requests.

| History | Approximate raw readings | Completed windows | Additional RSS |
|---------|-------------------------:|------------------:|---------------:|
| 6 hours | 21,600 | 720 | 1.1 MiB |
| 24 hours | 86,400 | 2,880 | 3.9 MiB |
| 7 days | 604,800 | 20,160 | 29.8 MiB |
| 30 days | 2,592,000 | 86,400 | 107 MiB |

The dashboard opens on completed windows. The raw view requests up to 200,000
readings. Select a camera for a detailed view across longer intervals.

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

### Analysis windows and thresholds

```yaml
app:
  analysis_window_seconds: 300
  activity_thresholds_dbfs:
    driveway: -66.3
```

Choose a multiple of ten seconds from 10 to 3600. Five minutes balances response
time with stability for a street activity proxy. A 15-second scrape interval leaves
several opportunities to ingest each completed five-minute window. When shortening
the window, shorten the scrape interval as well. The legacy `buffer_duration_minutes`
option has no effect on the new windows.

Set camera thresholds between −160 and 0 dBFS. The default −66.3 dBFS is approximately
6 dB above the original installation's quiet-night floor. Use a fixed threshold per
camera to keep different times comparable and review it after microphone gain changes.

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
- Raw readings, current windows and historical averages are affected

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
  analysis_window_seconds: 300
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
  analysis_window_seconds: 300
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
  analysis_window_seconds: 300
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

Continuous input adds up to 8,640 raw RMS records and 288 five-minute window
records per camera each day. SQLite file size depends on indexes, camera names,
retention and historical records. See the RAM history measurements above for
the memory backend.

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

Validate the Compose file, build the image, then load the private configuration
using the container's runtime user. The check reports errors without printing the
broker credentials.

```bash
docker compose config --quiet
docker compose build
docker compose run --rm --no-deps mqtt-camera-loudness python -c 'from mqtt_camera_loudness.config import Config; Config("/app/config.yml").load()'
```

### Dockerfile Dependencies

The base image `docker.io/library/python:3.13-slim-trixie` tracks Python 3.13 patch releases on Debian 13. The build stage uses uv 0.13.10 and runs `uv sync --locked --no-dev --no-editable` to install the application and the versions recorded in `uv.lock`.
