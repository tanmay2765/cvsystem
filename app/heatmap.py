from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
import logging

from .models import Event
from .database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stores", tags=["Analytics"])

@router.get("/{store_id}/heatmap")
def get_heatmap(store_id: str, db: Session = Depends(get_db)):
    """
    Returns zone frequency and normalized dwell times.
    """
    # Get total dwell and frequency per zone
    results = db.query(
        Event.zone_id,
        func.count(Event.event_id).label("frequency"),
        func.sum(Event.dwell_ms).label("total_dwell")
    ).filter(
        Event.store_id == store_id,
        Event.is_staff == False,
        Event.zone_id.isnot(None),
        Event.zone_id != 'main'  # Ignore the default global zone
    ).group_by(Event.zone_id).all()
    
    if not results:
        return {"store_id": store_id, "heatmap": {}}
        
    global_total_dwell = sum(r.total_dwell for r in results if r.total_dwell)
    
    heatmap = {}
    for r in results:
        zone = r.zone_id
        freq = r.frequency
        dwell = r.total_dwell or 0
        normalized_dwell = round((dwell / global_total_dwell) * 100, 2) if global_total_dwell > 0 else 0.0
        
        heatmap[zone] = {
            "frequency": freq,
            "normalized_dwell_pct": normalized_dwell
        }
        
    return {"store_id": store_id, "heatmap": heatmap}
