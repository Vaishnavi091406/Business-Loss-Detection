def generate_recommendations(analytics: dict, alerts: list[dict]) -> list[dict]:
    """
    Generate explainable, prioritized business recommendations dynamically
    from analytical results and detected loss alerts.
    """
    if not analytics.get("has_data"):
        return []

    recs: list[dict] = []
    seen_keys: set[str] = set()
    products = analytics.get("products", [])
    expenses = analytics.get("expenses", {})
    kpis = analytics.get("kpis", {})

    # 1. Address Loss-Making Products
    for p in products:
        if p["net_profit"] < 0:
            key = f"neg_{p['product_name']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            loss_amt = round(abs(p["net_profit"]), 2)
            cost_ratio = round((p["cogs"] / p["revenue"]) * 100.0, 1) if p["revenue"] > 0 else 100.0
            if cost_ratio >= 78.0:
                action = (
                    f"Renegotiate supplier procurement cost for {p['product_name']} by at least 10-15% "
                    f"and review minimum selling price."
                )
            else:
                action = (
                    f"Increase selling price of {p['product_name']} or cap discounts and marketing spend "
                    f"to restore positive unit economics."
                )
            recs.append(
                {
                    "problem": f"Net loss on {p['product_name']}",
                    "supporting_data": (
                        f"Net Profit: {p['net_profit']:,.2f}, Revenue: {p['revenue']:,.2f}, "
                        f"COGS: {p['cogs']:,.2f} ({cost_ratio}% of revenue)"
                    ),
                    "financial_impact": loss_amt,
                    "suggested_action": action,
                    "priority": "Critical" if loss_amt >= 15000 else "High",
                    "expected_benefit": f"Eliminating this loss recovers up to {loss_amt:,.2f} in net profit.",
                    "reason": (
                        f"{p['product_name']} currently loses money on every period due to high cost/expense "
                        f"relative to realized selling price."
                    ),
                }
            )

    # 2. Address Low-Margin & Excessive-Discount Products
    for p in products:
        if 0 <= p["net_profit"] and p["avg_discount_pct"] >= 18.0:
            key = f"disc_{p['product_name']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            recs.append(
                {
                    "problem": f"Excessive discounting on {p['product_name']}",
                    "supporting_data": (
                        f"Average Discount: {p['avg_discount_pct']}%, Profit Margin: {p['profit_margin']}%"
                    ),
                    "financial_impact": round(p["revenue"] * 0.08, 2),
                    "suggested_action": (
                        f"Cap promotional discounts on {p['product_name']} to <= 10% and replace flat price cuts "
                        f"with value bundles."
                    ),
                    "priority": "High",
                    "expected_benefit": f"Could lift {p['product_name']} net margin by 5-8 percentage points.",
                    "reason": "High discount rates erode top-line revenue while unit COGS remains fixed.",
                }
            )
        elif 0 <= p["profit_margin"] < 12.0 and p["net_profit"] >= 0:
            key = f"lowm_{p['product_name']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            recs.append(
                {
                    "problem": f"Thin profit margin on {p['product_name']}",
                    "supporting_data": f"Profit Margin: {p['profit_margin']}%, Net Profit: {p['net_profit']:,.2f}",
                    "financial_impact": round(max(0.0, p["revenue"] * 0.12 - p["net_profit"]), 2),
                    "suggested_action": (
                        f"Review supplier pricing and procurement costs for {p['product_name']}, "
                        f"or test a 5% price adjustment."
                    ),
                    "priority": "Medium",
                    "expected_benefit": "Improves resilience against cost fluctuations and raises net margin above 12%.",
                    "reason": "Margins below 12% leave minimal buffer for operating expense increases.",
                }
            )

    # 3. Address Declining Revenue Products
    for p in products:
        if p["rev_trend_pct"] <= -10.0:
            key = f"decl_{p['product_name']}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            recs.append(
                {
                    "problem": f"Declining sales revenue for {p['product_name']}",
                    "supporting_data": f"Revenue trend: {p['rev_trend_pct']}%, Units sold: {p['units_sold']:g}",
                    "financial_impact": round(p["revenue"] * 0.15, 2),
                    "suggested_action": (
                        f"Investigate sales performance and customer demand for {p['product_name']}; "
                        f"check stock-outs or competitor pricing."
                    ),
                    "priority": "High" if p["rev_trend_pct"] <= -25.0 else "Medium",
                    "expected_benefit": "Stabilizes recurring monthly revenue and prevents inventory obsolescence.",
                    "reason": "Sustained downward revenue trends indicate weakening demand or lost market share.",
                }
            )

    # 4. Address Increasing Operating Expenses
    unusual = expenses.get("unusual_increases", [])
    if unusual:
        latest = unusual[-1]
        by_cat = expenses.get("by_category", [])
        top_cat = by_cat[0]["category"] if by_cat else "Operating"
        recs.append(
            {
                "problem": f"Unusual operating expense increase in {latest['year_month']}",
                "supporting_data": (
                    f"Operating expenses rose +{latest['increase_pct']}% "
                    f"(+{latest['increase_amount']:,.2f}); largest category is {top_cat}."
                ),
                "financial_impact": latest["increase_amount"],
                "suggested_action": (
                    f"Audit {top_cat} and recent overhead commitments to trim unnecessary spending by 10-15%."
                ),
                "priority": "High",
                "expected_benefit": f"Potential monthly savings of {round(latest['increase_amount'] * 0.5, 2):,.2f}.",
                "reason": "Operating expenses grew significantly faster than revenue in recent periods.",
            }
        )

    # 5. Growth Opportunity on Top Performing Products
    profitable_prods = [p for p in products if p["classification"] == "Profitable"]
    if profitable_prods:
        top_p = profitable_prods[0]
        recs.append(
            {
                "problem": f"Scale high-margin winner ({top_p['product_name']})",
                "supporting_data": (
                    f"Net Profit: {top_p['net_profit']:,.2f}, Margin: {top_p['profit_margin']}%, "
                    f"Category: {top_p['category']}"
                ),
                "financial_impact": round(top_p["net_profit"] * 0.15, 2),
                "suggested_action": (
                    f"Reallocate marketing budget from loss-making items toward {top_p['product_name']} "
                    f"and the {top_p['category']} category."
                ),
                "priority": "Low",
                "expected_benefit": f"15% volume growth could add {round(top_p['net_profit'] * 0.15, 2):,.2f} in net profit.",
                "reason": "High-margin products deliver the strongest return on marketing and inventory capital.",
            }
        )

    priority_order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    recs.sort(key=lambda r: (priority_order.get(r["priority"], 4), -r["financial_impact"]))
    return recs
