# MQTT Camera Loudness Monitor

Compare busy and quiet periods on a street using audio from a fixed Frigate camera.
The dashboard and exporter show the fraction of time above the camera's noise threshold
and the energy-equivalent digital level. Wind, rain, speech and changes in microphone
gain also affect the readings. Compare periods from the same camera at a stable gain.

## Deploy with Docker Compose

1. Enable audio detection in Frigate. The monitor subscribes to `frigate/+/audio/rms`.
2. Keep your existing `config.yml`. On a fresh installation, copy `config.example.yml`
   to `config.yml` and set the broker address and optional credentials.
   The broker must be reachable from the container and the config readable by its user.
3. For VictoriaMetrics deployments, set `app.storage_mode: memory` and
   `app.memory_history_hours: 24` in the private config. The example uses these
   settings. Existing configs that omit the storage mode continue to use SQLite.
4. In the repository directory, run the following commands.

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl -fsS http://localhost:8080/metrics
```

Open the dashboard on the same host and port. The Compose defaults use port 8080
inside and outside the container. If your config uses `app.web_port: 8081`, set
`APP_PORT=8081` in the Compose `.env` file. Set `PUBLISH_PORT=8081` there as well
to use 8081 on the host. A SQLite database at `/data/loudness.db` or
`./loudness.db` persists in the named volume. An existing host database requires
an explicit mount or copy into that volume.

### Deploy a published image with Ansible

The build host publishes the image. Give the deployment role the resulting
fully qualified image reference, including its `@sha256:…` digest. The target
host needs registry pull access and a container architecture matching the image.

1. Deploy `compose.yaml` in the Compose project directory. Render `config.yml`
   beside it using the MQTT broker address and credentials from inventory or
   Ansible Vault. The service reads it at `/app/config.yml`. Set the storage mode
   and dashboard history in this file. RAM history starts empty on each restart.
2. Set `LOUDNESS_IMAGE` to the published reference in the project's `.env`.
   Set `APP_PORT` to match `app.web_port` and `PUBLISH_PORT` to the host port
   that the scraper can reach. Both default to 8080.
3. From that directory, run the commands below. Have the role recreate the
   service when the contents of the bind-mounted config change so the process
   loads the new settings. To roll back, restore the previous image digest and
   repeat the pull and start steps.

```bash
docker compose config --quiet
docker compose pull mqtt-camera-loudness
docker compose up -d --no-build mqtt-camera-loudness
docker compose ps
```

## Scrape with VictoriaMetrics

Frigate publishes RMS blocks to MQTT. The monitor consumes those blocks and
serves gauges on HTTP `/metrics`. The scraper initiates the HTTP connection
every 15 seconds. The application connects to the MQTT broker for its input.

- If single-node VictoriaMetrics already scrapes exporters directly, add this
  job to its `-promscrape.config`.
- If vmagent collects for your installation, add the job to vmagent and keep
  its existing `-remoteWrite.url` and tenant settings. Query the destination
  VictoriaMetrics instance. Configure one scrape path for this exporter.

Merge the job entry into the existing `scrape_configs` list. When the Ansible
role manages a vmagent `scrape_config_files` fragment, render just the list of
jobs in that fragment. Set the target to the inventory DNS name and published
port reachable **from the scraper**. On a shared container network the service
name and internal port also work. Run the existing scraper reload handler after
a change (vmagent accepts `SIGHUP`). [Scrape job](victoriametrics-scrape.yml) ·
[VictoriaMetrics scrape configuration](https://docs.victoriametrics.com/victoriametrics/vmagent/#configuration-update)

**Verify a rollout.** From the scraper network, request
`http://<monitor-host>:<published-port>/healthz` (HTTP 204) and `/metrics`.
Check the scraper's `/targets` page for the job and its last scrape error.
Run the following queries in VMUI or Grafana. If `up` is 1 and
`mqtt_camera_loudness_mqtt_connected` is 0, check broker connectivity and
credentials. If both are 1 and RMS is absent, check that Frigate audio detection
is enabled and that live messages reach `frigate/<camera>/audio/rms`.

| Query | Expected result |
|---|---|
| `up{job="mqtt-camera-loudness"}` | 1 when the scraper can reach the exporter |
| `mqtt_camera_loudness_mqtt_connected` | 1 when the monitor is connected to the MQTT broker |
| `mqtt_camera_loudness_rms{job="mqtt-camera-loudness"}` | Current RMS reading per camera with recent input |
| `100 * mqtt_camera_loudness_activity_ratio` | Percentage of observed audio above the camera threshold |
| `mqtt_camera_loudness_energy_dbfs` | Energy-equivalent digital level in dBFS |
| `mqtt_camera_loudness_coverage_ratio` | Estimated fraction of the window observed, 0 to 1 |

A 15-second scrape interval captures the last completed five-minute window multiple
times. Instantaneous RMS appears on the first live message. Traffic and energy
appear at the end of a window with at least 80% coverage. After startup that can
take almost two windows. Missing input creates gaps in the series.

## Window calculations

All valid RMS blocks contribute, including silence. A raw sample per camera per
ten-second slot is kept separately for the dashboard. For equal-duration blocks
the energy-equivalent level is `10 * log10(mean((RMS / 32768)²))`. The activity
ratio is the fraction of blocks strictly above the configured threshold. An isolated
loud vehicle can raise the energy level while the activity ratio stays low.

The fallback threshold of −66.3 dBFS is a starting point for the original installation.
For another microphone, start around 6 dB above its quiet-night 20th percentile
and compare representative quiet and busy periods. Set overrides in
`app.activity_thresholds_dbfs` using the exact Frigate camera names. These are digital
levels referenced to full scale. Absolute environmental dB(A) would require a
calibrated measurement chain and frequency weighting.

The SQLite backend adds a separate window table on startup. Historical arithmetic
dBFS averages remain accessible in the dashboard and API. Historical 10-second
samples lack the full block sequence needed to reconstruct the new values exactly.

## Native usage and references

```bash
uv sync
uv run mqtt-camera-loudness -c config.yml
uv run pytest
```

- [Configuration and RAM sizing](CONFIGURATION.md)
- [API, Prometheus/OpenMetrics and Grafana Alloy](API.md)
- [Architecture](ARCHITECTURE.md)
- [Logging](LOGGING.md)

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

1. Check the deployment and configuration guides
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
