from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List, Any
import logging

from .models import Event
from .database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics/funnel", tags=["Analytics"])

def compute_funnel(events: List[Any]) -> dict:
    visitor_stages = {}
    
    # Process events in order to maintain funnel sequence
    for visitor_id, event_type, zone_id in events:
        current_stage = visitor_stages.get(visitor_id, 0)
        
        is_entry = (event_type == 'ENTRY')
        is_zone = (event_type == 'ZONE_ENTER')
        is_billing = (event_type == 'billing' or zone_id == 'billing')
        is_purchase = (event_type in ('purchase', 'transaction'))
        
        if current_stage == 0 and is_entry:
            visitor_stages[visitor_id] = 1
        elif current_stage >= 1 and is_zone and current_stage < 2:
            visitor_stages[visitor_id] = 2
        elif current_stage >= 2 and is_billing and current_stage < 3:
            visitor_stages[visitor_id] = 3
        elif current_stage >= 3 and is_purchase and current_stage < 4:
            visitor_stages[visitor_id] = 4
            
    # Aggregate counts
    entry_count = sum(1 for s in visitor_stages.values() if s >= 1)
    zone_count = sum(1 for s in visitor_stages.values() if s >= 2)
    billing_count = sum(1 for s in visitor_stages.values() if s >= 3)
    purchase_count = sum(1 for s in visitor_stages.values() if s >= 4)
    
    def calc_dropoff(prev: int, curr: int) -> float:
        if prev == 0: return 0.0
        return round(((prev - curr) / prev) * 100, 2)
        
    return {
        "entry": entry_count,
        "zone": zone_count,
        "billing": billing_count,
        "purchase": purchase_count,
        "dropoff": {
            "entry_to_zone": calc_dropoff(entry_count, zone_count),
            "zone_to_billing": calc_dropoff(zone_count, billing_count),
            "billing_to_purchase": calc_dropoff(billing_count, purchase_count)
        }
    }

@router.get("/{store_id}")
def get_funnel(store_id: str, db: Session = Depends(get_db)):
    """
    Computes strict sequence funnel analytics:
    ENTRY -> ZONE_VISIT -> BILLING -> PURCHASE
    """
    raw_events = db.query(Event.visitor_id, Event.event_type, Event.zone_id).filter(
        Event.store_id == store_id,
        Event.is_staff == False
    ).order_by(Event.visitor_id, Event.timestamp).all()
    
    funnel_data = compute_funnel(raw_events)
    funnel_data["store_id"] = store_id
    
    return funnel_data
