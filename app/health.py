from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime, timezone
import logging

from .models import Event
from .database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])

@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """
    Health check endpoint.
    Checks the database for the last event timestamp.
    If the last event is older than 5 minutes, marks the system as stale.
    """
    last_event = db.query(Event).order_by(Event.timestamp.desc()).first()
    
    stale = False
    last_ts = None
    
    if last_event:
        # Assuming timestamps are stored in UTC
        last_ts = last_event.timestamp.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        diff_seconds = (now - last_ts).total_seconds()
        if diff_seconds > 600: # 10 minutes
            stale = True
    else:
        # No events yet, considered inactive but not necessarily "failed"
        # We can mark it stale for safety.
        stale = True 

    return {
        "status": "ok" if not stale else "stale",
        "last_event_timestamp": last_ts.isoformat() if last_ts else None,
        "is_stale": stale
    }
