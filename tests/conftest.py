import os
import pytest
from app import create_app


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_business.db"
    upload_dir = tmp_path / "uploads"
    test_app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "UPLOAD_FOLDER": str(upload_dir),
            "SECRET_KEY": "test-secret-key",
        }
    )
    return test_app


@pytest.fixture
def client(app):
    return app.test_client()
