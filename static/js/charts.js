// Reusable Chart.js builders
function createLineChart(canvasId, labels, datasets) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;
    return new Chart(ctx, {
        type: "line",
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: "index", intersect: false },
            plugins: {
                legend: { position: "top", labels: { usePointStyle: true, boxWidth: 8 } },
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: { color: "#F1F5F9" },
                    ticks: { font: { size: 11 } },
                },
                x: {
                    grid: { display: false },
                    ticks: { font: { size: 11 } },
                },
            },
        },
    });
}

function createBarChart(canvasId, labels, datasets, stacked = false) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;
    return new Chart(ctx, {
        type: "bar",
        data: { labels, datasets },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: "top", labels: { usePointStyle: true, boxWidth: 8 } },
            },
            scales: {
                y: {
                    stacked,
                    grid: { color: "#F1F5F9" },
                    ticks: { font: { size: 11 } },
                },
                x: {
                    stacked,
                    grid: { display: false },
                    ticks: { font: { size: 11 } },
                },
            },
        },
    });
}

function createDoughnutChart(canvasId, labels, data, colors) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return null;
    return new Chart(ctx, {
        type: "doughnut",
        data: {
            labels,
            datasets: [{ data, backgroundColor: colors, borderWidth: 0 }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: "66%",
            plugins: {
                legend: {
                    position: "right",
                    labels: { usePointStyle: true, boxWidth: 10, font: { size: 11 } },
                },
            },
        },
    });
}
