import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Application configuration with secure defaults."""
    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32).hex()
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", os.path.join(BASE_DIR, "database", "business_loss.db")
    )
    UPLOAD_FOLDER = os.environ.get(
        "UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads")
    )
    SAMPLE_DATA_PATH = os.path.join(BASE_DIR, "data", "sample_retail_data.csv")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload
    ALLOWED_EXTENSIONS = {"csv"}

    # Configurable analytical thresholds
    DEFAULT_LOW_MARGIN_THRESHOLD = 12.0       # % net/product profit margin
    DEFAULT_EXCESS_DISCOUNT_THRESHOLD = 20.0  # % discount rate
    DEFAULT_EXPENSE_SPIKE_THRESHOLD = 20.0    # % month-over-month expense increase
    DEFAULT_REVENUE_DROP_THRESHOLD = 10.0     # % month-over-month revenue drop
    DEFAULT_CURRENCY = "₹"
