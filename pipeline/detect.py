import argparse
import cv2
from ultralytics import YOLO
from tracker import TrackerState
from emit import EventEmitter

def parse_args():
    parser = argparse.ArgumentParser(description="CCTV Video Processing Pipeline")
    parser.add_argument("--source", type=str, required=True, help="Path to video file or RTSP stream")
    parser.add_argument("--model", type=str, default="yolov8n.pt", help="YOLOv8 model weights")
    parser.add_argument("--layout", type=str, default="store_layout.json", help="Path to store layout JSON")
    parser.add_argument("--output", type=str, default="events.jsonl", help="Output file for structured events")
    parser.add_argument("--show", action="store_true", help="Display video with annotations")
    return parser.parse_args()

def main():
    args = parse_args()

    # Initialize YOLOv8 model
    model = YOLO(args.model)

    # Initialize Tracker State & EventEmitter
    tracker = TrackerState(layout_path=args.layout)
    emitter = EventEmitter(output_file=args.output)

    # Open video source
    cap = cv2.VideoCapture(args.source)
    if not cap.isOpened():
        print(f"Error: Cannot open video source {args.source}")
        return

    print(f"Starting pipeline on {args.source}")
    
    frame_count = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        # Run inference and tracking
        # persist=True ensures ByteTrack/DeepSORT tracks across frames
        results = model.track(frame, persist=True, classes=[0], verbose=False) # class 0 is 'person'

        active_ids = []
        
        if results and results[0].boxes:
            boxes = results[0].boxes
            
            # Check if tracking IDs are available
            if boxes.id is not None:
                track_ids = boxes.id.int().cpu().tolist()
                bboxes = boxes.xyxy.cpu().tolist()
                confidences = boxes.conf.cpu().tolist()
                
                for track_id, bbox, conf in zip(track_ids, bboxes, confidences):
                    active_ids.append(track_id)
                    
                    # Update tracker state and check for line crossing and zones
                    events = tracker.update(track_id, bbox)
                    
                    for event in events:
                        emitter.emit(
                            event_type=event["type"],
                            visitor_id=str(track_id),
                            confidence=conf,
                            zone_id=event.get("zone_id", "main"),
                            dwell_ms=event.get("dwell_ms", 0),
                            metadata={
                                "frame": frame_count,
                                "bbox": bbox
                            }
                        )
                        
                # Cleanup stale tracks
                tracker.cleanup_stale(active_ids)

        if args.show:
            # Visualize the line
            if hasattr(tracker, 'line_coords') and tracker.line_coords:
                cv2.line(frame, tracker.line_coords[0], tracker.line_coords[1], (0, 255, 0), 2)
            
            # Visualize zones
            if hasattr(tracker, 'zones'):
                for z_id, polygon in tracker.zones.items():
                    cv2.polylines(frame, [polygon], True, (255, 0, 0), 2)
            
            # Visualize tracking
            annotated_frame = results[0].plot() if results else frame
            cv2.imshow("CCTV Pipeline", annotated_frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
                
        frame_count += 1

    cap.release()
    if args.show:
        cv2.destroyAllWindows()
    print("Processing complete.")

if __name__ == "__main__":
    main()
