import json
import os
import uuid
import pandas as pd
import numpy as np
from werkzeug.utils import secure_filename

from database.db import get_connection, set_active_dataset


COLUMN_SYNONYMS = {
    "date": [
        "date", "record_date", "transaction_date", "order_date",
        "sale_date", "sales_date", "period", "month",
    ],
    "product_name": [
        "product_name", "product", "item_name", "item", "sku",
        "product_title", "name",
    ],
    "category": [
        "category", "product_category", "department", "dept", "group",
    ],
    "quantity": [
        "quantity", "qty", "units", "units_sold", "volume", "count",
    ],
    "selling_price": [
        "selling_price", "price", "unit_price", "sale_price", "rate", "mrp",
    ],
    "unit_cost": [
        "unit_cost", "cost_price", "purchase_price", "buying_price",
        "cost_per_unit", "cogs_per_unit", "cost",
    ],
    "cogs": [
        "cogs", "cost_of_goods_sold", "total_cost",
    ],
    "revenue": [
        "revenue", "sales", "total_sales", "total_revenue", "amount",
    ],
    "discount_pct": [
        "discount_pct", "discount", "discount_percent", "discount_rate",
    ],
    "operating_expense": [
        "operating_expense", "operating_expenses", "opex",
        "expenses", "expense", "overhead",
    ],
    "expense_category": [
        "expense_category", "cost_category", "expense_type",
    ],
}


def _normalize_col(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def auto_map_columns(columns: list[str]) -> dict[str, str]:
    """Map canonical field names to actual CSV column names using flexible synonyms."""
    normalized_lookup = {_normalize_col(c): c for c in columns}
    mapping = {}
    for canonical, synonyms in COLUMN_SYNONYMS.items():
        for syn in synonyms:
            if syn in normalized_lookup:
                mapping[canonical] = normalized_lookup[syn]
                break
    return mapping


def _read_csv_safe(file_path: str) -> pd.DataFrame:
    """Read CSV with UTF-8 fallback to Latin-1."""
    try:
        return pd.read_csv(file_path, encoding="utf-8")
    except UnicodeDecodeError:
        return pd.read_csv(file_path, encoding="latin-1")


def inspect_csv(file_path: str, custom_mapping: dict | None = None) -> dict:
    """Validate CSV structure, detect missing/duplicate/invalid rows, and return preview."""
    df = _read_csv_safe(file_path)
    if df.empty:
        raise ValueError("The uploaded CSV file contains no rows.")

    raw_columns = list(df.columns)
    mapping = auto_map_columns(raw_columns)
    if custom_mapping:
        for k, v in custom_mapping.items():
            if v and v in raw_columns:
                mapping[k] = v

    limitations = []
    errors = []

    if "product_name" not in mapping:
        errors.append("Missing required product identifier column (e.g., product_name, product, item).")

    has_qty_price = "quantity" in mapping and "selling_price" in mapping
    has_revenue = "revenue" in mapping
    if not (has_qty_price or has_revenue):
        errors.append(
            "Missing revenue inputs: provide either Quantity & Selling Price, or a Revenue column."
        )

    if "unit_cost" not in mapping and "cogs" not in mapping:
        errors.append(
            "Missing cost inputs: provide either Unit Cost or COGS (Cost of Goods Sold)."
        )

    if "date" not in mapping:
        limitations.append(
            "No date/period column detected. Monthly trend analysis and time-based loss rules will be unavailable."
        )
    if "operating_expense" not in mapping:
        limitations.append(
            "No operating expense column detected. Operating expenses will be treated as 0 (Net Profit = Gross Profit)."
        )
    if "discount_pct" not in mapping:
        limitations.append(
            "No discount column detected. Excessive discounting detection rule will be skipped."
        )

    missing_values_count = int(df.isna().sum().sum())
    duplicate_rows_count = int(df.duplicated().sum())

    # Check invalid numeric/date rows on mapped columns
    invalid_mask = pd.Series(False, index=df.index)
    for num_field in ["quantity", "selling_price", "unit_cost", "cogs", "revenue"]:
        col = mapping.get(num_field)
        if col and col in df.columns:
            series = pd.to_numeric(df[col], errors="coerce")
            invalid_mask = invalid_mask | series.isna() | (series < 0)

    for opt_field in ["discount_pct", "operating_expense"]:
        col = mapping.get(opt_field)
        if col and col in df.columns:
            raw_non_null = df[col].notna()
            series = pd.to_numeric(df[col], errors="coerce")
            invalid_mask = invalid_mask | (raw_non_null & (series.isna() | (series < 0)))
            if opt_field == "discount_pct":
                invalid_mask = invalid_mask | (raw_non_null & (series > 100))

    if "date" in mapping:
        parsed_dates = pd.to_datetime(df[mapping["date"]], errors="coerce")
        invalid_mask = invalid_mask | parsed_dates.isna()

    if "product_name" in mapping:
        prod_series = df[mapping["product_name"]].astype(str).str.strip()
        invalid_mask = invalid_mask | (prod_series == "") | (prod_series.str.lower() == "nan")

    invalid_rows_count = int(invalid_mask.sum())
    valid_rows = int(len(df) - invalid_rows_count)

    preview_df = df.head(10).fillna("")
    preview_rows = preview_df.to_dict(orient="records")

    return {
        "raw_columns": raw_columns,
        "mapping": mapping,
        "row_count": int(len(df)),
        "valid_rows": valid_rows,
        "missing_values_count": missing_values_count,
        "duplicate_rows_count": duplicate_rows_count,
        "invalid_rows_count": invalid_rows_count,
        "limitations": limitations,
        "errors": errors,
        "is_valid": len(errors) == 0 and valid_rows > 0,
        "preview_columns": raw_columns,
        "preview_rows": preview_rows,
    }


def process_and_store_csv(
    db_path: str,
    file_path: str,
    original_filename: str,
    user_id: int | None = None,
    custom_mapping: dict | None = None,
    is_sample: bool = False,
    notes: str = "",
) -> dict:
    """Validate, clean, compute row-level financials, and persist dataset & records to SQLite."""
    inspection = inspect_csv(file_path, custom_mapping=custom_mapping)
    if not inspection["is_valid"]:
        raise ValueError("; ".join(inspection["errors"]) or "No valid rows found in dataset.")

    df = _read_csv_safe(file_path)
    mapping = inspection["mapping"]

    # Build normalized DataFrame without inventing missing financial fields
    norm = pd.DataFrame(index=df.index)
    norm["product_name"] = df[mapping["product_name"]].astype(str).str.strip()
    norm["category"] = (
        df[mapping["category"]].fillna("General").astype(str).str.strip()
        if "category" in mapping
        else "General"
    )

    if "date" in mapping:
        parsed_dt = pd.to_datetime(df[mapping["date"]], errors="coerce")
        norm["record_date"] = parsed_dt.dt.strftime("%Y-%m-%d")
        norm["year_month"] = parsed_dt.dt.strftime("%Y-%m")
    else:
        norm["record_date"] = "Unspecified"
        norm["year_month"] = "Unspecified"

    # Numeric fields
    if "quantity" in mapping:
        norm["quantity"] = pd.to_numeric(df[mapping["quantity"]], errors="coerce")
    else:
        norm["quantity"] = 1.0

    if "selling_price" in mapping:
        norm["selling_price"] = pd.to_numeric(df[mapping["selling_price"]], errors="coerce")
    elif "revenue" in mapping:
        rev_s = pd.to_numeric(df[mapping["revenue"]], errors="coerce")
        norm["selling_price"] = np.where(norm["quantity"] > 0, rev_s / norm["quantity"], rev_s)

    if "discount_pct" in mapping:
        norm["discount_pct"] = pd.to_numeric(df[mapping["discount_pct"]], errors="coerce").fillna(0.0)
    else:
        norm["discount_pct"] = 0.0

    if "unit_cost" in mapping:
        norm["unit_cost"] = pd.to_numeric(df[mapping["unit_cost"]], errors="coerce")
    elif "cogs" in mapping:
        cogs_s = pd.to_numeric(df[mapping["cogs"]], errors="coerce")
        norm["unit_cost"] = np.where(norm["quantity"] > 0, cogs_s / norm["quantity"], cogs_s)

    if "operating_expense" in mapping:
        norm["operating_expense"] = pd.to_numeric(df[mapping["operating_expense"]], errors="coerce").fillna(0.0)
    else:
        norm["operating_expense"] = 0.0

    norm["expense_category"] = (
        df[mapping["expense_category"]].fillna("Operations").astype(str).str.strip()
        if "expense_category" in mapping
        else "Operations"
    )

    # Filter out invalid rows
    valid_mask = (
        norm["product_name"].ne("")
        & norm["product_name"].str.lower().ne("nan")
        & norm["quantity"].notna() & (norm["quantity"] >= 0)
        & norm["selling_price"].notna() & (norm["selling_price"] >= 0)
        & norm["unit_cost"].notna() & (norm["unit_cost"] >= 0)
        & norm["discount_pct"].between(0, 100)
        & norm["operating_expense"].ge(0)
    )
    if "date" in mapping:
        valid_mask = valid_mask & norm["record_date"].notna()

    clean_df = norm[valid_mask].copy()
    if clean_df.empty:
        raise ValueError("All rows failed validation; no valid records to import.")

    # Core financial formulas (no double counting)
    # Revenue = Quantity * Selling Price * (1 - Discount% / 100)
    # Note: When discount_pct == 0, Revenue == Quantity * Selling Price.
    clean_df["revenue"] = (
        clean_df["quantity"] * clean_df["selling_price"] * (1.0 - clean_df["discount_pct"] / 100.0)
    ).round(2)
    clean_df["cogs"] = (clean_df["quantity"] * clean_df["unit_cost"]).round(2)
    clean_df["gross_profit"] = (clean_df["revenue"] - clean_df["cogs"]).round(2)
    clean_df["net_profit"] = (clean_df["gross_profit"] - clean_df["operating_expense"]).round(2)

    safe_name = f"{uuid.uuid4().hex[:8]}_{secure_filename(original_filename)}"

    conn = get_connection(db_path)
    try:
        conn.execute("UPDATE datasets SET is_active = 0")
        cur = conn.execute(
            """
            INSERT INTO datasets (
                user_id, filename, original_filename, is_sample,
                row_count, valid_rows, missing_values_count,
                duplicate_rows_count, invalid_rows_count,
                column_mapping_json, notes, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                user_id,
                safe_name,
                original_filename,
                1 if is_sample else 0,
                inspection["row_count"],
                int(len(clean_df)),
                inspection["missing_values_count"],
                inspection["duplicate_rows_count"],
                inspection["invalid_rows_count"],
                json.dumps(mapping),
                notes or "; ".join(inspection["limitations"]),
            ),
        )
        dataset_id = int(cur.lastrowid)

        records_to_insert = [
            (
                dataset_id,
                str(r["record_date"]),
                str(r["year_month"]),
                str(r["product_name"]),
                str(r["category"]),
                float(r["quantity"]),
                float(r["selling_price"]),
                float(r["unit_cost"]),
                float(r["discount_pct"]),
                float(r["operating_expense"]),
                str(r["expense_category"]),
                float(r["revenue"]),
                float(r["cogs"]),
                float(r["gross_profit"]),
                float(r["net_profit"]),
            )
            for _, r in clean_df.iterrows()
        ]
        conn.executemany(
            """
            INSERT INTO business_records (
                dataset_id, record_date, year_month, product_name, category,
                quantity, selling_price, unit_cost, discount_pct,
                operating_expense, expense_category,
                revenue, cogs, gross_profit, net_profit
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            records_to_insert,
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "dataset_id": dataset_id,
        "original_filename": original_filename,
        "row_count": inspection["row_count"],
        "valid_rows": int(len(clean_df)),
        "missing_values_count": inspection["missing_values_count"],
        "duplicate_rows_count": inspection["duplicate_rows_count"],
        "invalid_rows_count": inspection["invalid_rows_count"],
        "limitations": inspection["limitations"],
        "mapping": mapping,
    }


def load_sample_dataset(db_path: str, sample_csv_path: str, user_id: int | None = None) -> int:
    """Load the fictional demonstration retail dataset if no dataset exists yet."""
    conn = get_connection(db_path)
    try:
        existing = conn.execute("SELECT id FROM datasets WHERE is_sample = 1 LIMIT 1").fetchone()
        if existing:
            set_active_dataset(db_path, int(existing["id"]))
            return int(existing["id"])
    finally:
        conn.close()

    if not os.path.exists(sample_csv_path):
        raise FileNotFoundError(f"Sample dataset not found at {sample_csv_path}")

    result = process_and_store_csv(
        db_path=db_path,
        file_path=sample_csv_path,
        original_filename="sample_retail_data.csv",
        user_id=user_id,
        is_sample=True,
        notes="Fictional demonstration retail dataset (Jan 2026 - Jun 2026) showcasing profitable, low-margin, declining, and loss-making products.",
    )
    return result["dataset_id"]
