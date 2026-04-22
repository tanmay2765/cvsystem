import json
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional

class EventEmitter:
    """
    Handles the structured output of pipeline events.
    Extensible for adding Kafka, Redis, or HTTP webhooks later.
    """
    def __init__(self, output_file: str = None, store_id: str = "store_01", camera_id: str = "cam_01"):
        self.output_file = output_file
        self.store_id = store_id
        self.camera_id = camera_id
        self.session_sequence = 0
        if self.output_file:
            # Clear or create the file
            with open(self.output_file, 'w') as f:
                f.write("")

    def validate_event(self, event: Dict[str, Any]):
        """Validates the event against the required schema."""
        required_keys = {
            "event_id", "store_id", "camera_id", "visitor_id", 
            "event_type", "timestamp", "zone_id", "dwell_ms", 
            "is_staff", "confidence", "metadata"
        }
        missing = required_keys - set(event.keys())
        if missing:
            raise ValueError(f"Event missing required fields: {missing}")
            
        if not isinstance(event["event_id"], str):
            raise ValueError("event_id must be a string")
        if not isinstance(event["timestamp"], str):
            raise ValueError("timestamp must be a string")
        if not isinstance(event["confidence"], (int, float)):
            raise ValueError("confidence must be a float")

    def emit(self, event_type: str, visitor_id: str, confidence: float, zone_id: str = "zone_main", 
             dwell_ms: int = 0, is_staff: bool = False, metadata: Dict[str, Any] = None):
        """
        Emits a structured JSON event.
        """
        self.session_sequence += 1
        meta = metadata or {}
        meta["session_sequence"] = self.session_sequence

        event = {
            "event_id": str(uuid.uuid4()),
            "store_id": self.store_id,
            "camera_id": self.camera_id,
            "visitor_id": str(visitor_id),
            "event_type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "zone_id": zone_id,
            "dwell_ms": dwell_ms,
            "is_staff": is_staff,
            "confidence": float(confidence),
            "metadata": meta
        }
        
        self.validate_event(event)
        
        # Log to stdout
        print(json.dumps(event))
        
        # Optionally append to a file
        if self.output_file:
            with open(self.output_file, 'a') as f:
                f.write(json.dumps(event) + "\n")
