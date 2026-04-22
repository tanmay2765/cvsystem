# Store Intelligence: Architecture & Design

This document outlines the architecture, data flow, and core engineering decisions behind the Store Intelligence System. The system processes raw CCTV footage into actionable retail analytics (unique visitors, dwell times, conversion funnels) using a decoupled edge-to-cloud design.

## Architecture Overview

The system is split into two primary domains:

1. **Edge Pipeline (`pipeline/`)**: A computer vision module utilizing YOLOv8 and ByteTrack. It handles frame ingestion, bounding box tracking, and spatial logic (line intersections, polygon zone checks). It maintains minimal state and acts strictly as an event emitter.
2. **Backend Services (`app/`)**: A containerized FastAPI application backed by SQLAlchemy. It handles batch ingestion, enforces schema validity via Pydantic, guarantees idempotency, and serves aggregated analytics endpoints.

By decoupling the GPU-heavy inference from the data layer, the architecture allows the backend to scale independently of the camera hardware footprint.

## Data Flow

1. **Inference**: OpenCV decodes the RTSP stream/video file. YOLOv8 generates bounding boxes. A tracking algorithm assigns temporal IDs.
2. **Spatial Logic**: Every frame, the `TrackerState` evaluates visitor centroids against cross-product line definitions and OpenCV `pointPolygonTest` boundaries loaded from a localized `store_layout.json`.
3. **Event Emission**: State transitions trigger structured events (`ENTRY`, `ZONE_ENTER`, `ZONE_DWELL`, etc.). Events are tagged with standard ISO timestamps and unique UUIDs.
4. **Ingestion**: The pipeline POSTs batch arrays to the FastAPI `/events/ingest` endpoint. Pydantic validates the schema strictly. SQLAlchemy enforces an `event_id` unique constraint to handle network retries cleanly without database duplication.
5. **Analytics**: Consumers hit metrics and funnel endpoints. Aggregation occurs dynamically—calculating unique visitors and drop-offs while safely filtering out events flagged as `is_staff`.

## Key Tradeoffs

* **SQLite vs. Postgres (MVP Phase)**: We opted for SQLite to eliminate infrastructure overhead during the prototyping phase. While this sacrifices concurrent write scaling, the API's batch ingestion design mitigates immediate lock contention. Migration to PostgreSQL is trivial via SQLAlchemy when load demands it.
* **In-Memory Funnel vs. SQL Window Functions**: Computing strict sequential funnel drop-offs (e.g., `ENTRY` -> `ZONE` -> `BILLING` -> `PURCHASE`) via pure SQL CTEs is notoriously complex and difficult to maintain. Instead, we query the required columns, ordered by timestamp, and execute a deterministic state machine in Python. This trades a slight increase in API memory usage for massively improved readability and lower database CPU strain.
* **Edge Layout Configuration**: Store polygon boundaries are defined in a localized JSON (`store_layout.json`) loaded directly by the pipeline tracker. We traded centralized management for performance; pulling zone data over the network per-frame would have introduced unacceptable latency to the inference loop.

## AI-Assisted Decisions

To accelerate development, I utilized an AI pair-programmer. However, treating the AI as an advisor rather than a crutch was critical to maintaining system integrity.

**Where AI Helped:**
* **Boilerplate & Tooling**: I used AI to rapidly scaffold the FastAPI CRUD layers, SQLAlchemy models, and the `docker-compose` configuration. This saved hours of manual typing for standard infrastructure setup.
* **Vector Mathematics**: I offloaded the line-intersection logic in the tracker to AI. It correctly identified that standard cross-product Counter-Clockwise (CCW) vector math was the most efficient way to determine entry/exit directions across a coordinate line.

**Where I Disagreed:**
* **Event Schema Bloat**: The AI initially proposed emitting heavy, nested JSON arrays containing the visitor's full coordinate history over the wire. I rejected this design. Instead, I enforced a flat, strict schema (`event_id`, `visitor_id`, `zone_id`, `dwell_ms`) to minimize payload size and optimize indexing downstream.
* **Funnel Computations**: The AI heavily pushed for executing the funnel analytics entirely within the database using advanced SQL. I vetoed this approach. Given the early stage of the schema, embedding business logic into complex SQL makes debugging a nightmare. I guided the implementation toward a cleaner Python-based state machine that ensures strict sequence integrity while keeping the database queries simple and fast.
