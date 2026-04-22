# Store Intelligence System

An end-to-end computer vision and analytics platform that transforms raw CCTV footage into actionable retail intelligence. Designed to be performant, edge-capable, and strictly compliant with production standards.

## 🚀 System Architecture

1. **Detection Pipeline (`pipeline/`)**: 
   - Utilizes YOLOv8 for sub-millisecond bounding box inference and ByteTrack for robust, overlapping Identity tracking.
   - Evaluates spatial boundaries locally using OpenCV cross-product logic (`cv2.pointPolygonTest`).
   - Emits lightweight, idempotent JSON events (`ENTRY`, `ZONE_ENTER`, `BILLING_QUEUE_JOIN`, `ZONE_DWELL`).
2. **Intelligence API (`app/`)**: 
   - A modular FastAPI backend utilizing SQLAlchemy (SQLite/PostgreSQL) and Pydantic for rigid schema validation.
   - Computes deterministic analytics (conversion rates via POS timestamp correlation, heatmaps, and funnel drop-offs) securely and asynchronously.

## 🛠 Features Implemented

*   **Idempotent Ingestion**: Handles network glitches and overlapping batches cleanly via `event_id` database constraints.
*   **Structured Logging**: Injects custom middleware into FastAPI to format all API responses with `trace_id` and `latency_ms`.
*   **POS Correlation**: Cross-references physical `billing` zone events against an external `pos_transactions.csv` within strict 5-minute temporal windows.
*   **Strict Funnel States**: Eliminates double-counting and looping by enforcing a sequential progression state-machine (`ENTRY → ZONE → BILLING → PURCHASE`).
*   **Automated Anomaly Detection**: Monitors streams for dead zones (>30 min inactivity), queue spikes, and drastic conversion drop-offs against baselines.
*   **High-Coverage Testing**: Tested meticulously (>70%) against zero-division edge cases, `is_staff` exclusions, and re-entry duplications.

## 📦 Deployment (Dockerized)

The entire application stack (API & Database) is containerized for instant deployment.

```bash
# Boot the FastAPI backend and persistent SQLite volume
docker compose up --build
```

Access the interactive API dashboard instantly at: `http://localhost:8000/docs`

## 🧪 Testing

```bash
# Run the Pytest suite covering analytics and ingestion bounds
pytest tests/
```

## 📖 Documentation

For deep architectural context, tradeoffs, and AI-collaboration insights, refer to the `/docs/` directory:
- [System Design Document](docs/DESIGN.md)
- [Architectural Choices & Tradeoffs](docs/CHOICES.md)
- [Senior Engineering Review](docs/SYSTEM_REVIEW.md)
