import pandas as pd


def run_what_if_simulation(
    df: pd.DataFrame,
    price_change_pct: float = 0.0,
    cost_reduction_pct: float = 0.0,
    volume_change_pct: float = 0.0,
    opex_reduction_pct: float = 0.0,
    product_filter: str | None = None,
) -> dict:
    """
    Simulate hypothetical business changes without modifying database records.
    All results are clearly marked as hypothetical simulations.
    """
    if df.empty:
        return {
            "is_hypothetical": True,
            "has_data": False,
            "current": {},
            "simulated": {},
            "delta": {},
            "monthly_comparison": [],
        }

    work = df.copy()
    if product_filter and product_filter != "ALL":
        mask = work["product_name"] == product_filter
    else:
        mask = pd.Series(True, index=work.index)

    # Current baseline
    curr_rev = float(work["revenue"].sum())
    curr_cogs = float(work["cogs"].sum())
    curr_opex = float(work["operating_expense"].sum())
    curr_exp = curr_cogs + curr_opex
    curr_profit = curr_rev - curr_exp
    curr_margin = (curr_profit / curr_rev * 100.0) if curr_rev > 0 else 0.0

    # Simulated copies
    sim_qty = work["quantity"].copy()
    sim_price = work["selling_price"].copy()
    sim_cost = work["unit_cost"].copy()
    sim_opex = work["operating_expense"].copy()

    sim_price.loc[mask] = sim_price.loc[mask] * (1.0 + price_change_pct / 100.0)
    sim_cost.loc[mask] = sim_cost.loc[mask] * max(0.0, 1.0 - cost_reduction_pct / 100.0)
    sim_qty.loc[mask] = sim_qty.loc[mask] * max(0.0, 1.0 + volume_change_pct / 100.0)
    sim_opex.loc[mask] = sim_opex.loc[mask] * max(0.0, 1.0 - opex_reduction_pct / 100.0)

    work["sim_revenue"] = sim_qty * sim_price * (1.0 - work["discount_pct"] / 100.0)
    work["sim_cogs"] = sim_qty * sim_cost
    work["sim_opex"] = sim_opex
    work["sim_net_profit"] = work["sim_revenue"] - work["sim_cogs"] - work["sim_opex"]

    sim_rev_total = float(work["sim_revenue"].sum())
    sim_cogs_total = float(work["sim_cogs"].sum())
    sim_opex_total = float(work["sim_opex"].sum())
    sim_exp_total = sim_cogs_total + sim_opex_total
    sim_profit_total = sim_rev_total - sim_exp_total
    sim_margin_total = (sim_profit_total / sim_rev_total * 100.0) if sim_rev_total > 0 else 0.0

    # Monthly comparison
    monthly_cmp = []
    if not (work["year_month"] == "Unspecified").all():
        m = (
            work[work["year_month"] != "Unspecified"]
            .groupby("year_month", as_index=False)
            .agg(
                curr_rev=("revenue", "sum"),
                curr_profit=("net_profit", "sum"),
                sim_rev=("sim_revenue", "sum"),
                sim_profit=("sim_net_profit", "sum"),
            )
            .sort_values("year_month")
        )
        for _, r in m.iterrows():
            monthly_cmp.append(
                {
                    "year_month": str(r["year_month"]),
                    "current_revenue": round(float(r["curr_rev"]), 2),
                    "simulated_revenue": round(float(r["sim_rev"]), 2),
                    "current_profit": round(float(r["curr_profit"]), 2),
                    "simulated_profit": round(float(r["sim_profit"]), 2),
                }
            )

    return {
        "is_hypothetical": True,
        "disclaimer": "HYPOTHETICAL SIMULATION: Projected figures are estimates based on your parameters. Original database records remain unmodified.",
        "has_data": True,
        "product_filter": product_filter or "ALL",
        "parameters": {
            "price_change_pct": price_change_pct,
            "cost_reduction_pct": cost_reduction_pct,
            "volume_change_pct": volume_change_pct,
            "opex_reduction_pct": opex_reduction_pct,
        },
        "current": {
            "revenue": round(curr_rev, 2),
            "expenses": round(curr_exp, 2),
            "net_profit": round(curr_profit, 2),
            "profit_margin": round(curr_margin, 2),
        },
        "simulated": {
            "revenue": round(sim_rev_total, 2),
            "expenses": round(sim_exp_total, 2),
            "net_profit": round(sim_profit_total, 2),
            "profit_margin": round(sim_margin_total, 2),
        },
        "delta": {
            "revenue": round(sim_rev_total - curr_rev, 2),
            "expenses": round(sim_exp_total - curr_exp, 2),
            "net_profit": round(sim_profit_total - curr_profit, 2),
            "profit_margin": round(sim_margin_total - curr_margin, 2),
        },
        "monthly_comparison": monthly_cmp,
    }
