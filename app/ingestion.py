import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
import logging

from .models import Event, BatchIngestRequest
from .database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/events", tags=["Ingestion"])

@router.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_events(batch: BatchIngestRequest, db: Session = Depends(get_db)):
    """
    Ingests a batch of events.
    Validates schema automatically via Pydantic.
    Deduplicates by event_id before storing.
    """
    if not batch.events:
        return {"inserted": 0, "skipped": 0}

    incoming_event_ids = [evt.event_id for evt in batch.events]
    
    # Find existing event IDs in the DB to deduplicate
    existing_events = db.query(Event.event_id).filter(Event.event_id.in_(incoming_event_ids)).all()
    existing_ids = {evt[0] for evt in existing_events}

    new_events = []
    for evt_schema in batch.events:
        if evt_schema.event_id not in existing_ids:
            # Create ORM model instance
            db_event = Event(
                event_id=evt_schema.event_id,
                store_id=evt_schema.store_id,
                camera_id=evt_schema.camera_id,
                visitor_id=evt_schema.visitor_id,
                event_type=evt_schema.event_type,
                timestamp=evt_schema.timestamp,
                zone_id=evt_schema.zone_id,
                dwell_ms=evt_schema.dwell_ms,
                is_staff=evt_schema.is_staff,
                confidence=evt_schema.confidence,
                metadata_json=json.dumps(evt_schema.metadata)
            )
            new_events.append(db_event)
            existing_ids.add(evt_schema.event_id) # handle duplicates within the batch itself

    if new_events:
        try:
            db.bulk_save_objects(new_events)
            db.commit()
            logger.info(f"Ingested {len(new_events)} new events. Skipped {len(batch.events) - len(new_events)} duplicates.")
        except Exception as e:
            db.rollback()
            logger.error(f"Error during batch ingestion: {e}")
            raise HTTPException(status_code=500, detail="Database error during ingestion")

    return {
        "inserted": len(new_events),
        "skipped": len(batch.events) - len(new_events)
    }
