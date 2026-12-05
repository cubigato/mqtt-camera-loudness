let windowChart = null;
let rawChart = null;
let averagedChart = null;
let autoRefreshInterval = null;
let isAutoRefresh = false;
let currentTheme = "auto";
const timeRanges = { "1h": 1, "6h": 6, "24h": 24, "7d": 24 * 7, "30d": 24 * 30 };

// Initialize dashboard
document.addEventListener("DOMContentLoaded", async function () {
  // Test if Chart.js is loaded
  if (typeof Chart === "undefined") {
    console.error("Chart.js is not loaded!");
    showError("Chart.js library failed to load");
    return;
  }
  console.log("Chart.js loaded successfully:", Chart.version);

  // Initialize theme
  initializeTheme();

  await loadHistoryRange();
  refreshData();

  // Add event listeners for automatic updates
  document
    .getElementById("cameraSelect")
    .addEventListener("change", refreshData);
  document.getElementById("timeRange").addEventListener("change", refreshData);
});

function showTab(tabName, tab) {
  // Update tab buttons
  document
    .querySelectorAll(".tab")
    .forEach((tab) => tab.classList.remove("active"));
  tab.classList.add("active");

  // Update tab content
  document
    .querySelectorAll(".tab-content")
    .forEach((content) => content.classList.remove("active"));
  document.getElementById(tabName + "Tab").classList.add("active");
  refreshData();
}

async function loadHistoryRange() {
  try {
    const response = await fetch("/api/status");
    const data = await response.json();
    if (data.storage?.mode !== "memory") {
      return;
    }

    const select = document.getElementById("timeRange");
    const hours = data.storage.history_hours;
    for (const option of Array.from(select.options)) {
      if (timeRanges[option.value] > hours) {
        option.remove();
      }
    }
    let fullRange = Array.from(select.options).find(
      (option) => timeRanges[option.value] === hours,
    );
    if (!fullRange) {
      timeRanges.retained = hours;
      fullRange = new Option(`Last ${hours} Hours`, "retained");
      select.add(fullRange);
    }
    fullRange.textContent += " (RAM history)";
  } catch (error) {
    console.error("Error loading history range:", error);
  }
}

async function loadCameras() {
  try {
    const response = await fetch("/api/cameras");
    const data = await response.json();

    if (data.success) {
      const select = document.getElementById("cameraSelect");
      const selectedCamera = select.value;
      select.innerHTML = '<option value="">All cameras</option>';

      data.cameras.forEach((camera) => {
        const option = document.createElement("option");
        option.value = camera;
        option.textContent = camera;
        select.appendChild(option);
      });
      if (data.cameras.includes(selectedCamera)) {
        select.value = selectedCamera;
      }
    }
  } catch (error) {
    console.error("Error loading cameras:", error);
  }
}

async function refreshData() {
  showLoading(true);
  hideError();

  try {
    await loadCameras();
    const camera = document.getElementById("cameraSelect").value;
    const timeRange = document.getElementById("timeRange").value;
    console.log(
      "Refreshing data for camera:",
      camera,
      "time range:",
      timeRange,
    );

    const hours = timeRanges[timeRange];
    // Use current UTC time for end time (database now stores UTC timestamps)
    const endTimeUTC = new Date();
    const hoursInMs = hours * 60 * 60 * 1000;
    const startTimeUTC = new Date(endTimeUTC.getTime() - hoursInMs);

    console.log(
      "Time range:",
      timeRange,
      "from",
      startTimeUTC.toISOString(),
      "to",
      endTimeUTC.toISOString(),
    );

    const tab = document.querySelector(".tab-content.active").id;
    document.getElementById("statsContainer").style.display = tab === "averagedTab" ? "" : "none";
    if (tab === "windowsTab") {
      await loadWindows(camera, startTimeUTC, endTimeUTC);
    } else if (tab === "rawTab") {
      await loadRawData(camera, startTimeUTC, endTimeUTC);
    } else {
      await Promise.all([loadAveragedData(camera, startTimeUTC, endTimeUTC), loadStats(camera)]);
    }
  } catch (error) {
    console.error("Error in refreshData:", error);
    showError("Error loading data: " + error.message);
  } finally {
    showLoading(false);
  }
}

async function loadWindows(camera, start, end) {
  const params = new URLSearchParams({start: start.toISOString(), end: end.toISOString(), limit: "200000"});
  if (camera) params.set("camera", camera);
  const response = await fetch(`/api/loudness/windows?${params}`);
  const result = await response.json();
  if (!result.success) throw new Error(result.error);
  const series = new Map();
  let sparse = 0;
  for (const row of result.data.reverse()) {
    const x = row.window_end * 1000;
    if (!series.has(row.camera_name)) series.set(row.camera_name, {activity: [], energy: []});
    const {activity, energy} = series.get(row.camera_name);
    const previous = activity.at(-1);
    if (previous && x - previous.x > row.duration_seconds * 1000) {
      activity.push({x: previous.x + 1, y: null});
      energy.push({x: previous.x + 1, y: null});
    }
    if (row.activity_ratio === null) sparse++;
    activity.push({x, y: row.activity_ratio === null ? null : row.activity_ratio * 100});
    energy.push({x, y: row.mean_square > 0 ? 10 * Math.log10(row.mean_square) : null});
  }
  document.getElementById("windowStatus").textContent = result.count
    ? `${result.count} completed windows · ${sparse} below 80% coverage`
    : "Waiting for a completed window in this time range.";
  if (windowChart) windowChart.destroy();
  const datasets = [];
  for (const [name, values] of series) {
    const color = `hsl(${(datasets.length * 69 + 200) % 360} 65% 50%)`;
    datasets.push(
      {label: name + " activity (%)", data: values.activity, yAxisID: "activity", borderColor: color},
      {label: name + " energy (dBFS)", data: values.energy, yAxisID: "energy", borderColor: color, borderDash: [4, 3]},
    );
  }
  const theme = getThemeAwareChartOptions();
  windowChart = new Chart(document.getElementById("windowChart"), {
    type: "line", data: {datasets},
    options: {...theme, responsive: true, maintainAspectRatio: false, parsing: false, animation: false,
      plugins: {...theme.plugins, tooltip: {...theme.plugins.tooltip, callbacks: {
        title: items => items.length ? new Date(items[0].parsed.x).toLocaleString() : "",
      }}},
      scales: {
        x: timeAxis(theme, start, end),
        activity: {...theme.scales.y, position: "left", min: 0, max: 100, title: {display: true, text: "Time above threshold (%)"}},
        energy: {...theme.scales.y, position: "right", grid: {drawOnChartArea: false}, title: {display: true, text: "Energy-equivalent level (dBFS)"}},
      }
    },
  });
}

async function loadRawData(camera, startTime, endTime) {
  const params = new URLSearchParams({
    start: startTime.toISOString(),
    end: endTime.toISOString(),
    limit: "200000",
    metric_type: "rms",
  });

  if (camera) {
    params.append("camera", camera);
  }

  console.log("Loading raw data with URL:", `/api/loudness/raw?${params}`);

  const response = await fetch(`/api/loudness/raw?${params}`);
  const data = await response.json();

  if (data.success) {
    console.log("Raw data count:", data.data.length);
    if (data.data.length === 0) {
      console.warn("No raw data found for the selected criteria");
    }
    updateRawChart(data.data, startTime, endTime);
  } else {
    throw new Error(data.error);
  }
}

async function loadAveragedData(camera, startTime, endTime) {
  const params = new URLSearchParams({
    start: startTime.toISOString(),
    end: endTime.toISOString(),
    limit: "200000",
  });

  if (camera) {
    params.append("camera", camera);
  }

  console.log(
    "Loading averaged data with URL:",
    `/api/loudness/averaged?${params}`,
  );

  const response = await fetch(`/api/loudness/averaged?${params}`);
  const data = await response.json();

  if (data.success) {
    console.log("Averaged data count:", data.data.length);
    if (data.data.length === 0) {
      console.warn("No averaged data found for the selected criteria");
    }
    updateAveragedChart(data.data);
  } else {
    throw new Error(data.error);
  }
}

async function loadStats(camera) {
  const params = new URLSearchParams();
  if (camera) {
    params.append("camera", camera);
  }

  const response = await fetch(`/api/stats?${params}`);
  const data = await response.json();

  if (data.success) {
    updateStats(data.stats);
  } else {
    throw new Error(data.error);
  }
}

function timeAxis(theme, start, end) {
  const format = new Intl.DateTimeFormat([], {month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"});
  return {...theme.scales.x, type: "linear", min: +start, max: +end,
    ticks: {...theme.scales.x.ticks, maxTicksLimit: 7, callback: x => format.format(x)}};
}

function updateRawChart(data, start, end) {
  if (rawChart) rawChart.destroy();
  const cameras = new Map();
  for (const row of data.reverse()) {
    if (!cameras.has(row.camera_name)) cameras.set(row.camera_name, []);
    cameras.get(row.camera_name).push({x: Date.parse(row.timestamp), y: row.loudness_value});
  }
  const datasets = [];
  for (const [camera, points] of cameras) {
    const stride = Math.max(1, Math.ceil(points.length / 5000));
    datasets.push({label: camera + " RMS", data: points.filter((_, i) => i % stride === 0),
      borderColor: `hsl(${(datasets.length * 138 + 200) % 360} 65% 50%)`, showLine: false});
  }
  const theme = getThemeAwareChartOptions();
  rawChart = new Chart(document.getElementById("rawChart"), {
    type: "scatter", data: {datasets},
    options: {...theme, maintainAspectRatio: false, parsing: false, animation: false,
      scales: {x: timeAxis(theme, start, end), y: {...theme.scales.y, beginAtZero: true,
        title: {...theme.scales.y.title, display: true, text: "RMS (PCM units)"}}}}
  });
}

function updateAveragedChart(data) {
  try {
    console.log("updateAveragedChart called with", data.length, "records");

    const canvas = document.getElementById("averagedChart");
    if (!canvas) {
      console.error("Averaged chart canvas not found!");
      return;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) {
      console.error("Could not get 2d context from averaged chart canvas!");
      return;
    }

    // Safely destroy existing chart
    if (averagedChart) {
      console.log("Destroying existing averaged chart");
      averagedChart.destroy();
      averagedChart = null;
    }

    console.log("Averaged data received:", data.length, "records");

    // Check if data is empty
    if (data.length === 0) {
      console.warn("No averaged data to display");
      return;
    }

    // Create chart points from averaged data (no metric_type filtering needed for averages)
    const points = [];
    data.forEach((record) => {
      // Parse UTC timestamp from database and convert to Date object
      const timestamp = new Date(record.timestamp.replace("+00:00", "Z"));
      const loudness = parseFloat(record.average_loudness);

      if (!isNaN(loudness) && !isNaN(timestamp.getTime())) {
        points.push({
          x: timestamp,
          y: loudness,
        });
      }
    });

    // Sort by timestamp chronologically (oldest to newest for chart display)
    // Database returns newest first, but charts need chronological order
    points.sort((a, b) => a.x.getTime() - b.x.getTime());

    if (points.length === 0) {
      console.warn("No averaged data found for selected time range");
      return;
    }

    console.log("Processed", points.length, "averaged dBFS points for chart");

    // Limit points for performance - sample if too many
    const maxPoints = 5000;
    let sampledPoints = points;
    if (points.length > maxPoints) {
      const sampleRate = Math.ceil(points.length / maxPoints);
      sampledPoints = points.filter((_, index) => index % sampleRate === 0);
      console.log(
        `Sampled ${sampledPoints.length} from ${points.length} averaged points (every ${sampleRate}th point)`,
      );
    }

    // Create optimized labels with date only on first tick and day changes
    const chartData = sampledPoints.map((point, index) => ({
      x: createOptimizedTimeLabel(point.x, index, sampledPoints),
      y: point.y,
    }));

    const themeOptions = getThemeAwareChartOptions();

    averagedChart = new Chart(ctx, {
      type: "line",
      data: {
        labels: chartData.map((d) => d.x),
        datasets: [
          {
            label: "Average Loudness (dBFS)",
            data: chartData.map((d) => d.y),
            borderColor: "#36A2EB",
            backgroundColor: "#36A2EB20",
            fill: false,
            tension: 0.1,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        ...themeOptions,
        scales: {
          ...themeOptions.scales,
          x: {
            ...themeOptions.scales.x,
            title: {
              ...themeOptions.scales.x.title,
              display: true,
              text: `Date & Time (${Intl.DateTimeFormat().resolvedOptions().timeZone})`,
            },
            ticks: {
              ...themeOptions.scales.x.ticks,
              ...getTickConfigForTimeRange(),
            },
          },
          y: {
            ...themeOptions.scales.y,
            title: {
              ...themeOptions.scales.y.title,
              display: true,
              text: "Average Loudness (dBFS)",
            },
            beginAtZero: false,
          },
        },
      },
    });

    console.log(
      "Averaged chart created successfully with",
      points.length,
      "points",
    );
  } catch (error) {
    console.error("Error creating averaged chart:", error);
    showError("Failed to create averaged chart: " + error.message);
  }
}

function updateStats(stats) {
  const container = document.getElementById("statsContainer");
  container.innerHTML = "";

  // Raw data stats
  if (stats.raw_data) {
    const rawStats = stats.raw_data;
    const avgLoudness = Number.isFinite(rawStats.avg_loudness)
      ? rawStats.avg_loudness.toFixed(2)
      : "N/A";

    container.innerHTML += `
            <div class="stat-card">
                <div class="stat-title">Raw Data Points</div>
                <div class="stat-value">${rawStats.count || 0}</div>
                <div class="stat-label">Total measurements</div>
            </div>
            <div class="stat-card">
                <div class="stat-title">Average Loudness</div>
                <div class="stat-value">${avgLoudness}</div>
                <div class="stat-label">dBFS (raw data)</div>
            </div>
        `;
  }

  // Averaged data stats
  if (stats.averaged_data) {
    const avgStats = stats.averaged_data;
    const overallAvg = Number.isFinite(avgStats.avg_loudness)
      ? avgStats.avg_loudness.toFixed(2)
      : "N/A";

    container.innerHTML += `
            <div class="stat-card">
                <div class="stat-title">Average Points</div>
                <div class="stat-value">${avgStats.count || 0}</div>
                <div class="stat-label">10-minute intervals</div>
            </div>
            <div class="stat-card">
                <div class="stat-title">Overall Average</div>
                <div class="stat-value">${overallAvg}</div>
                <div class="stat-label">dBFS (averaged)</div>
            </div>
        `;
  }
}

function toggleAutoRefresh() {
  const btn = document.getElementById("autoRefreshBtn");

  if (isAutoRefresh) {
    clearInterval(autoRefreshInterval);
    autoRefreshInterval = null;
    btn.textContent = "Enable Auto-refresh";
    isAutoRefresh = false;
  } else {
    autoRefreshInterval = setInterval(refreshData, 30000); // 30 seconds
    btn.textContent = "Disable Auto-refresh";
    isAutoRefresh = true;
  }
}

function showLoading(show) {
  document.getElementById("loading").style.display = show ? "block" : "none";
}

function showError(message) {
  const errorDiv = document.getElementById("error");
  errorDiv.textContent = message;
  errorDiv.style.display = "block";
}

function hideError() {
  document.getElementById("error").style.display = "none";
}

function getTickConfigForTimeRange() {
  const timeRange = document.getElementById("timeRange").value;

  switch (timeRange) {
    case "1h":
      return { maxTicksLimit: 7 };
    case "6h":
      return { maxTicksLimit: 13 };
    case "24h":
      return { maxTicksLimit: 24 };
    case "7d":
      return { maxTicksLimit: 15 };
    case "30d":
      return { maxTicksLimit: 16 };
    default:
      return { maxTicksLimit: 10 };
  }
}

function createOptimizedTimeLabel(timestamp, index, allPoints) {
  const currentDate = new Date(timestamp);
  const timeRange = document.getElementById("timeRange").value;

  // Round time based on the current time range
  const roundedDate = roundTimeForRange(currentDate, timeRange);

  // Format time part with rounded time
  const timeStr = roundedDate.toLocaleString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

  // Check if we need to show date based on time range
  let showDate = shouldShowDateForTimeRange(
    timeRange,
    index,
    roundedDate,
    allPoints,
  );

  if (showDate) {
    // Format date as yyyy-mm-dd
    const dateStr = roundedDate.toLocaleDateString("en-CA"); // en-CA gives yyyy-mm-dd format
    return `${dateStr} ${timeStr}`;
  } else {
    return timeStr;
  }
}

function roundTimeForRange(date, timeRange) {
  const roundedDate = new Date(date);

  switch (timeRange) {
    case "1h":
      // Round to nearest 10 minutes
      const minutes10 = roundedDate.getMinutes();
      const rounded10 = Math.round(minutes10 / 10) * 10;
      if (rounded10 === 60) {
        roundedDate.setHours(roundedDate.getHours() + 1);
        roundedDate.setMinutes(0, 0, 0);
      } else {
        roundedDate.setMinutes(rounded10, 0, 0);
      }
      break;

    case "6h":
      // Round to nearest 30 minutes
      const minutes30 = roundedDate.getMinutes();
      const rounded30 = Math.round(minutes30 / 30) * 30;
      if (rounded30 === 60) {
        roundedDate.setHours(roundedDate.getHours() + 1);
        roundedDate.setMinutes(0, 0, 0);
      } else {
        roundedDate.setMinutes(rounded30, 0, 0);
      }
      break;

    case "24h":
      // Round to nearest hour
      const minutes60 = roundedDate.getMinutes();
      if (minutes60 >= 30) {
        roundedDate.setHours(roundedDate.getHours() + 1);
      }
      roundedDate.setMinutes(0, 0, 0);
      break;

    case "7d":
      // Round to nearest 6 hours (00:00, 06:00, 12:00, 18:00)
      const hour = roundedDate.getHours();
      let roundedHour;
      if (hour < 3) {
        roundedHour = 0;
      } else if (hour < 9) {
        roundedHour = 6;
      } else if (hour < 15) {
        roundedHour = 12;
      } else if (hour < 21) {
        roundedHour = 18;
      } else {
        roundedHour = 0;
        roundedDate.setDate(roundedDate.getDate() + 1);
      }
      roundedDate.setHours(roundedHour, 0, 0, 0);
      break;

    case "30d":
      // Round to daily intervals at 12:00
      if (roundedDate.getHours() >= 18) {
        // After 18:00, round to next day 12:00
        roundedDate.setDate(roundedDate.getDate() + 1);
      }
      roundedDate.setHours(12, 0, 0, 0);
      break;

    default:
      // Fallback: round to nearest 5 minutes
      const minutes5 = roundedDate.getMinutes();
      const rounded5 = Math.round(minutes5 / 5) * 5;
      if (rounded5 === 60) {
        roundedDate.setHours(roundedDate.getHours() + 1);
        roundedDate.setMinutes(0, 0, 0);
      } else {
        roundedDate.setMinutes(rounded5, 0, 0);
      }
      break;
  }

  return roundedDate;
}

function shouldShowDateForTimeRange(timeRange, index, currentDate, allPoints) {
  // Always show date on first point
  if (index === 0) {
    return true;
  }

  // For 30d range, always show dates since we're dealing with long periods
  if (timeRange === "30d") {
    return true;
  }

  // For 7d range, show date every day or when day changes
  if (timeRange === "7d") {
    if (index > 0) {
      const prevDate = new Date(allPoints[index - 1].x);
      if (
        currentDate.getDate() !== prevDate.getDate() ||
        currentDate.getMonth() !== prevDate.getMonth() ||
        currentDate.getFullYear() !== prevDate.getFullYear()
      ) {
        return true;
      }
    }
    return false;
  }

  // For shorter ranges (1h, 6h, 24h), only show date when day changes
  if (index > 0) {
    const prevDate = new Date(allPoints[index - 1].x);
    if (
      currentDate.getDate() !== prevDate.getDate() ||
      currentDate.getMonth() !== prevDate.getMonth() ||
      currentDate.getFullYear() !== prevDate.getFullYear()
    ) {
      return true;
    }
  }

  return false;
}

function getRandomColor() {
  const colors = [
    "#FF6384",
    "#36A2EB",
    "#FFCE56",
    "#4BC0C0",
    "#9966FF",
    "#FF9F40",
    "#FF6384",
    "#C9CBCF",
  ];
  return colors[Math.floor(Math.random() * colors.length)];
}

// Theme management functions
function initializeTheme() {
  // Get saved theme preference or default to auto
  const savedTheme = localStorage.getItem("theme") || "auto";
  currentTheme = savedTheme;

  applyTheme(savedTheme);
  updateThemeToggleButton(savedTheme);
}

function toggleTheme() {
  // Cycle through themes: auto -> light -> dark -> auto
  let newTheme;
  switch (currentTheme) {
    case "auto":
      newTheme = "light";
      break;
    case "light":
      newTheme = "dark";
      break;
    case "dark":
      newTheme = "auto";
      break;
    default:
      newTheme = "auto";
  }

  currentTheme = newTheme;
  localStorage.setItem("theme", newTheme);
  applyTheme(newTheme);
  updateThemeToggleButton(newTheme);

  // Refresh charts to apply new theme colors
  setTimeout(() => {
    refreshData();
  }, 100);
}

function applyTheme(theme) {
  const html = document.documentElement;

  // Remove existing theme attributes
  html.removeAttribute("data-theme");

  // Apply new theme
  if (theme === "light") {
    html.setAttribute("data-theme", "light");
  } else if (theme === "dark") {
    html.setAttribute("data-theme", "dark");
  }
  // For 'auto', let CSS prefers-color-scheme handle it
}

function updateThemeToggleButton(theme) {
  const button = document.getElementById("themeToggle");

  switch (theme) {
    case "auto":
      button.innerHTML = "🌓 Auto";
      button.title = "Theme: Auto (follows system preference)";
      break;
    case "light":
      button.innerHTML = "☀️ Light";
      button.title = "Theme: Light";
      break;
    case "dark":
      button.innerHTML = "🌙 Dark";
      button.title = "Theme: Dark";
      break;
  }
}

function getThemeAwareChartOptions() {
  // Get current effective theme colors
  const computedStyle = getComputedStyle(document.documentElement);
  const textColor = computedStyle.getPropertyValue("--text-primary").trim();
  const mutedColor = computedStyle.getPropertyValue("--text-muted").trim();
  const borderColor = computedStyle.getPropertyValue("--border-color").trim();

  return {
    plugins: {
      legend: {
        labels: {
          color: textColor,
        },
      },
    },
    scales: {
      x: {
        ticks: {
          color: mutedColor,
        },
        grid: {
          color: borderColor,
          borderColor: borderColor,
        },
        title: {
          color: textColor,
        },
      },
      y: {
        ticks: {
          color: mutedColor,
        },
        grid: {
          color: borderColor,
          borderColor: borderColor,
        },
        title: {
          color: textColor,
        },
      },
    },
  };
}
