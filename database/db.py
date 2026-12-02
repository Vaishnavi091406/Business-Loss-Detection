import os
import sqlite3
from werkzeug.security import generate_password_hash


def get_connection(db_path: str) -> sqlite3.Connection:
    """Create a SQLite connection with foreign keys and Row factory enabled."""
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str) -> None:
    """Initialize all required SQLite tables, constraints, and indexes."""
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'owner',
                currency TEXT NOT NULL DEFAULT '₹',
                business_name TEXT NOT NULL DEFAULT 'Apex Retail Store',
                low_margin_threshold REAL NOT NULL DEFAULT 12.0,
                excess_discount_threshold REAL NOT NULL DEFAULT 20.0,
                expense_spike_threshold REAL NOT NULL DEFAULT 20.0,
                revenue_drop_threshold REAL NOT NULL DEFAULT 10.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                is_sample INTEGER NOT NULL DEFAULT 0,
                row_count INTEGER NOT NULL DEFAULT 0,
                valid_rows INTEGER NOT NULL DEFAULT 0,
                missing_values_count INTEGER NOT NULL DEFAULT 0,
                duplicate_rows_count INTEGER NOT NULL DEFAULT 0,
                invalid_rows_count INTEGER NOT NULL DEFAULT 0,
                column_mapping_json TEXT NOT NULL DEFAULT '{}',
                notes TEXT DEFAULT '',
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_active INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS business_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                record_date TEXT NOT NULL,
                year_month TEXT NOT NULL,
                product_name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General',
                quantity REAL NOT NULL CHECK(quantity >= 0),
                selling_price REAL NOT NULL CHECK(selling_price >= 0),
                unit_cost REAL NOT NULL CHECK(unit_cost >= 0),
                discount_pct REAL NOT NULL DEFAULT 0.0,
                operating_expense REAL NOT NULL DEFAULT 0.0,
                expense_category TEXT NOT NULL DEFAULT 'Operations',
                revenue REAL NOT NULL,
                cogs REAL NOT NULL,
                gross_profit REAL NOT NULL,
                net_profit REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS analysis_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                total_revenue REAL NOT NULL,
                total_cogs REAL NOT NULL,
                total_operating_expenses REAL NOT NULL,
                total_expenses REAL NOT NULL,
                gross_profit REAL NOT NULL,
                net_profit REAL NOT NULL,
                profit_margin REAL NOT NULL,
                total_loss REAL NOT NULL,
                total_units_sold REAL NOT NULL,
                avg_transaction_value REAL NOT NULL,
                active_alerts_count INTEGER NOT NULL DEFAULT 0,
                health_score REAL NOT NULL DEFAULT 0.0,
                summary_json TEXT NOT NULL DEFAULT '{}',
                analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS loss_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                analysis_id INTEGER,
                rule_code TEXT NOT NULL,
                problem TEXT NOT NULL,
                affected_target TEXT NOT NULL,
                supporting_figures TEXT NOT NULL,
                financial_impact REAL NOT NULL DEFAULT 0.0,
                severity TEXT NOT NULL CHECK(severity IN ('Critical', 'High', 'Medium', 'Low')),
                explanation TEXT NOT NULL,
                recommended_action TEXT NOT NULL,
                root_causes_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'Active' CHECK(status IN ('Active', 'Acknowledged', 'Resolved')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE,
                FOREIGN KEY (analysis_id) REFERENCES analysis_history(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                analysis_id INTEGER,
                problem TEXT NOT NULL,
                supporting_data TEXT NOT NULL,
                financial_impact REAL NOT NULL DEFAULT 0.0,
                suggested_action TEXT NOT NULL,
                priority TEXT NOT NULL CHECK(priority IN ('Critical', 'High', 'Medium', 'Low')),
                expected_benefit TEXT NOT NULL,
                reason TEXT NOT NULL,
                is_implemented INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE,
                FOREIGN KEY (analysis_id) REFERENCES analysis_history(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_records_dataset ON business_records(dataset_id);
            CREATE INDEX IF NOT EXISTS idx_records_month ON business_records(year_month);
            CREATE INDEX IF NOT EXISTS idx_records_product ON business_records(product_name);
            CREATE INDEX IF NOT EXISTS idx_alerts_dataset ON loss_alerts(dataset_id);
            CREATE INDEX IF NOT EXISTS idx_recs_dataset ON recommendations(dataset_id);
            """
        )
        conn.commit()
    finally:
        conn.close()


def seed_default_user(db_path: str) -> int:
    """Ensure a default demo owner account exists and return its ID."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE username = ?", ("admin",)
        ).fetchone()
        if row:
            return int(row["id"])
        cur = conn.execute(
            """
            INSERT INTO users (username, full_name, email, password_hash, role, business_name)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "admin",
                "John Doe",
                "john@apexretail.example",
                generate_password_hash("admin123"),
                "owner",
                "Apex Retail Store",
            ),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def get_active_dataset(db_path: str):
    """Return the currently active dataset row or None."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM datasets WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_all_datasets(db_path: str):
    """Return all datasets ordered newest first."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM datasets ORDER BY uploaded_at DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_active_dataset(db_path: str, dataset_id: int) -> None:
    """Mark a specific dataset as active and deactivate others."""
    conn = get_connection(db_path)
    try:
        conn.execute("UPDATE datasets SET is_active = 0")
        conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?", (dataset_id,))
        conn.commit()
    finally:
        conn.close()
