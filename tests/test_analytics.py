from services.analytics_engine import run_full_analytics
from services.data_processor import process_and_store_csv


def test_financial_calculations_and_expense_analysis(app, tmp_path):
    db_path = app.config["DATABASE_PATH"]
    csv_file = tmp_path / "calc.csv"
    csv_file.write_text(
        "date,product_name,category,quantity,selling_price,unit_cost,discount_pct,operating_expense,expense_category\n"
        "2026-01-10,Alpha,Cat1,10,100,60,0,100,Operations\n"
        "2026-02-10,Beta,Cat1,10,50,70,0,200,Marketing\n",
        encoding="utf-8",
    )
    res = process_and_store_csv(db_path, str(csv_file), "calc.csv")
    analytics = run_full_analytics(db_path, res["dataset_id"])
    k = analytics["kpis"]

    # Alpha: Rev = 1000, COGS = 600, OpEx = 100, Gross = 400, Net = 300
    # Beta: Rev = 500, COGS = 700, OpEx = 200, Gross = -200, Net = -400
    assert k["total_revenue"] == 1500.0
    assert k["total_cogs"] == 1300.0
    assert k["total_operating_expenses"] == 300.0
    assert k["total_expenses"] == 1600.0  # No double counting
    assert k["gross_profit"] == 200.0
    assert k["net_profit"] == -100.0
    assert k["profit_margin"] == round((-100.0 / 1500.0) * 100.0, 2)
    assert k["total_loss"] == 400.0

    # Expense spike from Jan (100) to Feb (200) = +100%
    spikes = analytics["expenses"]["unusual_increases"]
    assert len(spikes) == 1
    assert spikes[0]["year_month"] == "2026-02"
    assert spikes[0]["increase_pct"] == 100.0
