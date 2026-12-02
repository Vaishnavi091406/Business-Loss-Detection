from services.analytics_engine import get_records_dataframe, run_full_analytics
from services.data_processor import process_and_store_csv
from services.decision_support import generate_recommendations
from services.loss_detector import detect_losses
from services.report_service import export_report_csv, export_report_pdf, generate_report
from services.simulator import run_what_if_simulation


def test_loss_detection_rules_and_recommendations(app, tmp_path):
    db_path = app.config["DATABASE_PATH"]
    csv_file = tmp_path / "rules.csv"
    csv_file.write_text(
        "date,product_name,category,quantity,selling_price,unit_cost,discount_pct,operating_expense,expense_category\n"
        "2026-01-10,Loser,Tech,10,100,120,25,100,Marketing\n"
        "2026-02-10,Loser,Tech,5,100,120,25,200,Marketing\n"
        "2026-01-10,ThinMargin,Tech,20,100,88,0,50,Operations\n"
        "2026-02-10,ThinMargin,Tech,20,100,88,0,50,Operations\n",
        encoding="utf-8",
    )
    res = process_and_store_csv(db_path, str(csv_file), "rules.csv")
    ds_id = res["dataset_id"]
    df = get_records_dataframe(db_path, ds_id)
    analytics = run_full_analytics(db_path, ds_id)
    alerts = detect_losses(analytics, df)

    rule_codes = {a["rule_code"] for a in alerts}
    assert "NEGATIVE_PRODUCT_PROFIT" in rule_codes
    assert "LOW_PROFIT_MARGIN" in rule_codes
    assert "EXCESSIVE_DISCOUNTING" in rule_codes
    assert "INCREASING_EXPENSES" in rule_codes
    assert "DECLINING_REVENUE" in rule_codes

    recs = generate_recommendations(analytics, alerts)
    assert len(recs) > 0
    assert all(r["problem"] and r["suggested_action"] and r["reason"] for r in recs)


def test_what_if_simulator_non_mutating(app):
    db_path = app.config["DATABASE_PATH"]
    df_before = get_records_dataframe(db_path, 1)
    sim = run_what_if_simulation(
        df_before,
        price_change_pct=10.0,
        cost_reduction_pct=10.0,
        volume_change_pct=5.0,
        opex_reduction_pct=10.0,
    )
    assert sim["is_hypothetical"] is True
    assert sim["simulated"]["net_profit"] > sim["current"]["net_profit"]

    df_after = get_records_dataframe(db_path, 1)
    assert df_before.equals(df_after)


def test_report_generation_and_exports(app):
    db_path = app.config["DATABASE_PATH"]
    df = get_records_dataframe(db_path, 1)
    analytics = run_full_analytics(db_path, 1)
    alerts = detect_losses(analytics, df)
    recs = generate_recommendations(analytics, alerts)

    for rtype in ["performance", "products", "losses", "expenses", "recommendations"]:
        rep = generate_report(rtype, analytics, alerts, recs)
        assert len(rep["columns"]) >= 3
        assert len(rep["rows"]) > 0
        csv_bytes = export_report_csv(rep)
        assert len(csv_bytes) > 50
        pdf_bytes = export_report_pdf(rep)
        assert pdf_bytes.startswith(b"%PDF")
