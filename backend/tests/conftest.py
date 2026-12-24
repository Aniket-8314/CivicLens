import hashlib
import hmac
import os
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
os.environ.setdefault("ADMIN_KEY", "TEST_ADMIN_KEY")
os.environ.setdefault("FIELD_WORKER_KEY", "TEST_FW_KEY")
os.environ.setdefault("CLOUDSHIELD_SIGNING_SECRET", "TEST_CLOUDSHIELD_SECRET")

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
from database import Base, get_db
from main import app

SQLALCHEMY_TEST_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


class SignedTestClient(TestClient):
    """TestClient that signs requests like CloudShield so HMAC middleware passes in CI."""

    def request(self, method, url, **kwargs):
        headers = dict(kwargs.pop("headers", None) or {})
        secret = os.environ["CLOUDSHIELD_SIGNING_SECRET"]
        ts = str(int(time.time()))
        rid = str(uuid.uuid4())
        path = urlparse(str(url)).path or "/"
        payload = f"{ts}.{method.upper()}.{path}.{rid}".encode("utf-8")
        sig = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
        headers.setdefault("X-CloudShield-Timestamp", ts)
        headers.setdefault("X-CloudShield-Request-Id", rid)
        headers.setdefault("X-CloudShield-Signature", sig)
        kwargs["headers"] = headers
        return super().request(method, url, **kwargs)


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    yield


@pytest.fixture()
def client():
    with SignedTestClient(app) as c:
        yield c
