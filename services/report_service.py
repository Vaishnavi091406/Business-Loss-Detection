import csv
import io
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


REPORT_TYPES = {
    "performance": "Business Performance Report",
    "products": "Product Profitability Report",
    "losses": "Loss Detection Report",
    "expenses": "Expense Analysis Report",
    "recommendations": "Decision Support Recommendation Report",
}


def generate_report(
    report_type: str,
    analytics: dict,
    alerts: list[dict],
    recommendations: list[dict],
    start_month: str | None = None,
    end_month: str | None = None,
    currency: str = "₹",
) -> dict:
    """Build structured report data (columns, rows, summary) for any of the 5 report types."""
    rtype = report_type if report_type in REPORT_TYPES else "performance"
    kpis = analytics.get("kpis", {})

    summary = [
        {"label": "Total Revenue", "value": f"{currency}{kpis.get('total_revenue', 0):,.2f}"},
        {"label": "Total Expenses", "value": f"{currency}{kpis.get('total_expenses', 0):,.2f}"},
        {"label": "Net Profit", "value": f"{currency}{kpis.get('net_profit', 0):,.2f}"},
        {"label": "Profit Margin", "value": f"{kpis.get('profit_margin', 0)}%"},
        {"label": "Total Losses", "value": f"{currency}{kpis.get('total_loss', 0):,.2f}"},
        {"label": "Active Loss Alerts", "value": str(len(alerts))},
    ]

    if rtype == "performance":
        columns = ["Month", "Units Sold", "Revenue", "COGS", "Operating Expenses", "Total Expenses", "Net Profit", "Margin (%)"]
        rows = [
            [
                m["year_month"],
                f"{m['units_sold']:g}",
                f"{m['revenue']:,.2f}",
                f"{m['cogs']:,.2f}",
                f"{m['operating_expense']:,.2f}",
                f"{m['total_expenses']:,.2f}",
                f"{m['net_profit']:,.2f}",
                f"{m['profit_margin']}%",
            ]
            for m in analytics.get("monthly", [])
        ]
    elif rtype == "products":
        columns = ["Product", "Category", "Units Sold", "Revenue", "Total Cost", "Net Profit", "Margin (%)", "Classification"]
        rows = [
            [
                p["product_name"],
                p["category"],
                f"{p['units_sold']:g}",
                f"{p['revenue']:,.2f}",
                f"{p['total_cost']:,.2f}",
                f"{p['net_profit']:,.2f}",
                f"{p['profit_margin']}%",
                p["classification"],
            ]
            for p in analytics.get("products", [])
        ]
    elif rtype == "losses":
        columns = ["Severity", "Problem", "Affected Target", "Financial Impact", "Supporting Figures", "Recommended Action"]
        rows = [
            [
                a["severity"],
                a["problem"],
                a["affected_target"],
                f"{a['financial_impact']:,.2f}",
                a["supporting_figures"],
                a["recommended_action"],
            ]
            for a in alerts
        ]
    elif rtype == "expenses":
        columns = ["Expense Category", "Amount", "Share of Operating Expenses (%)"]
        rows = [
            [c["category"], f"{c['amount']:,.2f}", f"{c['share_pct']}%"]
            for c in analytics.get("expenses", {}).get("by_category", [])
        ]
        rows.append(["COGS (Inventory Cost)", f"{kpis.get('total_cogs', 0):,.2f}", "Direct Cost"])
    else:  # recommendations
        columns = ["Priority", "Problem", "Financial Impact", "Suggested Action", "Expected Benefit", "Reason"]
        rows = [
            [
                r["priority"],
                r["problem"],
                f"{r['financial_impact']:,.2f}",
                r["suggested_action"],
                r["expected_benefit"],
                r["reason"],
            ]
            for r in recommendations
        ]

    return {
        "report_type": rtype,
        "title": REPORT_TYPES[rtype],
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "date_filter": f"{start_month or 'Start'} to {end_month or 'End'}",
        "summary": summary,
        "columns": columns,
        "rows": rows,
    }


def export_report_csv(report: dict) -> bytes:
    """Serialize report table to UTF-8 CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([report["title"]])
    writer.writerow([f"Generated: {report['generated_at']}", f"Period: {report['date_filter']}"])
    writer.writerow([])
    writer.writerow(report["columns"])
    for row in report["rows"]:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_report_pdf(report: dict) -> bytes:
    """Generate a clean PDF report using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>{report['title']}</b>", styles["Title"]),
        Paragraph(
            f"Generated: {report['generated_at']} | Period: {report['date_filter']}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    summary_data = [[s["label"] for s in report["summary"]], [s["value"] for s in report["summary"]]]
    summary_table = Table(summary_data, hAlign="LEFT")
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1B3B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.extend([summary_table, Spacer(1, 14)])

    table_data = [report["columns"]] + (report["rows"] if report["rows"] else [["No records available"] + [""] * (len(report["columns"]) - 1)])
    # Wrap long text cells in Paragraphs
    wrapped = []
    for r_idx, row in enumerate(table_data):
        style = styles["Normal"]
        style.fontSize = 8
        wrapped.append(
            [Paragraph(str(cell), style) if r_idx > 0 else str(cell) for cell in row]
        )

    main_table = Table(wrapped, repeatRows=1, hAlign="LEFT")
    main_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E40AF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(main_table)
    doc.build(elements)
    return buf.getvalue()
