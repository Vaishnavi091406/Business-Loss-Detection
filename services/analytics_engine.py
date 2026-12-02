import json
import numpy as np
import pandas as pd

from database.db import get_connection


CALCULATION_ASSUMPTIONS = [
    "Revenue = Quantity × Selling Price × (1 - Discount% / 100). When Discount% is 0, Revenue = Quantity × Selling Price.",
    "Cost of Goods Sold (COGS) = Quantity × Unit Cost.",
    "Gross Profit = Revenue − COGS.",
    "Total Expenses = COGS + Operating Expenses (no double-counting).",
    "Net Profit = Gross Profit − Operating Expenses = Revenue − Total Expenses.",
    "Profit Margin (%) = (Net Profit / Revenue) × 100 (0.0% when Revenue is 0).",
    "Total Loss Amount = Sum of absolute values of negative Net Profit across loss-making records.",
]


def get_records_dataframe(
    db_path: str,
    dataset_id: int,
    start_month: str | None = None,
    end_month: str | None = None,
) -> pd.DataFrame:
    """Load business records for a dataset into a Pandas DataFrame."""
    conn = get_connection(db_path)
    try:
        query = "SELECT * FROM business_records WHERE dataset_id = ?"
        params: list = [dataset_id]
        if start_month:
            query += " AND (year_month = 'Unspecified' OR year_month >= ?)"
            params.append(start_month)
        if end_month:
            query += " AND (year_month = 'Unspecified' OR year_month <= ?)"
            params.append(end_month)
        query += " ORDER BY record_date ASC, id ASC"
        rows = conn.execute(query, params).fetchall()
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame([dict(r) for r in rows])
    finally:
        conn.close()


def _pct_change(prev: float, curr: float) -> float:
    if prev == 0:
        return 0.0 if curr == 0 else 100.0
    return round(((curr - prev) / abs(prev)) * 100.0, 2)


def run_full_analytics(
    db_path: str,
    dataset_id: int,
    thresholds: dict | None = None,
    start_month: str | None = None,
    end_month: str | None = None,
) -> dict:
    """Compute financial KPIs, monthly trends, product performance, expense analysis, and root causes."""
    cfg = thresholds or {}
    low_margin_thresh = float(cfg.get("low_margin_threshold", 12.0))
    expense_spike_thresh = float(cfg.get("expense_spike_threshold", 20.0))
    revenue_drop_thresh = float(cfg.get("revenue_drop_threshold", 10.0))

    df = get_records_dataframe(db_path, dataset_id, start_month, end_month)
    if df.empty:
        return {
            "has_data": False,
            "kpis": {
                "total_revenue": 0.0,
                "total_cogs": 0.0,
                "total_operating_expenses": 0.0,
                "total_expenses": 0.0,
                "gross_profit": 0.0,
                "net_profit": 0.0,
                "profit_margin": 0.0,
                "total_loss": 0.0,
                "total_units_sold": 0.0,
                "avg_transaction_value": 0.0,
                "health_score": 0.0,
                "health_label": "No Data",
                "revenue_growth_pct": 0.0,
                "expense_growth_pct": 0.0,
                "profit_growth_pct": 0.0,
            },
            "monthly": [],
            "products": [],
            "product_classification_counts": {},
            "expenses": {
                "total_cogs": 0.0,
                "total_operating_expenses": 0.0,
                "total_expenses": 0.0,
                "by_category": [],
                "unusual_increases": [],
                "loss_contribution": {},
            },
            "root_causes": [],
            "assumptions": CALCULATION_ASSUMPTIONS,
            "available_months": [],
        }

    # Ensure numeric types
    num_cols = [
        "quantity", "selling_price", "unit_cost", "discount_pct",
        "operating_expense", "revenue", "cogs", "gross_profit", "net_profit",
    ]
    for col in num_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    total_revenue = float(np.round(df["revenue"].sum(), 2))
    total_cogs = float(np.round(df["cogs"].sum(), 2))
    total_opex = float(np.round(df["operating_expense"].sum(), 2))
    total_expenses = float(np.round(total_cogs + total_opex, 2))
    gross_profit = float(np.round(total_revenue - total_cogs, 2))
    net_profit = float(np.round(gross_profit - total_opex, 2))
    profit_margin = float(np.round((net_profit / total_revenue) * 100.0, 2)) if total_revenue > 0 else 0.0

    neg_profits = df.loc[df["net_profit"] < 0, "net_profit"]
    total_loss = float(np.round(np.abs(neg_profits.sum()), 2)) if not neg_profits.empty else 0.0

    total_units_sold = float(np.round(df["quantity"].sum(), 2))
    avg_transaction_value = float(np.round(df["revenue"].mean(), 2)) if len(df) > 0 else 0.0

    # Monthly aggregation
    has_dates = not (df["year_month"] == "Unspecified").all()
    monthly_list = []
    available_months = []
    rev_growth = 0.0
    exp_growth = 0.0
    prof_growth = 0.0

    if has_dates:
        dated_df = df[df["year_month"] != "Unspecified"].copy()
        available_months = sorted(dated_df["year_month"].unique().tolist())
        m_grp = (
            dated_df.groupby("year_month", as_index=False)
            .agg(
                revenue=("revenue", "sum"),
                cogs=("cogs", "sum"),
                operating_expense=("operating_expense", "sum"),
                gross_profit=("gross_profit", "sum"),
                net_profit=("net_profit", "sum"),
                units_sold=("quantity", "sum"),
            )
            .sort_values("year_month")
        )
        m_grp["total_expenses"] = m_grp["cogs"] + m_grp["operating_expense"]
        # Loss per month = sum of absolute negative record profits in that month
        loss_by_month = (
            dated_df[dated_df["net_profit"] < 0]
            .groupby("year_month")["net_profit"]
            .apply(lambda s: float(np.abs(s.sum())))
            .to_dict()
        )

        for _, row in m_grp.iterrows():
            ym = str(row["year_month"])
            rev = round(float(row["revenue"]), 2)
            np_val = round(float(row["net_profit"]), 2)
            margin = round((np_val / rev) * 100.0, 2) if rev > 0 else 0.0
            monthly_list.append(
                {
                    "year_month": ym,
                    "revenue": rev,
                    "cogs": round(float(row["cogs"]), 2),
                    "operating_expense": round(float(row["operating_expense"]), 2),
                    "total_expenses": round(float(row["total_expenses"]), 2),
                    "gross_profit": round(float(row["gross_profit"]), 2),
                    "net_profit": np_val,
                    "profit_margin": margin,
                    "units_sold": round(float(row["units_sold"]), 2),
                    "loss_amount": round(loss_by_month.get(ym, 0.0), 2),
                }
            )

        if len(monthly_list) >= 2:
            prev_m, curr_m = monthly_list[-2], monthly_list[-1]
            rev_growth = _pct_change(prev_m["revenue"], curr_m["revenue"])
            exp_growth = _pct_change(prev_m["total_expenses"], curr_m["total_expenses"])
            prof_growth = _pct_change(prev_m["net_profit"], curr_m["net_profit"])

    # Product performance aggregation
    products_list = []
    classification_counts = {"Profitable": 0, "Low Margin": 0, "Loss-Making": 0, "Declining": 0}

    p_grp = (
        df.groupby("product_name", as_index=False)
        .agg(
            category=("category", "first"),
            units_sold=("quantity", "sum"),
            revenue=("revenue", "sum"),
            cogs=("cogs", "sum"),
            operating_expense=("operating_expense", "sum"),
            gross_profit=("gross_profit", "sum"),
            net_profit=("net_profit", "sum"),
            avg_selling_price=("selling_price", "mean"),
            avg_unit_cost=("unit_cost", "mean"),
            avg_discount_pct=("discount_pct", "mean"),
        )
    )

    for _, row in p_grp.iterrows():
        pname = str(row["product_name"])
        rev = round(float(row["revenue"]), 2)
        cogs_v = round(float(row["cogs"]), 2)
        opex_v = round(float(row["operating_expense"]), 2)
        total_cost = round(cogs_v + opex_v, 2)
        np_val = round(float(row["net_profit"]), 2)
        margin = round((np_val / rev) * 100.0, 2) if rev > 0 else 0.0

        # Product monthly trend if dates exist
        rev_trend_pct = 0.0
        profit_trend_pct = 0.0
        is_declining = False
        if has_dates:
            pdf = df[(df["product_name"] == pname) & (df["year_month"] != "Unspecified")]
            pm = pdf.groupby("year_month", as_index=False).agg(
                revenue=("revenue", "sum"), net_profit=("net_profit", "sum")
            ).sort_values("year_month")
            if len(pm) >= 2:
                first_rev = float(pm.iloc[0]["revenue"])
                last_rev = float(pm.iloc[-1]["revenue"])
                first_prof = float(pm.iloc[0]["net_profit"])
                last_prof = float(pm.iloc[-1]["net_profit"])
                rev_trend_pct = _pct_change(first_rev, last_rev)
                profit_trend_pct = _pct_change(first_prof, last_prof)
                if rev_trend_pct <= -revenue_drop_thresh or (first_prof > 0 and last_prof < first_prof * 0.7):
                    is_declining = True

        if np_val < 0:
            classification = "Loss-Making"
        elif is_declining:
            classification = "Declining"
        elif margin < low_margin_thresh:
            classification = "Low Margin"
        else:
            classification = "Profitable"

        classification_counts[classification] = classification_counts.get(classification, 0) + 1

        products_list.append(
            {
                "product_name": pname,
                "category": str(row["category"]),
                "units_sold": round(float(row["units_sold"]), 2),
                "revenue": rev,
                "cogs": cogs_v,
                "operating_expense": opex_v,
                "total_cost": total_cost,
                "gross_profit": round(float(row["gross_profit"]), 2),
                "net_profit": np_val,
                "profit_margin": margin,
                "avg_selling_price": round(float(row["avg_selling_price"]), 2),
                "avg_unit_cost": round(float(row["avg_unit_cost"]), 2),
                "avg_discount_pct": round(float(row["avg_discount_pct"]), 2),
                "rev_trend_pct": rev_trend_pct,
                "profit_trend_pct": profit_trend_pct,
                "classification": classification,
            }
        )

    products_list.sort(key=lambda x: x["net_profit"], reverse=True)

    # Expense analysis
    exp_by_cat = []
    if total_opex > 0:
        cat_grp = (
            df.groupby("expense_category", as_index=False)["operating_expense"]
            .sum()
            .sort_values("operating_expense", ascending=False)
        )
        for _, r in cat_grp.iterrows():
            amt = round(float(r["operating_expense"]), 2)
            exp_by_cat.append(
                {
                    "category": str(r["expense_category"]),
                    "amount": amt,
                    "share_pct": round((amt / total_opex) * 100.0, 2),
                }
            )

    unusual_increases = []
    if len(monthly_list) >= 2:
        for i in range(1, len(monthly_list)):
            prev_m = monthly_list[i - 1]
            curr_m = monthly_list[i]
            opex_chg = _pct_change(prev_m["operating_expense"], curr_m["operating_expense"])
            if opex_chg >= expense_spike_thresh and curr_m["operating_expense"] > prev_m["operating_expense"]:
                unusual_increases.append(
                    {
                        "year_month": curr_m["year_month"],
                        "previous_month": prev_m["year_month"],
                        "previous_opex": prev_m["operating_expense"],
                        "current_opex": curr_m["operating_expense"],
                        "increase_amount": round(curr_m["operating_expense"] - prev_m["operating_expense"], 2),
                        "increase_pct": opex_chg,
                    }
                )

    loss_df = df[df["net_profit"] < 0]
    loss_opex = round(float(loss_df["operating_expense"].sum()), 2) if not loss_df.empty else 0.0
    loss_cogs = round(float(loss_df["cogs"].sum()), 2) if not loss_df.empty else 0.0

    # Health score (0 - 100)
    num_products = max(len(products_list), 1)
    profitable_ratio = classification_counts["Profitable"] / num_products
    loss_ratio = min(total_loss / total_revenue, 1.0) if total_revenue > 0 else 1.0
    margin_score = max(0.0, min(40.0, (profit_margin / 30.0) * 40.0))
    product_score = profitable_ratio * 35.0
    loss_penalty_score = max(0.0, (1.0 - loss_ratio * 3.0) * 25.0)
    health_score = round(min(100.0, max(0.0, margin_score + product_score + loss_penalty_score)), 1)
    if health_score >= 70:
        health_label = "Healthy"
    elif health_score >= 45:
        health_label = "Moderate Risk"
    else:
        health_label = "Critical Risk"

    # Root Cause Analysis (Calculated Findings vs Possible Explanations)
    root_causes = _build_root_causes(products_list, monthly_list, unusual_increases, low_margin_thresh)

    return {
        "has_data": True,
        "kpis": {
            "total_revenue": total_revenue,
            "total_cogs": total_cogs,
            "total_operating_expenses": total_opex,
            "total_expenses": total_expenses,
            "gross_profit": gross_profit,
            "net_profit": net_profit,
            "profit_margin": profit_margin,
            "total_loss": total_loss,
            "total_units_sold": total_units_sold,
            "avg_transaction_value": avg_transaction_value,
            "health_score": health_score,
            "health_label": health_label,
            "revenue_growth_pct": rev_growth,
            "expense_growth_pct": exp_growth,
            "profit_growth_pct": prof_growth,
        },
        "monthly": monthly_list,
        "products": products_list,
        "product_classification_counts": classification_counts,
        "expenses": {
            "total_cogs": total_cogs,
            "total_operating_expenses": total_opex,
            "total_expenses": total_expenses,
            "by_category": exp_by_cat,
            "unusual_increases": unusual_increases,
            "loss_contribution": {
                "loss_records_count": int(len(loss_df)),
                "loss_operating_expenses": loss_opex,
                "loss_cogs": loss_cogs,
                "share_of_total_opex_pct": round((loss_opex / total_opex) * 100.0, 2) if total_opex > 0 else 0.0,
            },
        },
        "root_causes": root_causes,
        "assumptions": CALCULATION_ASSUMPTIONS,
        "available_months": available_months,
    }


def _build_root_causes(
    products: list[dict],
    monthly: list[dict],
    unusual_increases: list[dict],
    low_margin_thresh: float,
) -> list[dict]:
    """Distinguish calculated findings from possible contributing explanations."""
    causes = []

    for p in products:
        if p["net_profit"] < 0 or p["profit_margin"] < low_margin_thresh or p["classification"] == "Declining":
            factors = []
            cost_ratio = round((p["cogs"] / p["revenue"]) * 100.0, 1) if p["revenue"] > 0 else 100.0
            if cost_ratio >= 75.0:
                factors.append("High product procurement/COGS relative to selling price")
            if p["avg_discount_pct"] >= 15.0:
                factors.append(f"Excessive average discounting ({p['avg_discount_pct']}%) eroding realized revenue")
            if p["rev_trend_pct"] <= -10.0:
                factors.append(f"Declining sales volume/revenue ({p['rev_trend_pct']}% over observed period)")
            if p["operating_expense"] > p["gross_profit"] and p["gross_profit"] >= 0:
                factors.append("Allocated operating expenses exceed gross profit")
            if not factors:
                factors.append("Thin pricing spread between selling price and total unit cost")

            causes.append(
                {
                    "target": p["product_name"],
                    "classification": p["classification"],
                    "calculated_finding": (
                        f"Net Profit: {p['net_profit']:,.2f}, Margin: {p['profit_margin']}%, "
                        f"COGS/Revenue: {cost_ratio}%, Avg Discount: {p['avg_discount_pct']}%"
                    ),
                    "possible_explanations": factors,
                }
            )

    if unusual_increases:
        latest_spike = unusual_increases[-1]
        causes.append(
            {
                "target": f"Operating Expenses ({latest_spike['year_month']})",
                "classification": "Expense Spike",
                "calculated_finding": (
                    f"Operating expenses rose from {latest_spike['previous_opex']:,.2f} to "
                    f"{latest_spike['current_opex']:,.2f} (+{latest_spike['increase_pct']}%)."
                ),
                "possible_explanations": [
                    "Unplanned marketing spend, logistics cost inflation, or seasonal overhead expansion",
                    "Reduced cost control efficiency compared to prior period",
                ],
            }
        )

    return causes
