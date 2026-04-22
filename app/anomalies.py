from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone, timedelta
import logging

from .models import Event
from .database import get_db
from .metrics import get_store_metrics

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stores", tags=["Analytics"])

@router.get("/{store_id}/anomalies")
def get_anomalies(store_id: str, db: Session = Depends(get_db)):
    """
    Detects anomalies:
    - Queue spike
    - Conversion drop vs baseline
    - Dead zone (no visits in 30 min)
    """
    now = datetime.now(timezone.utc)
    thirty_mins_ago = now - timedelta(minutes=30)
    
    anomalies = []
    
    # 1. Queue Spike
    queue_joins = db.query(func.count(Event.event_id)).filter(
        Event.store_id == store_id,
        Event.event_type == 'BILLING_QUEUE_JOIN',
        Event.timestamp >= thirty_mins_ago
    ).scalar() or 0
    
    if queue_joins > 10: # Arbitrary threshold for MVP
        anomalies.append({"type": "QUEUE_SPIKE", "severity": "high", "details": f"{queue_joins} joins in last 30m"})
        
    # 2. Conversion Drop (baseline = 15%)
    baseline_cr = 0.15
    metrics = get_store_metrics(store_id, db)
    current_cr = metrics.get("conversion_rate", 0.0)
    
    if metrics.get("unique_visitors", 0) > 5 and current_cr < baseline_cr:
        drop_pct = round((baseline_cr - current_cr) * 100, 2)
        anomalies.append({"type": "CONVERSION_DROP", "severity": "medium", "details": f"Conversion dropped by {drop_pct}% vs baseline"})
        
    # 3. Dead Zone
    # Find zones that exist in the DB but haven't had any events in the last 30 minutes
    all_zones = db.query(Event.zone_id).filter(
        Event.store_id == store_id,
        Event.zone_id.isnot(None)
    ).distinct().all()
    
    active_zones = db.query(Event.zone_id).filter(
        Event.store_id == store_id,
        Event.zone_id.isnot(None),
        Event.timestamp >= thirty_mins_ago
    ).distinct().all()
    
    all_zone_set = {z[0] for z in all_zones if z[0] != 'main'}
    active_zone_set = {z[0] for z in active_zones if z[0] != 'main'}
    
    dead_zones = all_zone_set - active_zone_set
    for dz in dead_zones:
        anomalies.append({"type": "DEAD_ZONE", "severity": "low", "details": f"Zone '{dz}' had 0 visits in last 30m"})
        
    return {
        "store_id": store_id,
        "anomalies": anomalies
    }
