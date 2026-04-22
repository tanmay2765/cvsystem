from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, distinct
from typing import List, Dict, Any
import logging

from .models import Event
from .database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/stores", tags=["Metrics"])

import csv
from datetime import datetime, timezone

def load_pos_transactions() -> List[Dict[str, Any]]:
    transactions = []
    try:
        with open("pos_transactions.csv", "r") as f:
            reader = csv.DictReader(f)
            for row in reader:
                transactions.append(row)
    except FileNotFoundError:
        logger.warning("pos_transactions.csv not found")
    return transactions

def calculate_conversion_rate(events: List[Any], store_id: str) -> float:
    """
    Computes conversion rate via POS correlation:
    A visitor is converted if they were in the billing zone within 5 minutes before a transaction timestamp.
    """
    transactions = load_pos_transactions()
    store_txs = [tx for tx in transactions if tx['store_id'] == store_id]
    
    # Pre-parse tx timestamps
    tx_times = []
    for tx in store_txs:
        try:
            dt = datetime.fromisoformat(tx['timestamp'].replace('Z', '+00:00'))
            tx_times.append(dt)
        except ValueError:
            pass
            
    visitors = set()
    converted_visitors = set()
    
    # Store the latest billing zone timestamp per visitor
    latest_billing_time = {}
    
    for visitor_id, event_type, zone_id, ts in events:
        visitors.add(visitor_id)
        
        is_billing = (zone_id == 'billing' or event_type == 'billing' or event_type == 'BILLING_QUEUE_JOIN')
        if is_billing:
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            latest_billing_time[visitor_id] = ts
            
            # Check if this billing time falls within 5 minutes before any transaction
            # Note: real POS data wouldn't have visitor_id, just a timestamp of purchase.
            for tx_dt in tx_times:
                diff = (tx_dt - ts).total_seconds()
                if 0 <= diff <= 300: # 5 minutes before transaction
                    converted_visitors.add(visitor_id)
                    break
                    
    if not visitors:
        return 0.0
        
    return len(converted_visitors) / len(visitors)


@router.get("/{store_id}/metrics")
def get_store_metrics(store_id: str, db: Session = Depends(get_db)):
    """
    Returns unique visitors, conversion rate, and average dwell time per zone.
    Ignores staff events.
    """
    # 1. Unique visitors (ignoring staff)
    unique_visitors = db.query(func.count(distinct(Event.visitor_id))).filter(
        Event.store_id == store_id,
        Event.is_staff == False
    ).scalar() or 0

    # 2. Average dwell per zone
    dwell_results = db.query(
        Event.zone_id, 
        func.avg(Event.dwell_ms)
    ).filter(
        Event.store_id == store_id,
        Event.is_staff == False,
        Event.dwell_ms > 0,
        Event.zone_id.isnot(None)
    ).group_by(Event.zone_id).all()
    
    avg_dwell_per_zone = {
        row[0]: round(row[1], 2) for row in dwell_results if row[0] is not None
    }

    # 3. Conversion Rate
    # Fetch ordered events for the store to compute the funnel logic in Python
    raw_events = db.query(Event.visitor_id, Event.event_type, Event.zone_id, Event.timestamp).filter(
        Event.store_id == store_id,
        Event.is_staff == False
    ).order_by(Event.visitor_id, Event.timestamp).all()

    conversion_rate = calculate_conversion_rate(raw_events, store_id)

    return {
        "store_id": store_id,
        "unique_visitors": unique_visitors,
        "conversion_rate": round(conversion_rate, 4),
        "avg_dwell_per_zone": avg_dwell_per_zone
    }
