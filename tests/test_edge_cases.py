import pytest
from services.analytics_engine import get_records_dataframe, run_full_analytics
from services.data_processor import inspect_csv, process_and_store_csv
from services.loss_detector import detect_losses


def test_empty_csv_rejected(tmp_path):
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("date,product_name,quantity,selling_price,unit_cost\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no rows"):
        inspect_csv(str(empty_csv))


def test_invalid_numerical_negative_and_bad_dates(tmp_path):
    csv_file = tmp_path / "edge_invalid.csv"
    csv_file.write_text(
        "date,product_name,quantity,selling_price,unit_cost,discount_pct,operating_expense\n"
        "2026-01-15,ValidItem,10,100,50,10,20\n"
        "not-a-date,BadDateItem,10,100,50,0,0\n"
        "2026-01-16,NegQty,-5,100,50,0,0\n"
        "2026-01-17,TextPrice,5,abc,50,0,0\n"
        "2026-01-18,OverDiscount,5,100,50,150,0\n",
        encoding="utf-8",
    )
    info = inspect_csv(str(csv_file))
    assert info["row_count"] == 5
    assert info["invalid_rows_count"] == 4
    assert info["valid_rows"] == 1


def test_zero_revenue_zero_expenses_and_no_sales_product(app, tmp_path):
    db_path = app.config["DATABASE_PATH"]
    csv_file = tmp_path / "zeros.csv"
    csv_file.write_text(
        "date,product_name,quantity,selling_price,unit_cost,operating_expense\n"
        "2026-01-10,NoSalesProd,0,500,300,0\n"
        "2026-01-11,FreeGiveaway,10,0,50,0\n",
        encoding="utf-8",
    )
    res = process_and_store_csv(db_path, str(csv_file), "zeros.csv")
    ds_id = res["dataset_id"]
    df = get_records_dataframe(db_path, ds_id)
    analytics = run_full_analytics(db_path, ds_id)
    alerts = detect_losses(analytics, df)

    k = analytics["kpis"]
    assert k["total_revenue"] == 0.0
    assert k["total_operating_expenses"] == 0.0
    assert k["profit_margin"] == 0.0  # Safe against ZeroDivisionError
    assert k["net_profit"] == -500.0
    assert k["total_loss"] == 500.0
    assert any(a["affected_target"] == "FreeGiveaway" for a in alerts)


def test_date_filtering_and_settings_update(client):
    # Date filter on dashboard
    resp = client.get("/?start_month=2026-03&end_month=2026-05")
    assert resp.status_code == 200
    assert b"2026-03" in resp.data

    # Update thresholds in settings
    post_resp = client.post(
        "/settings",
        data={
            "action": "thresholds",
            "low_margin_threshold": "15.0",
            "excess_discount_threshold": "18.0",
            "expense_spike_threshold": "15.0",
            "revenue_drop_threshold": "10.0",
        },
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    assert b"Loss detection thresholds updated" in post_resp.data
