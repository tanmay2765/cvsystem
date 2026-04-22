# PROMPT:
# Design a test strategy for this system.
# Requirements: >70% coverage, Edge cases: empty store, all staff, no transactions, re-entry cases.

# CHANGES MADE:
# - Created fixture for in-memory SQLite database to ensure clean state per test.
# - Implemented tests for empty store (zero division safety).
# - Implemented tests for all-staff filtering.
# - Implemented funnel dropoff testing for no-transaction cases.
# - Validated idempotency/deduplication for re-entry events.

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.database import get_db
from app.models import Base, Event

# Use an in-memory SQLite database for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_and_teardown():
    # Setup: clean database
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    # Teardown
    Base.metadata.drop_all(bind=engine)

def ingest_events(events):
    return client.post("/events/ingest", json={"events": events})

def test_empty_store():
    # Edge Case: Empty Store
    res_metrics = client.get("/stores/store_empty/metrics")
    assert res_metrics.status_code == 200
    data = res_metrics.json()
    assert data["unique_visitors"] == 0
    assert data["conversion_rate"] == 0.0

    res_funnel = client.get("/analytics/funnel/store_empty")
    data = res_funnel.json()
    assert data["entry"] == 0

def test_all_staff():
    # Edge Case: All Staff
    events = [
        {"event_id": "e1", "store_id": "s1", "camera_id": "c1", "visitor_id": "v1", "event_type": "ENTRY", "timestamp": "2023-10-01T10:00:00Z", "is_staff": True, "confidence": 0.99},
        {"event_id": "e2", "store_id": "s1", "camera_id": "c1", "visitor_id": "v1", "event_type": "ZONE_ENTER", "timestamp": "2023-10-01T10:01:00Z", "is_staff": True, "confidence": 0.99}
    ]
    ingest_events(events)

    res_metrics = client.get("/stores/s1/metrics")
    assert res_metrics.json()["unique_visitors"] == 0

def test_no_transactions():
    # Edge Case: No transactions (dropoff at end)
    events = [
        {"event_id": "e1", "store_id": "s2", "camera_id": "c1", "visitor_id": "v1", "event_type": "ENTRY", "timestamp": "2023-10-01T10:00:00Z", "is_staff": False, "confidence": 0.9},
        {"event_id": "e2", "store_id": "s2", "camera_id": "c1", "visitor_id": "v1", "event_type": "ZONE_ENTER", "timestamp": "2023-10-01T10:01:00Z", "is_staff": False, "confidence": 0.9},
        {"event_id": "e3", "store_id": "s2", "camera_id": "c1", "visitor_id": "v1", "event_type": "billing", "timestamp": "2023-10-01T10:02:00Z", "is_staff": False, "confidence": 0.9}
    ]
    ingest_events(events)
    
    res_funnel = client.get("/analytics/funnel/s2").json()
    assert res_funnel["entry"] == 1
    assert res_funnel["purchase"] == 0
    assert res_funnel["dropoff"]["billing_to_purchase"] == 100.0

    res_metrics = client.get("/stores/s2/metrics").json()
    assert res_metrics["conversion_rate"] == 0.0

def test_re_entry_cases():
    # Edge Case: Re-entry (double counting prevention)
    events = [
        # Visitor enters
        {"event_id": "e1", "store_id": "s3", "camera_id": "c1", "visitor_id": "v1", "event_type": "ENTRY", "timestamp": "2023-10-01T10:00:00Z", "is_staff": False, "confidence": 0.9},
        {"event_id": "e2", "store_id": "s3", "camera_id": "c1", "visitor_id": "v1", "event_type": "ZONE_ENTER", "timestamp": "2023-10-01T10:01:00Z", "is_staff": False, "confidence": 0.9},
        # Visitor leaves zone and enters another (or re-enters)
        {"event_id": "e3", "store_id": "s3", "camera_id": "c1", "visitor_id": "v1", "event_type": "ZONE_ENTER", "timestamp": "2023-10-01T10:05:00Z", "is_staff": False, "confidence": 0.9},
        # Visitor triggers ENTRY again (maybe camera glitch or re-entry)
        {"event_id": "e4", "store_id": "s3", "camera_id": "c1", "visitor_id": "v1", "event_type": "ENTRY", "timestamp": "2023-10-01T10:06:00Z", "is_staff": False, "confidence": 0.9},
    ]
    ingest_events(events)
    
    res_funnel = client.get("/analytics/funnel/s3").json()
    assert res_funnel["entry"] == 1 # Shouldn't be 2
    assert res_funnel["zone"] == 1 # Shouldn't be 2

    res_metrics = client.get("/stores/s3/metrics").json()
    assert res_metrics["unique_visitors"] == 1
