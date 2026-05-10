import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["JWT_SECRET_KEY"] = "test_secret_key"
os.environ["REMINDERS_SCHEDULER_ENABLED"] = "false"
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402
from app.services.firestore_store import _IN_MEMORY_DB  # noqa: E402


@pytest.fixture(autouse=True)
def setup_firestore():
    for collection in _IN_MEMORY_DB.values():
        collection.clear()
    yield
    for collection in _IN_MEMORY_DB.values():
        collection.clear()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
