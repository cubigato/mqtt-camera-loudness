# Logging Documentation

This document describes the logging system used by the MQTT Camera Loudness Monitor application.

## Overview

The application uses Python's built-in `logging` module to provide structured, configurable logging across all components. Logs are written to both console output and log files for debugging and monitoring purposes.

## Log Configuration

### Log Levels

The application supports standard Python logging levels:

| Level | Description | When to Use |
|-------|-------------|-------------|
| `DEBUG` | Detailed diagnostic information | Development and troubleshooting |
| `INFO` | General operational information | Normal production operation |
| `WARNING` | Warning messages for unexpected situations | Production monitoring |
| `ERROR` | Error messages for serious problems | Production alerts |

### Setting Log Level

Configure the log level in your `config.yml` file:

```yaml
app:
  log_level: INFO
```

**Examples:**
```yaml
# Development environment - verbose logging
app:
  log_level: DEBUG

# Production environment - standard logging
app:
  log_level: INFO

# Minimal logging - only warnings and errors
app:
  log_level: WARNING
```

## Log Output Locations

### Console Output

All log messages are written to the console (stdout/stderr) with colored output when supported by the terminal.

### Log Files

The application creates log files in the working directory:

- **Main application log**: `mqtt-camera-loudness.log`
- **Web server log**: `web_server.log` (if running web dashboard)

### Log File Rotation

Currently, log files grow indefinitely. For production deployments, consider using external log rotation tools like `logrotate` on Linux systems.

**Example logrotate configuration** (`/etc/logrotate.d/mqtt-camera-loudness`):
```
/path/to/mqtt-camera-loudness/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 644 mqtt-loudness mqtt-loudness
    postrotate
        # Send HUP signal to reload logs if needed
        /bin/kill -HUP $(cat /var/run/mqtt-camera-loudness.pid) 2>/dev/null || true
    endscript
}
```

## Log Format

### Standard Format

All log messages use a consistent format:
```
2024-01-15 10:30:45,123 - module_name - LEVEL - Message content
```

**Components:**
- **Timestamp**: ISO 8601 format with milliseconds
- **Module name**: Python module that generated the log message
- **Level**: Log level (DEBUG, INFO, WARNING, ERROR)
- **Message**: Descriptive log message

### Example Log Entries

```
2024-01-15 10:30:45,123 - mqtt_camera_loudness.mqtt_client - INFO - Connected to MQTT broker at mqtt://192.168.1.100:1883
2024-01-15 10:30:45,125 - mqtt_camera_loudness.mqtt_client - INFO - Subscribed to topic: frigate/+/audio/dBFS
2024-01-15 10:30:47,234 - mqtt_camera_loudness.data_processor - DEBUG - Received loudness data: camera=backyard, value=-23.5
2024-01-15 10:30:50,456 - mqtt_camera_loudness.storage - INFO - Stored 1 raw loudness record
2024-01-15 10:40:01,789 - mqtt_camera_loudness.data_processor - INFO - Calculated 10-minute average: camera=backyard, avg=-24.1, samples=45
2024-01-15 10:30:45,567 - mqtt_camera_loudness.web_server - WARNING - Large query detected: 5000 records requested
2024-01-15 10:30:45,890 - mqtt_camera_loudness.mqtt_client - ERROR - Failed to connect to MQTT broker: Connection refused
```

## Module-Specific Logging

### MQTT Client Module

**INFO Level:**
- Connection establishment and disconnection
- Subscription confirmations
- Reconnection attempts

**DEBUG Level:**
- Individual MQTT messages received
- Connection state changes
- Keepalive messages

**WARNING Level:**
- Unexpected disconnections
- Subscription failures

**ERROR Level:**
- Connection failures
- Authentication errors
- Network timeouts

### Data Processor Module

**INFO Level:**
- Average calculations completed
- Buffer status updates
- Data cleanup operations

**DEBUG Level:**
- Individual loudness measurements processed
- Buffer state changes
- Calculation details

**WARNING Level:**
- Buffer overflow situations
- Data validation issues

**ERROR Level:**
- Calculation failures
- Memory allocation issues

### Storage Module

**INFO Level:**
- Database operations (connect, disconnect)
- Record insertion summaries
- Schema migrations

**DEBUG Level:**
- Individual SQL queries
- Database transaction details
- Connection pool status

**WARNING Level:**
- Slow query warnings
- Database size warnings

**ERROR Level:**
- Database connection failures
- SQL execution errors
- Data corruption issues

### Web Server Module

**INFO Level:**
- Server startup and shutdown
- Request summaries
- Configuration changes

**DEBUG Level:**
- Individual API requests
- Response times
- Static file serving

**WARNING Level:**
- Large query requests
- High response times
- Resource usage warnings

**ERROR Level:**
- Server startup failures
- Request processing errors
- Resource exhaustion

## Debugging Common Issues

### MQTT Connection Problems

Enable DEBUG logging to see detailed connection information:

```yaml
app:
  log_level: DEBUG
```

Look for these log patterns:
```
ERROR - mqtt_camera_loudness.mqtt_client - Failed to connect to MQTT broker: Connection refused
WARNING - mqtt_camera_loudness.mqtt_client - MQTT connection lost, attempting reconnection
INFO - mqtt_camera_loudness.mqtt_client - Connected to MQTT broker at mqtt://host:1883
```

### Database Issues

Database-related problems appear in storage module logs:
```
ERROR - mqtt_camera_loudness.storage - Database error: disk I/O error
WARNING - mqtt_camera_loudness.storage - Database file size: 1.2GB (consider cleanup)
INFO - mqtt_camera_loudness.storage - Database cleanup completed: removed 1000 old records
```

### Performance Monitoring

Monitor these log messages for performance issues:
```
WARNING - mqtt_camera_loudness.web_server - Slow query: 2.5s for /api/loudness/raw
WARNING - mqtt_camera_loudness.data_processor - Buffer processing taking longer than expected: 5.2s
INFO - mqtt_camera_loudness.storage - Bulk insert completed: 100 records in 0.1s
```

## Production Logging Best Practices

### Log Level Configuration

For production environments:
```yaml
app:
  log_level: INFO
```

This provides operational visibility without overwhelming detail.

### Log Monitoring

Set up monitoring for these error patterns:
- `ERROR` - Any error messages require investigation
- `WARNING.*connection.*lost` - MQTT connectivity issues
- `WARNING.*database.*size` - Storage space concerns
- `ERROR.*Failed to.*` - Various failure conditions

### Log Aggregation

For multi-instance deployments, consider log aggregation tools:
- **ELK Stack** (Elasticsearch, Logstash, Kibana)
- **Fluentd** with Elasticsearch
- **Prometheus** with Grafana for metrics
- **Syslog** for centralized logging

### Security Considerations

- Log files may contain sensitive information (MQTT credentials in error messages)
- Ensure appropriate file permissions (600 or 640)
- Consider log encryption for sensitive environments
- Implement log retention policies to manage disk usage

## Docker Logging

When running in Docker containers, logs are available through Docker's logging system:

```bash
# View live logs
docker logs -f mqtt-camera-loudness

# View last 100 lines
docker logs --tail 100 mqtt-camera-loudness

# View logs with timestamps
docker logs -t mqtt-camera-loudness
```

### Docker Compose Logging

```yaml
version: '3.8'
services:
  mqtt-camera-loudness:
    image: mqtt-camera-loudness:latest
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

## Programmatic Log Access

For automated monitoring, you can parse log files or use the application's API status endpoint:

```bash
# Check for recent errors
tail -n 100 mqtt-camera-loudness.log | grep ERROR

# Monitor connection status
curl http://localhost:8080/api/status
```

## Troubleshooting Logging Issues

### No Log Output

If no logs are appearing:
1. Check log level configuration
2. Verify file permissions in working directory
3. Ensure application has write access to log directory
4. Check disk space availability

### Log Files Growing Too Large

For production environments:
1. Implement log rotation (see logrotate example above)
2. Increase log level to reduce verbosity
3. Monitor disk usage regularly
4. Consider external log management solutions

### Missing Log Messages

If expected log messages are missing:
1. Check if log level is set too high (e.g., ERROR when expecting INFO)
2. Verify the logging configuration is being loaded correctly
3. Check for application crashes that might prevent log writing
4. Ensure proper module initialization

## Custom Log Configuration

For advanced use cases, you can customize logging programmatically by modifying the application's logging configuration. This requires code changes and is not currently supported through configuration files.

Future versions may support external logging configuration files (e.g., `logging.conf`) for more flexible logging setups.