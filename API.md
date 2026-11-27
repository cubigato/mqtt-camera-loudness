# API Documentation

This document describes the REST API endpoints provided by the MQTT Camera Loudness Monitor web server.

## Base URL

All API endpoints are relative to the base URL where the application is running:
```
http://localhost:8080/api
```

Replace `localhost:8080` with your actual host and port configuration.

## Response Format

All API responses follow a consistent JSON format:

**Success Response:**
```json
{
  "success": true,
  "data": [...],
  "count": 123
}
```

**Error Response:**
```json
{
  "success": false,
  "error": "Error message description"
}
```

## Endpoints

### GET /api/cameras

Get a list of all available cameras that have recorded loudness data.

**Parameters:** None

**Response:**
```json
{
  "success": true,
  "cameras": ["camera1", "camera2", "backyard"]
}
```

**Example:**
```bash
curl http://localhost:8080/api/cameras
```

---

### GET /api/loudness/raw

Get raw loudness measurements from local history.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `camera` | string | No | Filter by specific camera name |
| `metric_type` | string | No | Filter by `dBFS` or `rms` (case-insensitive) |
| `start` | string | No | Start time in ISO 8601 format (UTC) |
| `end` | string | No | End time in ISO 8601 format (UTC) |
| `limit` | integer | No | Maximum number of records to return (default: 1000) |

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "camera_name": "backyard",
      "timestamp": "2024-01-15T10:30:45.123456",
      "loudness_value": -25.5,
      "metric_type": "dBFS",
      "created_at": "2024-01-15T10:30:45.123456"
    }
  ],
  "count": 1
}
```

**Examples:**
```bash
# Get all raw data
curl http://localhost:8080/api/loudness/raw

# Get data for specific camera
curl "http://localhost:8080/api/loudness/raw?camera=backyard"

# Get data for time range
curl "http://localhost:8080/api/loudness/raw?start=2024-01-15T10:00:00Z&end=2024-01-15T11:00:00Z"

# Get limited number of records
curl "http://localhost:8080/api/loudness/raw?limit=100"

# Combined parameters
curl "http://localhost:8080/api/loudness/raw?camera=backyard&start=2024-01-15T10:00:00Z&limit=50"
```

---

### GET /api/loudness/averaged

Get averaged loudness data from local history. The default averaging interval is
10 minutes.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `camera` | string | No | Filter by specific camera name |
| `start` | string | No | Start time in ISO 8601 format (UTC) |
| `end` | string | No | End time in ISO 8601 format (UTC) |
| `limit` | integer | No | Maximum number of records to return (default: 1000) |

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "camera_name": "backyard",
      "timestamp": "2024-01-15T10:30:00.000000",
      "average_loudness": -23.2,
      "sample_count": 45,
      "created_at": "2024-01-15T10:40:01.123456"
    }
  ],
  "count": 1
}
```

**Examples:**
```bash
# Get all averaged data
curl http://localhost:8080/api/loudness/averaged

# Get averaged data for specific camera
curl "http://localhost:8080/api/loudness/averaged?camera=backyard"

# Get data for last 24 hours
curl "http://localhost:8080/api/loudness/averaged?start=2024-01-14T10:00:00Z&end=2024-01-15T10:00:00Z"
```

---

### GET /api/stats

Get statistics about the stored loudness data. Raw statistics use dBFS measurements.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `camera` | string | No | Get statistics for specific camera only |

**Response:**
```json
{
  "success": true,
  "stats": {
    "raw_data": {
      "count": 15420,
      "avg_loudness": -25.5,
      "oldest": "2024-01-10T08:15:30.123456",
      "newest": "2024-01-15T14:25:45.987654"
    },
    "averaged_data": {
      "count": 1285,
      "oldest": "2024-01-10T08:20:00.000000",
      "newest": "2024-01-15T14:20:00.000000"
    }
  }
}
```

**Examples:**
```bash
# Get overall statistics
curl http://localhost:8080/api/stats

# Get statistics for specific camera
curl "http://localhost:8080/api/stats?camera=backyard"
```

---

### GET /api/status

Get the current status of the monitoring system and its history backend.

**Parameters:** None

**Response:**
```json
{
  "success": true,
  "status": "running",
  "database": {
    "database_path": "./loudness.db",
    "database_exists": true,
    "database_size_bytes": 2048576,
    "tables": ["loudness_raw", "loudness_averages"],
    "table_counts": {
      "loudness_raw": 15420,
      "loudness_averages": 1285
    }
  }
}
```

In RAM mode the response contains `"database": null` and a `storage` object
with `mode: memory`, `history_hours`, `raw_count`, and `averaged_count`.

**Example:**
```bash
curl http://localhost:8080/api/status
```

## Metrics

`GET /metrics` is served on the dashboard port in either storage mode. It
defaults to Prometheus text 0.0.4 and supports OpenMetrics 1.0 when requested
through the HTTP `Accept` header.

| Gauge | Labels | Value |
|-------|--------|-------|
| `mqtt_camera_loudness_dbfs` | `camera` | Latest dBFS reading |
| `mqtt_camera_loudness_rms` | `camera` | Latest RMS reading in the units reported by Frigate |
| `mqtt_camera_loudness_last_received_timestamp_seconds` | `camera`, `metric` | Unix time when the monitor received that reading, with `metric` set to `dbfs` or `rms` |
| `mqtt_camera_loudness_mqtt_connected` | None | 1 when the monitor is connected to its MQTT broker, 0 otherwise |

The gauges use the latest MQTT reading at scrape time. The scraper assigns the
sample timestamp, and quick changes between scrapes can be missed. Historical
SQLite and RAM samples are available through the dashboard API. Live
camera series appear when the monitor receives their first readings and expire
after 120 seconds without an update by default. The standalone dashboard process
has no MQTT client and exposes an empty set of samples.

### VictoriaMetrics or vmagent

Pass this Prometheus scrape configuration to single-node VictoriaMetrics or
vmagent using `-promscrape.config`. Use the host and port the collector can reach.

```yaml
scrape_configs:
  - job_name: mqtt-camera-loudness
    scrape_interval: 10s
    metrics_path: /metrics
    static_configs:
      - targets: ["mqtt-camera-loudness:8080"]
```

See the [VictoriaMetrics scraping documentation](https://docs.victoriametrics.com/victoriametrics/vmagent/#how-to-collect-metrics-in-prometheus-format) for forwarding from vmagent.

### Grafana Alloy

Use `prometheus.scrape` to collect the endpoint and `prometheus.remote_write`
to send the samples to single-node VictoriaMetrics.

```alloy
prometheus.scrape "camera_loudness" {
  targets         = [{"__address__" = "mqtt-camera-loudness:8080"}]
  metrics_path    = "/metrics"
  scrape_interval = "10s"
  forward_to      = [prometheus.remote_write.victoriametrics.receiver]
}

prometheus.remote_write "victoriametrics" {
  endpoint {
    url = "http://victoriametrics:8428/api/v1/write"
  }
}
```

See the [Alloy scrape documentation](https://grafana.com/docs/alloy/latest/reference/components/prometheus/prometheus.scrape/) for scrape options.

## Date/Time Format

All timestamps in the API use ISO 8601 format in UTC timezone:
- Input: `2024-01-15T10:30:45Z` or `2024-01-15T10:30:45.123456Z`
- Output: `2024-01-15T10:30:45.123456` (always includes microseconds)

Timestamps without an offset are interpreted as UTC. Timestamps with an offset
are converted to UTC before comparing the requested range.

## Error Handling

The API returns appropriate HTTP status codes:

- `200 OK` - Successful request
- `400 Bad Request` - Invalid parameters, including malformed timestamps,
  reversed time ranges, and limits outside the positive signed 64-bit range
- `500 Internal Server Error` - Server-side error

Error responses include a descriptive error message in the `error` field.

## Data Types

### Loudness Values

Loudness values are stored as floating-point numbers representing:
- **dBFS** (decibels relative to full scale) - typically negative values
- **Range**: Usually between -60 dB (very quiet) to 0 dB (maximum level)

### Camera Names

Camera names are strings that correspond to the camera names configured in your Frigate NVR system.

### Sample Count

For averaged data, `sample_count` indicates how many individual measurements were used to calculate the average for that 10-minute period.

## Rate Limiting

Currently, there is no rate limiting implemented. However, for performance reasons, it's recommended to:
- Use reasonable `limit` values (default 1000 is usually sufficient)
- Cache results when possible
- Use averaged data for longer time ranges

## CORS Support

The API includes CORS headers to allow cross-origin requests from web browsers, making it suitable for use with separate frontend applications.
