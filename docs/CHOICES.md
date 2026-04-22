# Engineering Choices & Tradeoffs

This document outlines the deep reasoning behind three of the most critical architectural decisions made during the development of the Store Intelligence System. It details the alternatives considered, the initial direction suggested by AI tooling, and the defensible logic behind the final implementation.

---

## 1. Detection & Tracking Model Choice

**Options Considered:**
*   **MediaPipe:** Extremely fast, CPU-friendly, but struggles heavily with multi-person tracking and occlusion in crowded CCTV feeds.
*   **Detectron2 / Mask R-CNN:** State-of-the-art accuracy with instance segmentation, capable of perfectly outlining overlapping shoppers. 
*   **YOLOv8 + ByteTrack:** A modern, single-stage object detector paired with a lightweight tracking algorithm.

**What AI Suggested:**
The AI initially pushed for a heavy framework like Detectron2. It argued that for retail analytics, precision is paramount, and instance segmentation would perfectly resolve overlapping visitors in tight aisles.

**What I Chose and Why:**
I chose **YOLOv8 paired with ByteTrack** and explicitly rejected the AI's recommendation for Detectron2. While Mask R-CNN offers superior occlusion handling, it introduces unacceptable inference latency for a real-time edge node unless backed by highly specialized, expensive GPUs. Deploying that at scale across hundreds of retail stores destroys unit economics. 

YOLOv8 strikes the optimal balance between precision and inference speed. By coupling it with ByteTrack—which relies on bounding box overlap (IoU) rather than computationally expensive Re-ID feature extraction—the pipeline can maintain a real-time throughput (30+ FPS) on mid-range hardware. We trade a fractional percentage of accuracy in extreme occlusion scenarios for massive hardware cost savings and latency reduction.

---

## 2. Event Schema Design

**Options Considered:**
*   **Coordinate Firehose:** Emitting `(X, Y)` centroid coordinates over the network for every visitor, every frame.
*   **Monolithic Session Record:** Caching the visitor's entire journey in pipeline memory and emitting a single massive payload when they exit the camera frame.
*   **Discrete State-Transition Schema:** Emitting lightweight, flat JSON events only when specific logical conditions are met (`ENTRY`, `ZONE_ENTER`).

**What AI Suggested:**
The AI suggested building the Coordinate Firehose. Its rationale was that capturing raw per-frame coordinates maximizes flexibility, allowing the backend to arbitrarily draw heatmaps or replay paths retrospectively.

**What I Chose and Why:**
I firmly vetoed the firehose approach and implemented the **Discrete State-Transition Schema**. 
Emitting raw coordinates at 30 FPS for dozens of shoppers simultaneously generates an unsustainable volume of network I/O and creates a catastrophic database storage burden. Furthermore, it forces the backend API to perform heavy spatial mathematics just to answer basic questions, entirely defeating the purpose of having an edge computing node.

Instead, I pushed the spatial boundary calculations (OpenCV's `pointPolygonTest`) to the edge. The pipeline now only emits lightweight flat JSON schemas (`event_id`, `visitor_id`, `zone_id`, `dwell_ms`) strictly when a state transition occurs. This reduces bandwidth consumption by orders of magnitude and guarantees that backend metrics queries remain `O(1)` or simple aggregations, rather than forcing the database to parse massive time-series coordinate streams.

---

## 3. API & Database Architecture

**Options Considered:**
*   **Monolithic Django:** Excellent "batteries included" ORM, but carries significant overhead for a system that acts primarily as a high-throughput ingestion endpoint.
*   **Node.js / Express with MongoDB:** Highly asynchronous, schema-less, and fast to prototype.
*   **FastAPI with SQLAlchemy and Pydantic:** Strict type-hinting, async-capable, and inherently relational.

**What AI Suggested:**
The AI strongly recommended the Node.js and MongoDB stack. It argued that the schema-less nature of a NoSQL document store would allow us to rapidly ingest arbitrary, evolving event metadata without needing to run database migrations.

**What I Chose and Why:**
I overrode the AI and built the API using **FastAPI with SQLAlchemy and Pydantic**. 
I strongly disagreed with the AI's push for a schema-less NoSQL database. Retail analytics and funnel metrics inherently require strict, uniform data schemas for reliable mathematical aggregation. If the edge pipeline unexpectedly sends a malformed event or a string instead of a float for a confidence score, MongoDB will silently ingest it, which will eventually corrupt and break downstream funnel calculations.

By using FastAPI and Pydantic, we enforce rigorous, automatic schema validation at the HTTP boundary—the API instantly rejects malformed events with a `422 Unprocessable Entity` before they ever touch the persistence layer. Furthermore, choosing SQLAlchemy (relational) over NoSQL was a deliberate long-term play: while we are using SQLite for the MVP, relational warehouses (like PostgreSQL) are structurally superior to document stores when executing complex, multi-stage SQL aggregations (like computing conversion drop-off percentages).
