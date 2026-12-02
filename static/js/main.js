// Global UI helpers
document.addEventListener("DOMContentLoaded", function () {
    const toggleBtn = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("appSidebar");
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", function () {
            sidebar.classList.toggle("show");
        });
    }

    // Global search shortcut: on Enter, navigate to Product Performance with query
    const globalSearch = document.getElementById("globalSearchInput");
    if (globalSearch) {
        globalSearch.addEventListener("keydown", function (e) {
            if (e.key === "Enter" && globalSearch.value.trim()) {
                window.location.href = "/products?q=" + encodeURIComponent(globalSearch.value.trim());
            }
        });
    }
});

function formatCurrency(val, symbol = "₹") {
    const num = Number(val) || 0;
    const sign = num < 0 ? "-" : "";
    return sign + symbol + Math.abs(num).toLocaleString("en-IN", {
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
    });
}
