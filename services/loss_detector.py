import json
import pandas as pd


def _severity_rank(sev: str) -> int:
    return {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}.get(sev, 4)


def detect_losses(
    analytics: dict,
    df: pd.DataFrame,
    thresholds: dict | None = None,
    currency: str = "₹",
) -> list[dict]:
    """
    Execute genuine data-driven loss detection rules.
    Rules only execute when the necessary data exists.
    Never generates random alerts.
    """
    if not analytics.get("has_data") or df.empty:
        return []

    cfg = thresholds or {}
    low_margin_thresh = float(cfg.get("low_margin_threshold", 12.0))
    excess_discount_thresh = float(cfg.get("excess_discount_threshold", 20.0))
    expense_spike_thresh = float(cfg.get("expense_spike_threshold", 20.0))
    revenue_drop_thresh = float(cfg.get("revenue_drop_threshold", 10.0))

    alerts: list[dict] = []
    products = analytics.get("products", [])
    monthly = analytics.get("monthly", [])
    kpis = analytics.get("kpis", {})
    total_revenue = float(kpis.get("total_revenue", 0.0))
    has_dates = len(monthly) >= 2 and not (df["year_month"] == "Unspecified").all()
    has_discounts = "discount_pct" in df.columns and (df["discount_pct"] > 0).any()
    has_opex = "operating_expense" in df.columns and (df["operating_expense"] > 0).any()

    # Rule 1: Negative Product Profit
    for p in products:
        if p["net_profit"] < 0:
            loss_amt = round(abs(p["net_profit"]), 2)
            sev = "Critical" if (total_revenue > 0 and loss_amt / total_revenue >= 0.05) or loss_amt >= 15000 else "High"
            causes = []
            if p["cogs"] > p["revenue"]:
                causes.append("COGS exceeds realized revenue (unit cost too high or selling price too low)")
            if p["avg_discount_pct"] >= 15.0:
                causes.append(f"Average discount of {p['avg_discount_pct']}% is compressing revenue")
            if p["operating_expense"] > 0:
                causes.append(f"Operating expenses ({p['operating_expense']:,.2f}) outweigh gross profit ({p['gross_profit']:,.2f})")

            alerts.append(
                {
                    "rule_code": "NEGATIVE_PRODUCT_PROFIT",
                    "problem": f"{p['product_name']} - Negative Profit",
                    "affected_target": p["product_name"],
                    "supporting_figures": (
                        f"Revenue: {currency}{p['revenue']:,.2f} | Total Cost: {currency}{p['total_cost']:,.2f} | "
                        f"Net Profit: {currency}{p['net_profit']:,.2f} ({p['profit_margin']}%)"
                    ),
                    "financial_impact": loss_amt,
                    "severity": sev,
                    "explanation": (
                        f"Product '{p['product_name']}' generated a net loss of {currency}{loss_amt:,.2f} "
                        f"across {p['units_sold']:g} units sold, resulting in a {p['profit_margin']}% profit margin."
                    ),
                    "recommended_action": (
                        f"Review selling price and supplier unit cost for {p['product_name']}, "
                        f"and cap discounts below {min(10.0, excess_discount_thresh)}%."
                    ),
                    "root_causes": causes,
                }
            )

    # Rule 2: Low Profit Margin (non-negative but below threshold)
    for p in products:
        if 0 <= p["profit_margin"] < low_margin_thresh:
            target_profit = (p["revenue"] * (low_margin_thresh / 100.0))
            gap = round(max(0.0, target_profit - p["net_profit"]), 2)
            sev = "High" if p["profit_margin"] < 5.0 else "Medium"
            alerts.append(
                {
                    "rule_code": "LOW_PROFIT_MARGIN",
                    "problem": f"{p['product_name']} - Low Margin",
                    "affected_target": p["product_name"],
                    "supporting_figures": (
                        f"Margin: {p['profit_margin']}% (Threshold: {low_margin_thresh}%) | "
                        f"Net Profit: {p['net_profit']:,.2f} on Revenue {p['revenue']:,.2f}"
                    ),
                    "financial_impact": gap,
                    "severity": sev,
                    "explanation": (
                        f"'{p['product_name']}' operates at a {p['profit_margin']}% net margin, "
                        f"which is below your {low_margin_thresh}% target threshold."
                    ),
                    "recommended_action": (
                        f"Negotiate lower procurement costs or increase selling price for {p['product_name']} "
                        f"to recover ~{gap:,.2f} in margin."
                    ),
                    "root_causes": [
                        f"COGS consumes {round((p['cogs']/p['revenue'])*100, 1) if p['revenue'] > 0 else 0}% of revenue",
                        f"Average discount applied: {p['avg_discount_pct']}%",
                    ],
                }
            )

    # Rule 3: Declining Revenue (requires >= 2 months)
    if has_dates:
        for p in products:
            if p["rev_trend_pct"] <= -revenue_drop_thresh:
                pdf = df[(df["product_name"] == p["product_name"]) & (df["year_month"] != "Unspecified")]
                pm = pdf.groupby("year_month")["revenue"].sum().sort_index()
                if len(pm) >= 2:
                    rev_drop_amt = round(max(0.0, float(pm.iloc[0]) - float(pm.iloc[-1])), 2)
                    sev = "High" if p["rev_trend_pct"] <= -25.0 else "Medium"
                    alerts.append(
                        {
                            "rule_code": "DECLINING_REVENUE",
                            "problem": f"{p['product_name']} - Declining Revenue",
                            "affected_target": p["product_name"],
                            "supporting_figures": (
                                f"Revenue Change: {p['rev_trend_pct']}% | "
                                f"First Month: {float(pm.iloc[0]):,.2f} -> Latest Month: {float(pm.iloc[-1]):,.2f}"
                            ),
                            "financial_impact": rev_drop_amt,
                            "severity": sev,
                            "explanation": (
                                f"Monthly revenue for '{p['product_name']}' declined by {abs(p['rev_trend_pct'])}% "
                                f"between {pm.index[0]} and {pm.index[-1]}."
                            ),
                            "recommended_action": (
                                f"Investigate customer demand, stock availability, and competitor pricing for {p['product_name']}."
                            ),
                            "root_causes": [
                                "Decreasing unit sales volume over recent months",
                                "Possible price erosion or demand shift",
                            ],
                        }
                    )

    # Rule 4: Increasing Expenses (requires >= 2 months and operating expenses)
    if has_dates and has_opex:
        for spike in analytics.get("expenses", {}).get("unusual_increases", []):
            sev = "High" if spike["increase_pct"] >= expense_spike_thresh * 1.5 else "Medium"
            alerts.append(
                {
                    "rule_code": "INCREASING_EXPENSES",
                    "problem": f"Expense Spike in {spike['year_month']}",
                    "affected_target": f"Operating Expenses ({spike['year_month']})",
                    "supporting_figures": (
                        f"{spike['previous_month']}: {spike['previous_opex']:,.2f} -> "
                        f"{spike['year_month']}: {spike['current_opex']:,.2f} (+{spike['increase_pct']}%)"
                    ),
                    "financial_impact": spike["increase_amount"],
                    "severity": sev,
                    "explanation": (
                        f"Operating expenses jumped by {spike['increase_pct']}% (+{spike['increase_amount']:,.2f}) "
                        f"in {spike['year_month']} compared to {spike['previous_month']}, exceeding the {expense_spike_thresh}% threshold."
                    ),
                    "recommended_action": (
                        "Audit Marketing, Logistics, and Operations expenditures in "
                        f"{spike['year_month']} to eliminate non-essential cost growth."
                    ),
                    "root_causes": [
                        "Month-over-month operating overhead expansion outpacing revenue growth",
                    ],
                }
            )

    # Rule 5: Excessive Discounting (requires discount_pct data)
    if has_discounts:
        for p in products:
            if p["avg_discount_pct"] >= excess_discount_thresh:
                pdf = df[df["product_name"] == p["product_name"]]
                gross_before_disc = float((pdf["quantity"] * pdf["selling_price"]).sum())
                discount_lost = round(max(0.0, gross_before_disc - p["revenue"]), 2)
                sev = "High" if p["net_profit"] < 0 or p["profit_margin"] < low_margin_thresh else "Medium"
                alerts.append(
                    {
                        "rule_code": "EXCESSIVE_DISCOUNTING",
                        "problem": f"{p['product_name']} - Excessive Discounting",
                        "affected_target": p["product_name"],
                        "supporting_figures": (
                            f"Avg Discount: {p['avg_discount_pct']}% (Threshold: {excess_discount_thresh}%) | "
                            f"Discount Revenue Eroded: {discount_lost:,.2f}"
                        ),
                        "financial_impact": discount_lost,
                        "severity": sev,
                        "explanation": (
                            f"'{p['product_name']}' carries an average discount of {p['avg_discount_pct']}%, "
                            f"reducing realized revenue by {discount_lost:,.2f}."
                        ),
                        "recommended_action": (
                            f"Reduce promotional discounts on {p['product_name']} or bundle with high-margin accessories."
                        ),
                        "root_causes": [
                            "Heavy discounting directly reduces net selling price without lowering COGS",
                        ],
                    }
                )

    # Rule 6: Declining Product Profitability (requires >= 2 months)
    if has_dates:
        for p in products:
            pdf = df[(df["product_name"] == p["product_name"]) & (df["year_month"] != "Unspecified")]
            pm = pdf.groupby("year_month")["net_profit"].sum().sort_index()
            if len(pm) >= 2:
                first_p = float(pm.iloc[0])
                last_p = float(pm.iloc[-1])
                if (first_p > 0 and last_p < 0) or (first_p > 0 and last_p < first_p * 0.65):
                    drop_amt = round(max(0.0, first_p - last_p), 2)
                    sev = "Critical" if last_p < 0 else "High"
                    alerts.append(
                        {
                            "rule_code": "DECLINING_PROFITABILITY",
                            "problem": f"{p['product_name']} - Declining Profitability",
                            "affected_target": p["product_name"],
                            "supporting_figures": (
                                f"{pm.index[0]} Profit: {first_p:,.2f} -> {pm.index[-1]} Profit: {last_p:,.2f} "
                                f"({p['profit_trend_pct']}%)"
                            ),
                            "financial_impact": drop_amt,
                            "severity": sev,
                            "explanation": (
                                f"Monthly net profit for '{p['product_name']}' deteriorated from {first_p:,.2f} "
                                f"to {last_p:,.2f} over the observed period."
                            ),
                            "recommended_action": (
                                f"Inspect rising unit costs, discount creep, and expense allocation on {p['product_name']}."
                            ),
                            "root_causes": [
                                "Profitability erosion across consecutive months",
                            ],
                        }
                    )

    # Rule 7: Overall Business Low/Negative Net Margin
    overall_margin = float(kpis.get("profit_margin", 0.0))
    if overall_margin < low_margin_thresh:
        sev = "Critical" if overall_margin < 0 else ("High" if overall_margin < 5.0 else "Medium")
        impact = abs(float(kpis.get("net_profit", 0.0))) if overall_margin < 0 else round(
            max(0.0, total_revenue * (low_margin_thresh / 100.0) - float(kpis.get("net_profit", 0.0))), 2
        )
        alerts.append(
            {
                "rule_code": "LOW_OVERALL_MARGIN",
                "problem": "Overall Business Margin Below Target",
                "affected_target": "Entire Business",
                "supporting_figures": f"Net Margin: {overall_margin}% (Target: {low_margin_thresh}%)",
                "financial_impact": impact,
                "severity": sev,
                "explanation": f"Overall business net profit margin is {overall_margin}%, below the {low_margin_thresh}% benchmark.",
                "recommended_action": "Prioritize cost reduction and repricing on loss-making and low-margin SKUs.",
                "root_causes": ["Combined drag from loss-making products and operating overhead"],
            }
        )

    alerts.sort(key=lambda a: (_severity_rank(a["severity"]), -a["financial_impact"]))
    return alerts
