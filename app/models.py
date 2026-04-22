import json
from datetime import datetime
from typing import Dict, Any, Optional, List
from sqlalchemy import Column, String, Float, Integer, Boolean, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()

class Event(Base):
    __tablename__ = "events"

    event_id = Column(String, primary_key=True, index=True)
    store_id = Column(String, index=True, nullable=False)
    camera_id = Column(String, nullable=False)
    visitor_id = Column(String, index=True, nullable=False)
    event_type = Column(String, index=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    zone_id = Column(String, nullable=True)
    dwell_ms = Column(Integer, default=0)
    is_staff = Column(Boolean, default=False)
    confidence = Column(Float, default=0.0)
    metadata_json = Column(Text, default="{}")

    def set_metadata(self, metadata_dict: Dict[str, Any]):
        self.metadata_json = json.dumps(metadata_dict)

    def get_metadata(self) -> Dict[str, Any]:
        return json.loads(self.metadata_json) if self.metadata_json else {}


class EventSchema(BaseModel):
    event_id: str
    store_id: str
    camera_id: str
    visitor_id: str
    event_type: str
    timestamp: datetime
    zone_id: Optional[str] = "main"
    dwell_ms: Optional[int] = 0
    is_staff: Optional[bool] = False
    confidence: float
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)

class BatchIngestRequest(BaseModel):
    events: List[EventSchema]
