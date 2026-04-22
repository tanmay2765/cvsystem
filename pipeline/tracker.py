from typing import Dict, Tuple, List, Any
import numpy as np
import cv2
import json
import time

class TrackerState:
    """
    Maintains session state for tracked visitors and handles spatial logic:
    line crossing, zone entry/exit, and dwell times.
    """
    def __init__(self, layout_path: str = None):
        self.line_coords = ((0, 240), (640, 240)) # Default
        self.zones: Dict[str, np.ndarray] = {}
        
        if layout_path:
            self._load_layout(layout_path)

        self.history: Dict[int, List[Tuple[int, int]]] = {}  # visitor_id -> list of (x, y) centroids
        self.max_history_len = 30
        
        # Track visitor zone state: visitor_id -> { "zone_id": str, "entry_time": float, "last_dwell_emit": float }
        self.zone_state: Dict[int, Dict[str, Any]] = {}

    def _load_layout(self, path: str):
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            if 'entry_line' in data and len(data['entry_line']) == 2:
                self.line_coords = tuple(tuple(pt) for pt in data['entry_line'])
            if 'zones' in data:
                for z_id, z_data in data['zones'].items():
                    if z_data.get('type') == 'polygon':
                        self.zones[z_id] = np.array(z_data['coordinates'], dtype=np.int32)
        except Exception as e:
            print(f"Failed to load layout {path}: {e}")

    def update(self, visitor_id: int, bbox: Tuple[float, float, float, float]) -> List[Dict[str, Any]]:
        """
        Updates the state for a visitor and evaluates spatial logic.
        Returns a list of events triggered in this frame.
        Event format: {"type": str, "zone_id": str, "dwell_ms": int}
        """
        x1, y1, x2, y2 = bbox
        centroid = (int((x1 + x2) / 2), int((y1 + y2) / 2))

        if visitor_id not in self.history:
            self.history[visitor_id] = []
            
        self.history[visitor_id].append(centroid)
        if len(self.history[visitor_id]) > self.max_history_len:
            self.history[visitor_id].pop(0)

        events = []

        # 1. Line Crossing (ENTRY/EXIT)
        if len(self.history[visitor_id]) >= 2:
            prev_point = self.history[visitor_id][-2]
            curr_point = self.history[visitor_id][-1]
            crossing = self._check_crossing(prev_point, curr_point)
            if crossing:
                events.append({"type": crossing, "zone_id": "main", "dwell_ms": 0})

        # 2. Zone Logic
        current_zone = None
        for z_id, polygon in self.zones.items():
            if cv2.pointPolygonTest(polygon, centroid, False) >= 0:
                current_zone = z_id
                break

        now = time.time()
        state = self.zone_state.get(visitor_id)

        if state and state['zone_id'] != current_zone:
            # Emitted ZONE_EXIT
            dwell_ms = int((now - state['entry_time']) * 1000)
            events.append({"type": "ZONE_EXIT", "zone_id": state['zone_id'], "dwell_ms": dwell_ms})
            del self.zone_state[visitor_id]
            state = None

        if current_zone:
            if not state:
                # Basic tracking deduplication: if this is a new track id but very close to an old track id, we could merge.
                # For simplicity, we assume the camera pipeline does basic deduplication natively via ByteTrack, 
                # but we formally emit the events here.
                
                self.zone_state[visitor_id] = {
                    "zone_id": current_zone,
                    "entry_time": now,
                    "last_dwell_emit": now
                }
                
                if current_zone == 'billing_queue':
                    events.append({"type": "BILLING_QUEUE_JOIN", "zone_id": current_zone, "dwell_ms": 0})
                else:
                    events.append({"type": "ZONE_ENTER", "zone_id": current_zone, "dwell_ms": 0})
            else:
                # Check for Dwell Time
                if now - state['last_dwell_emit'] >= 30.0:
                    dwell_ms = int((now - state['entry_time']) * 1000)
                    events.append({"type": "ZONE_DWELL", "zone_id": current_zone, "dwell_ms": dwell_ms})
                    state['last_dwell_emit'] = now

        return events

    def _check_crossing(self, p1: Tuple[int, int], p2: Tuple[int, int]) -> str:
        A = self.line_coords[0]
        B = self.line_coords[1]
        C = p1
        D = p2

        def ccw(A, B, C):
            return (C[1]-A[1]) * (B[0]-A[0]) > (B[1]-A[1]) * (C[0]-A[0])

        intersect = ccw(A, C, D) != ccw(B, C, D) and ccw(A, B, C) != ccw(A, B, D)

        if intersect:
            v_ab = (B[0] - A[0], B[1] - A[1])
            v_cd = (D[0] - C[0], D[1] - C[1])
            cross_product = v_ab[0] * v_cd[1] - v_ab[1] * v_cd[0]
            
            if cross_product > 0:
                return 'ENTRY'
            else:
                return 'EXIT'
        
        return None

    def cleanup_stale(self, active_ids: List[int]):
        stale_ids = set(self.history.keys()) - set(active_ids)
        now = time.time()
        for stale_id in stale_ids:
            del self.history[stale_id]
            # Emit ZONE_EXIT for stale IDs if they were in a zone
            if stale_id in self.zone_state:
                # Optionally emit ZONE_EXIT here, but detecting from `detect.py` would require returning events.
                # Since cleanup_stale doesn't return events, we just clean it up.
                del self.zone_state[stale_id]
