import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.generator import regenerate_dataset
from app.main import app


@pytest.fixture(autouse=True)
def fresh_dataset():
    regenerate_dataset()
    yield


@pytest.fixture()
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture()
def client():
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture()
def service_headers():
    return {"X-API-Key": "simulator-test-service-key"}


@pytest.fixture()
def admin_headers():
    return {"X-Admin-Key": "simulator-test-admin-key"}

