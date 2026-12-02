import json
from flask import current_app, session

from database.db import get_connection, get_active_dataset
from services.analytics_engine import get_records_dataframe, run_full_analytics
from services.loss_detector import detect_losses
from services.decision_support import generate_recommendations


def get_current_user() -> dict:
    """Return the logged-in user or default demo owner profile."""
    db_path = current_app.config["DATABASE_PATH"]
    user_id = session.get("user_id")
    conn = get_connection(db_path)
    try:
        if user_id:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row:
                return dict(row)
        row = conn.execute("SELECT * FROM users ORDER BY id ASC LIMIT 1").fetchone()
        if row:
            return dict(row)
        return {
            "id": None,
            "username": "admin",
            "full_name": "John Doe",
            "email": "john@apexretail.example",
            "role": "owner",
            "currency": "₹",
            "business_name": "Apex Retail Store",
            "low_margin_threshold": 12.0,
            "excess_discount_threshold": 20.0,
            "expense_spike_threshold": 20.0,
            "revenue_drop_threshold": 10.0,
        }
    finally:
        conn.close()


def get_user_thresholds(user: dict) -> dict:
    return {
        "low_margin_threshold": user.get("low_margin_threshold", 12.0),
        "excess_discount_threshold": user.get("excess_discount_threshold", 20.0),
        "expense_spike_threshold": user.get("expense_spike_threshold", 20.0),
        "revenue_drop_threshold": user.get("revenue_drop_threshold", 10.0),
    }


def compute_and_persist_analysis(
    db_path: str,
    dataset_id: int,
    thresholds: dict,
    start_month: str | None = None,
    end_month: str | None = None,
    persist: bool = True,
) -> tuple[dict, list[dict], list[dict]]:
    """Run analytics, loss detection, and recommendations, optionally persisting to SQLite."""
    df = get_records_dataframe(db_path, dataset_id, start_month, end_month)
    analytics = run_full_analytics(db_path, dataset_id, thresholds, start_month, end_month)
    alerts = detect_losses(analytics, df, thresholds)
    recommendations = generate_recommendations(analytics, alerts)

    if persist and not start_month and not end_month and analytics.get("has_data"):
        kpis = analytics["kpis"]
        conn = get_connection(db_path)
        try:
            cur = conn.execute(
                """
                INSERT INTO analysis_history (
                    dataset_id, total_revenue, total_cogs, total_operating_expenses,
                    total_expenses, gross_profit, net_profit, profit_margin, total_loss,
                    total_units_sold, avg_transaction_value, active_alerts_count,
                    health_score, summary_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    kpis["total_revenue"],
                    kpis["total_cogs"],
                    kpis["total_operating_expenses"],
                    kpis["total_expenses"],
                    kpis["gross_profit"],
                    kpis["net_profit"],
                    kpis["profit_margin"],
                    kpis["total_loss"],
                    kpis["total_units_sold"],
                    kpis["avg_transaction_value"],
                    len(alerts),
                    kpis["health_score"],
                    json.dumps({"product_classification_counts": analytics["product_classification_counts"]}),
                ),
            )
            analysis_id = int(cur.lastrowid)

            # Replace alerts and recommendations for this dataset with fresh analytical results
            conn.execute("DELETE FROM loss_alerts WHERE dataset_id = ?", (dataset_id,))
            conn.execute("DELETE FROM recommendations WHERE dataset_id = ?", (dataset_id,))

            conn.executemany(
                """
                INSERT INTO loss_alerts (
                    dataset_id, analysis_id, rule_code, problem, affected_target,
                    supporting_figures, financial_impact, severity, explanation,
                    recommended_action, root_causes_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        dataset_id,
                        analysis_id,
                        a["rule_code"],
                        a["problem"],
                        a["affected_target"],
                        a["supporting_figures"],
                        a["financial_impact"],
                        a["severity"],
                        a["explanation"],
                        a["recommended_action"],
                        json.dumps(a.get("root_causes", [])),
                    )
                    for a in alerts
                ],
            )

            conn.executemany(
                """
                INSERT INTO recommendations (
                    dataset_id, analysis_id, problem, supporting_data,
                    financial_impact, suggested_action, priority,
                    expected_benefit, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        dataset_id,
                        analysis_id,
                        r["problem"],
                        r["supporting_data"],
                        r["financial_impact"],
                        r["suggested_action"],
                        r["priority"],
                        r["expected_benefit"],
                        r["reason"],
                    )
                    for r in recommendations
                ],
            )
            conn.commit()
        finally:
            conn.close()

    return analytics, alerts, recommendations


def get_dashboard_context(start_month: str | None = None, end_month: str | None = None) -> dict:
    """Load full context needed by pages."""
    db_path = current_app.config["DATABASE_PATH"]
    user = get_current_user()
    thresholds = get_user_thresholds(user)
    dataset = get_active_dataset(db_path)

    if not dataset:
        return {
            "user": user,
            "dataset": None,
            "analytics": {"has_data": False, "kpis": {}, "monthly": [], "products": [], "expenses": {}, "root_causes": [], "available_months": []},
            "alerts": [],
            "recommendations": [],
            "start_month": start_month or "",
            "end_month": end_month or "",
        }

    analytics, alerts, recommendations = compute_and_persist_analysis(
        db_path,
        dataset["id"],
        thresholds,
        start_month=start_month or None,
        end_month=end_month or None,
        persist=False,
    )
    return {
        "user": user,
        "dataset": dataset,
        "analytics": analytics,
        "alerts": alerts,
        "recommendations": recommendations,
        "start_month": start_month or "",
        "end_month": end_month or "",
    }
