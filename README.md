# Data-Driven Business Loss Detection and Decision Support System

## 1. Project Overview
A full-stack business intelligence web application built with **Python, Flask, Pandas, NumPy, SQLite, Bootstrap 5, and Chart.js** that helps small retail businesses identify financial losses, diagnose root causes, simulate corrective decisions, and export analytical reports from actual CSV business data.

## 2. Problem Statement
Small retail businesses often track sales and expenses in disconnected spreadsheets without automated visibility into SKU-level negative margins, excessive discounting, rising operating overhead, or month-over-month revenue erosion. Without structured analytics, losses are discovered only after significant capital is lost.

## 3. Objectives
- Ingest and validate retail sales/expense CSV datasets with flexible column mapping.
- Compute accurate financial KPIs (Revenue, COGS, Gross Profit, Operating Expenses, Net Profit, Profit Margin, Total Loss) without double-counting costs.
- Detect financial losses automatically using explainable, threshold-based rules.
- Distinguish calculated findings from possible root causes.
- Generate prioritized, actionable recommendations dynamically from analytical outputs.
- Provide a non-mutating What-If Simulator to test pricing, cost, volume, and expense changes.
- Persist datasets, analysis history, alerts, and recommendations in SQLite.

## 4. Technologies Used
- **Backend**: Python 3.12, Flask 3.1.0, Werkzeug 3.1.3
- **Data Analytics**: Pandas 2.2.3, NumPy 2.2.3
- **Database**: SQLite 3 (with foreign keys and constraints)
- **Frontend**: HTML5, CSS3, JavaScript, Bootstrap 5.3.3, Bootstrap Icons, Chart.js 4.4.3
- **Reporting**: ReportLab 4.3.1 (PDF), CSV export, Print view
- **Testing**: Pytest 8.3.5

## 5. System Architecture
Modular 3-tier architecture separating presentation, business logic, and persistence:
- `routes/` (`pages.py`, `api.py`, `helpers.py`): HTTP routing, session handling, JSON APIs.
- `services/` (`data_processor.py`, `analytics_engine.py`, `loss_detector.py`, `decision_support.py`, `simulator.py`, `report_service.py`): Pure Python/Pandas/NumPy analytics & reporting.
- `database/db.py`: SQLite schema initialization (`users`, `datasets`, `business_records`, `analysis_history`, `loss_alerts`, `recommendations`).

## 6. Main Features & Modules
1. **Dashboard (`/`)**: 6 KPI cards, Revenue vs Expenses, Monthly P&L, Business Health gauge, Product Profitability & Expense/Loss distribution charts, Recent Alerts, Top/Loss-Making Products, Recommendations.
2. **Business Analytics (`/analytics`)**: Gross/Net Profit, Units Sold, Average Transaction Value, monthly breakdown, Root Cause Analysis, Calculation Assumptions.
3. **Loss Detection (`/loss-detection`)**: 7 rule-based detectors with `Critical`, `High`, `Medium`, `Low` severity filters.
4. **Product Performance (`/products`)**: Searchable, sortable, filterable table (`Profitable`, `Low Margin`, `Loss-Making`, `Declining`) + comparison chart.
5. **Expense Analysis (`/expenses`)**: COGS vs OpEx breakdown, category shares, unusual month-over-month expense spikes, loss contribution.
6. **Decision Support (`/decision-support`)**: Dynamic recommendations with supporting figures, impact, expected benefit, and rationale.
7. **What-If Simulator (`/simulator`)**: Interactive sliders for price, cost, volume, and operating expenses (read-only hypothetical projections).
8. **Data Management (`/data-management`)**: CSV upload, validation summary, missing/duplicate/invalid detection, dataset history, sample loader.
9. **Reports (`/reports`)**: 5 report types with date filters, printable view, CSV & PDF downloads.
10. **Settings (`/settings`)**: Profile, currency (`₹`, `$`, `€`, `£`), configurable alert thresholds, password update.

## 7. Installation & Database Setup
```powershell
cd Business_Loss_Detection_System
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
The SQLite database (`database/business_loss.db`) is initialized automatically on startup via `init_db()`. A demo account (`admin` / `admin123`) and fictional sample dataset (`data/sample_retail_data.csv`) are loaded automatically if no active dataset exists.

## 8. How to Run the Application
```powershell
python app.py
```
Open `http://127.0.0.1:5000` in your browser.

## 9. How to Upload a Dataset
1. Go to **Data Management** (`/data-management`).
2. Select a `.csv` file and click **Validate & Preview Dataset**.
3. Review detected column mappings, missing/duplicate/invalid row counts, and any limitations.
4. Click **Process & Analyze Dataset** to persist records and update all dashboards.

### Sample Dataset Format (`data/sample_retail_data.csv`)
Required: product identifier (`product_name`/`product`/`item`), revenue inputs (`quantity` & `selling_price`, or `revenue`), cost inputs (`unit_cost` or `cogs`).
Optional: `date`, `category`, `discount_pct`, `operating_expense`, `expense_category`.

## 10. How to Run Tests
```powershell
pytest -v
```

## 11. Known Limitations
- Single-currency display per profile (no multi-currency FX conversion).
- Operating expenses are analyzed at the record/period level as supplied in the CSV; if omitted in a CSV, Net Profit equals Gross Profit and the limitation is explicitly reported.
- Time-series rules (`DECLINING_REVENUE`, `INCREASING_EXPENSES`, `DECLINING_PROFITABILITY`) require at least 2 distinct months of dated records.
