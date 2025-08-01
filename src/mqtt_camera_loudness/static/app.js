let rawChart = null;
let averagedChart = null;
let autoRefreshInterval = null;
let isAutoRefresh = false;

// Initialize dashboard
document.addEventListener('DOMContentLoaded', function() {
    loadCameras();
    refreshData();
});

function showTab(tabName) {
    // Update tab buttons
    document.querySelectorAll('.tab').forEach(tab =>
        tab.classList.remove('active')
    );
    event.target.classList.add('active');

    // Update tab content
    document.querySelectorAll('.tab-content').forEach(content =>
        content.classList.remove('active')
    );
    document.getElementById(tabName + 'Tab').classList.add('active');
}

async function loadCameras() {
    try {
        const response = await fetch('/api/cameras');
        const data = await response.json();

        if (data.success) {
            const select = document.getElementById('cameraSelect');
            select.innerHTML = '<option value="">All cameras</option>';

            data.cameras.forEach(camera => {
                const option = document.createElement('option');
                option.value = camera;
                option.textContent = camera;
                select.appendChild(option);
            });
        }
    } catch (error) {
        console.error('Error loading cameras:', error);
    }
}

async function refreshData() {
    const camera = document.getElementById('cameraSelect').value;
    const timeRange = document.getElementById('timeRange').value;

    showLoading(true);
    hideError();

    try {
        const timeRanges = {
            '1h': 1,
            '6h': 6,
            '24h': 24,
            '7d': 24 * 7,
            '30d': 24 * 30
        };

        const hours = timeRanges[timeRange];
        const endTime = new Date();
        const hoursInMs = hours * 60 * 60 * 1000;
        const startTime = new Date(endTime.getTime() - hoursInMs);

        // Load data
        await Promise.all([
            loadRawData(camera, startTime, endTime),
            loadAveragedData(camera, startTime, endTime),
            loadStats(camera)
        ]);

    } catch (error) {
        showError('Error loading data: ' + error.message);
    } finally {
        showLoading(false);
    }
}

async function loadRawData(camera, startTime, endTime) {
    const params = new URLSearchParams({
        start: startTime.toISOString(),
        end: endTime.toISOString(),
        limit: '10000'
    });

    if (camera) {
        params.append('camera', camera);
    }

    const response = await fetch(`/api/loudness/raw?${params}`);
    const data = await response.json();

    if (data.success) {
        updateRawChart(data.data);
    } else {
        throw new Error(data.error);
    }
}

async function loadAveragedData(camera, startTime, endTime) {
    const params = new URLSearchParams({
        start: startTime.toISOString(),
        end: endTime.toISOString(),
        limit: '10000'
    });

    if (camera) {
        params.append('camera', camera);
    }

    const response = await fetch(`/api/loudness/averaged?${params}`);
    const data = await response.json();

    if (data.success) {
        updateAveragedChart(data.data);
    } else {
        throw new Error(data.error);
    }
}

async function loadStats(camera) {
    const params = new URLSearchParams();
    if (camera) {
        params.append('camera', camera);
    }

    const response = await fetch(`/api/stats?${params}`);
    const data = await response.json();

    if (data.success) {
        updateStats(data.stats);
    } else {
        throw new Error(data.error);
    }
}

function updateRawChart(data) {
    const ctx = document.getElementById('rawChart').getContext('2d');

    if (rawChart) {
        rawChart.destroy();
    }

    // Group data by camera
    const datasets = {};
    data.reverse().forEach(record => {
        if (!datasets[record.camera_name]) {
            datasets[record.camera_name] = {
                label: record.camera_name,
                data: [],
                borderColor: getRandomColor(),
                fill: false,
                tension: 0.1
            };
        }

        datasets[record.camera_name].data.push({
            x: new Date(record.timestamp),
            y: record.loudness_value
        });
    });

    rawChart = new Chart(ctx, {
        type: 'line',
        data: {
            datasets: Object.values(datasets)
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                title: {
                    display: true,
                    text: 'Raw Loudness Data (dBFS)'
                }
            },
            scales: {
                x: {
                    type: 'time',
                    time: {
                        displayFormats: {
                            minute: 'HH:mm',
                            hour: 'HH:mm'
                        }
                    }
                },
                y: {
                    title: {
                        display: true,
                        text: 'Loudness (dBFS)'
                    }
                }
            }
        }
    });
}

function updateAveragedChart(data) {
    const ctx = document.getElementById('averagedChart').getContext('2d');

    if (averagedChart) {
        averagedChart.destroy();
    }

    // Group data by camera
    const datasets = {};
    data.reverse().forEach(record => {
        if (!datasets[record.camera_name]) {
            datasets[record.camera_name] = {
                label: record.camera_name,
                data: [],
                borderColor: getRandomColor(),
                fill: false,
                tension: 0.1
            };
        }

        datasets[record.camera_name].data.push({
            x: new Date(record.timestamp),
            y: record.average_loudness
        });
    });

    averagedChart = new Chart(ctx, {
        type: 'line',
        data: {
            datasets: Object.values(datasets)
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                title: {
                    display: true,
                    text: '10-Minute Average Loudness (dBFS)'
                }
            },
            scales: {
                x: {
                    type: 'time',
                    time: {
                        displayFormats: {
                            minute: 'HH:mm',
                            hour: 'HH:mm'
                        }
                    }
                },
                y: {
                    title: {
                        display: true,
                        text: 'Average Loudness (dBFS)'
                    }
                }
            }
        }
    });
}

function updateStats(stats) {
    const container = document.getElementById('statsContainer');
    container.innerHTML = '';

    // Raw data stats
    if (stats.raw_data) {
        const rawStats = stats.raw_data;
        const avgLoudness = rawStats.avg_loudness ?
            rawStats.avg_loudness.toFixed(2) : 'N/A';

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
        const overallAvg = avgStats.avg_loudness ?
            avgStats.avg_loudness.toFixed(2) : 'N/A';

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
    const btn = document.getElementById('autoRefreshBtn');

    if (isAutoRefresh) {
        clearInterval(autoRefreshInterval);
        btn.textContent = 'Enable Auto-refresh';
        isAutoRefresh = false;
    } else {
        autoRefreshInterval = setInterval(refreshData, 30000); // 30 seconds
        btn.textContent = 'Disable Auto-refresh';
        isAutoRefresh = true;
    }
}

function showLoading(show) {
    document.getElementById('loading').style.display = show ? 'block' : 'none';
}

function showError(message) {
    const errorDiv = document.getElementById('error');
    errorDiv.textContent = message;
    errorDiv.style.display = 'block';
}

function hideError() {
    document.getElementById('error').style.display = 'none';
}

function getRandomColor() {
    const colors = [
        '#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0',
        '#9966FF', '#FF9F40', '#FF6384', '#C9CBCF'
    ];
    return colors[Math.floor(Math.random() * colors.length)];
}
