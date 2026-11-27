# MQTT Camera Loudness Monitor - Architecture

## Overview

This Python service monitors loudness levels from Frigate NVR cameras via MQTT.
It exposes live metrics to external scrapers and keeps local history for a web
dashboard using SQLite or RAM.

## System Components

### 1. MQTT Client Module (`mqtt_client.py`)
- Connects to MQTT broker using credentials from `config.yml`
- Subscribes to Frigate camera audio level topics
- Handles reconnection logic
- Emits received loudness data to the data processor

**MQTT Topics Pattern:**
- `frigate/+/audio/dBFS` - Audio level in dBFS for each camera
- `frigate/+/audio/rms` - RMS audio level for each camera (if available)

### 2. Data Processor Module (`data_processor.py`)
- Receives raw loudness values from MQTT client
- Maintains in-memory buffer for 10-minute interval calculations
- Calculates rolling averages every 10 minutes
- Forwards data to storage module
- Updates the latest sample used by the exporter for each MQTT reading

**In-Memory Structure:**
```python
{
    "camera_name": {
        "buffer": [],  # List of (timestamp, loudness) tuples
        "last_average_time": datetime
    }
}
```

### 3. Dashboard History

Both backends store throttled raw readings and completed dBFS averages. They
support the same camera, time-range, and statistics queries.

- `storage.py` uses SQLite by default and handles initialization, migrations,
  and scheduled retention.
- `memory_storage.py` stores each camera and metric in sorted packed arrays.
  Reads exclude expired entries, and periodic cleanup releases old records
  in the absence of MQTT traffic.

**SQLite Schema:**
```sql
-- Raw loudness data
CREATE TABLE loudness_raw (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_name TEXT NOT NULL,
    timestamp DATETIME NOT NULL,  -- Stored in UTC format
    loudness_value REAL NOT NULL,
    INDEX idx_camera_time (camera_name, timestamp)
);

-- 10-minute averages
CREATE TABLE loudness_averages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    camera_name TEXT NOT NULL,
    timestamp DATETIME NOT NULL,  -- Stored in UTC format
    average_loudness REAL NOT NULL,
    sample_count INTEGER NOT NULL,
    INDEX idx_camera_time (camera_name, timestamp)
);
```

### 4. Web Dashboard (`web_server.py`)
- Minimal Flask server
- Serves static HTML/JS/CSS
- Provides REST API endpoints for data retrieval
- Serves the live metrics registry on `/metrics`
- No heavy frontend framework dependencies

**API Endpoints:**
- `GET /api/cameras` - List available cameras
- `GET /api/loudness/raw?camera=X&start=Y&end=Z` - Raw data
- `GET /api/loudness/averaged?camera=X&start=Y&end=Z` - Averaged data
- `GET /metrics` - Prometheus text 0.0.4 or OpenMetrics 1.0

### 5. Frontend (`static/`)
- Separate HTML, CSS, and JavaScript files for maintainability
- Uses bundled Chart.js for interactive graphs
- Camera selector dropdown
- Time range selector
- Real-time update capability via periodic polling

**Frontend Structure:**
- `index.html` - Main dashboard HTML structure
- `style.css` - CSS styling for responsive design
- `app.js` - JavaScript application logic and Chart.js integration

## Project Structure

```
mqtt-camera-loudness/
├── pyproject.toml              # Project configuration and dependencies
├── config.yml                 # Runtime configuration
├── src/
│   └── mqtt_camera_loudness/
│       ├── __init__.py
│       ├── main.py             # Main application entry point
│       ├── mqtt_client.py      # MQTT client module
│       ├── data_processor.py   # Data processing logic
│       ├── storage.py          # Database interface
│       ├── memory_storage.py   # RAM-only dashboard history
│       ├── metrics.py          # Live metrics registry
│       ├── web_server.py       # Web dashboard server
│       └── static/             # Frontend assets (separate files)
│           ├── index.html      # Main dashboard HTML
│           ├── style.css       # CSS styling
│           └── app.js          # JavaScript application logic
├── tests/                      # Test modules
│   ├── __init__.py
│   ├── test_mqtt_client.py
│   ├── test_data_processor.py
│   └── test_storage.py
└── README.md
```

**Entry Points:**
- `mqtt-camera-loudness` - Main application
- `mqtt-camera-loudness-web` - Web dashboard only

## Data Flow

```
Frigate MQTT → MQTT Client → Data Processor → SQLite or RAM → Dashboard API
                                    ↓
                            Live metrics → /metrics → VictoriaMetrics or Alloy
```

## Configuration

**config.yml structure:**
```yaml
mqtt:
  server: mqtt://host:port
  user: username
  password: password

app:
  storage_mode: sqlite
  database_path: ./loudness.db
  web_port: 8080
  buffer_duration_minutes: 10
  data_retention_days: 30
  memory_history_hours: 24
  metrics_stale_after_seconds: 120
```

## Main Application (`src/mqtt_camera_loudness/main.py`)
- Initializes all modules
- Manages lifecycle and graceful shutdown
- Handles configuration loading
- Sets up logging
- Accessible via console script entry point

## Timezone Handling

### UTC-First Architecture

The system follows a UTC-first approach for all timestamp storage and processing:

**Backend (Python):**
- All timestamps use `datetime.now(timezone.utc)` for consistency
- Database stores all timestamps in UTC format (ISO 8601)
- API responses return UTC timestamps
- No local timezone dependencies in backend logic

**Frontend (JavaScript):**
- Receives UTC timestamps from API
- Converts to local time only for display purposes using `toLocaleTimeString()`
- Time range calculations use UTC to match database timestamps
- No timezone assumptions in data processing logic

**Benefits:**
- Immune to daylight saving time changes
- Consistent across different server timezones
- Simplified debugging and data analysis
- Future-proof for timezone configuration changes

### Time Flow Example

```
MQTT Data → UTC Storage → UTC API → Local Display
  (any TZ)     (UTC)       (UTC)      (Browser TZ)
```

## Dependencies & Package Management

**Package Manager:** `uv` - Modern Python package and project manager
- Faster than pip
- Built-in virtual environment management
- Lockfile support for reproducible builds

**pyproject.toml Configuration:**
```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "mqtt-camera-loudness"
version = "0.1.0"
description = "MQTT Camera Loudness Monitor"
dependencies = [
    "paho-mqtt>=1.6.0",
    "pyyaml>=6.0",
    "flask>=2.3.0",
    "prometheus-client>=0.21.1",
]

[project.scripts]
mqtt-camera-loudness = "mqtt_camera_loudness.main:main"
mqtt-camera-loudness-web = "mqtt_camera_loudness.web_server:main"

[dependency-groups]
dev = [
    "pytest>=7.0.0",
    "black>=23.0.0",
    "flake8>=6.0.0",
    "pytest-cov>=5.0.0",
]
```

**Core Dependencies:**
- `paho-mqtt` - MQTT client
- `sqlite3` - Built-in database (no external dependency)
- `pyyaml` - Configuration parsing
- `flask` - Lightweight web framework
- `prometheus-client` - Metric families and scrape format encoding

**Frontend:**
- Chart.js (bundled) - Graphing library
- No build tools or npm required

**Development Setup:**
```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create project and install dependencies
uv init mqtt-camera-loudness
cd mqtt-camera-loudness
uv add paho-mqtt pyyaml flask prometheus-client
uv add --dev pytest black flake8

# Run application
uv run mqtt-camera-loudness
```

## Error Handling

### "Let it Crash" Philosophy

This project follows the "let it crash" philosophy - when something goes wrong, the system should fail fast and visibly rather than hide problems with fallbacks or default values.

**Core Principles:**
- **No silent failures** - If data is missing or invalid, don't substitute fake/test data
- **No fallback values** - Don't provide defaults when real values aren't available
- **Fail fast** - Let errors bubble up rather than catching and hiding them
- **Visible failures** - Make problems obvious through logging and user-visible errors

### Specific Error Handling Rules

- MQTT connection failures: Exponential backoff retry (acceptable since network issues are transient)
- Database errors: Log and crash - database corruption should be immediately visible
- Invalid data: Log warnings and skip processing - don't substitute fake values
- Missing data: Show empty charts/UI states - never generate placeholder data
- Web server errors: Return appropriate HTTP status codes with real error messages
- Configuration errors: Crash immediately with clear error messages

## Logging

- Structured logging using Python's logging module
- Log levels: DEBUG, INFO, WARNING, ERROR
- Separate log files for different modules
- Rotation policy to prevent disk fill

## Time and Date Handling Best Practices

### Python Backend Rules
- **Always use UTC**: `datetime.now(timezone.utc)` instead of `datetime.now()`
- **Explicit timezone handling**: Import `timezone` from `datetime` module
- **ISO format storage**: Store timestamps as ISO 8601 strings in database
- **No local time assumptions**: Backend should not depend on server timezone

### Frontend JavaScript Rules
- **UTC for calculations**: Use UTC timestamps for all time range calculations
- **Local for display**: Convert to local time only when showing to users
- **Explicit timezone handling**: Add 'Z' suffix for UTC parsing if missing
- **Consistent API contracts**: Always expect UTC from backend APIs

### Database Schema Rules
- **UTC timestamps**: All DATETIME fields store UTC values
- **ISO 8601 format**: Use standard format for cross-platform compatibility
- **No timezone columns**: Avoid storing timezone information separately
- **Consistent naming**: Use 'timestamp' for main time fields, 'created_at' for metadata

## Code Style and Quality Guidelines

### Code Formatting
- **Black** for Python code formatting with 88 character line length
- **flake8** for linting with 100 character maximum line length
- All code must pass both Black formatting and flake8 linting checks

### Line Length Policy
- **Target**: 88 characters (Black default)
- **Maximum**: 100 characters (flake8 limit)
- **Strategy for long lines**:
  - Break function arguments across multiple lines
  - Use intermediate variables for complex expressions
  - Break long strings and template literals appropriately
  - Split long comments across multiple lines

### Import Organization
- Remove unused imports (flake8 F401 violations)
- Group imports: standard library, third-party, local imports
- Use explicit imports rather than wildcard imports

### Testing
- Comprehensive test coverage for all modules
- Tests must pass before marking tasks as complete
- Use pytest for test execution
- Mock external dependencies in unit tests

### Development Commands
```bash
# Format code
uv run black .

# Check linting
uv run flake8 src/

# Run tests
uv run pytest tests/ -v

# Install in development mode
uv sync --dev
```

### Frontend Code Organization
- **No inline HTML/CSS/JS** in Python source files
- **Separate files** for HTML, CSS, and JavaScript in `static/` directory
- **Modular JavaScript** with clear function separation
- **External CDN** for Chart.js to avoid bundling dependencies
- **Responsive design** with mobile-friendly CSS

## Future Considerations

- Data aggregation for longer time periods (hourly, daily)
- Alert system for loudness thresholds
- Export functionality (CSV, JSON)
- WebSocket support for real-time updates
- Docker containerization
