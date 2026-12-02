from database.db import get_connection, get_active_dataset


def test_app_startup_and_pages(client):
    routes = [
        "/",
        "/analytics",
        "/loss-detection",
        "/products",
        "/expenses",
        "/decision-support",
        "/simulator",
        "/data-management",
        "/reports",
        "/settings",
        "/login",
    ]
    for route in routes:
        resp = client.get(route)
        assert resp.status_code == 200, f"Route {route} returned {resp.status_code}"


def test_database_connectivity_and_persistence(app):
    db_path = app.config["DATABASE_PATH"]
    conn = get_connection(db_path)
    try:
        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected = {
            "users",
            "datasets",
            "business_records",
            "analysis_history",
            "loss_alerts",
            "recommendations",
        }
        assert expected.issubset(tables)

        ds = get_active_dataset(db_path)
        assert ds is not None
        assert ds["valid_rows"] > 0

        alerts_count = conn.execute("SELECT COUNT(*) FROM loss_alerts").fetchone()[0]
        recs_count = conn.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0]
        hist_count = conn.execute("SELECT COUNT(*) FROM analysis_history").fetchone()[0]
        assert alerts_count > 0
        assert recs_count > 0
        assert hist_count > 0
    finally:
        conn.close()
