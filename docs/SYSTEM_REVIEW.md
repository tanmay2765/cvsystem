# Senior Engineering Review: Store Intelligence System

As a senior reviewer evaluating this hiring challenge, I’m looking past the fact that the code *runs*. I’m looking for how it breaks under production stress, architectural foresight, and defensive programming.

Here is my brutally honest evaluation of your system.

---

## 1. Scalability Issues (Critical Failures)

### **The "OOM Timebomb" in Analytics**
Your decision to compute funnel logic and conversion rates in Python memory (`raw_events = db.query(...).all()`) is clean, but it is a **catastrophic scalability flaw**. 
If a store operates for a year and generates 2 million events, your `GET /analytics/funnel` endpoint will attempt to serialize 2 million rows into Python objects in memory on every single page load. Your FastAPI container will instantly run out of memory (OOM) and crash. 
*   *Note:* Python state-machines are great for stream processing (e.g., Kafka/Redis consumers), but pulling the entire history table into RAM via a REST GET request is a hard fail.

### **Database Write Locks**
You used SQLite mounted on a Docker volume. SQLite enforces database-level locks on writes. Because your `POST /events/ingest` endpoint processes bulk inserts synchronously, a burst of heavy foot-traffic will lock the database, causing all your `GET` dashboards to time out and fail. 

---

## 2. Edge Case & Logic Failures

### **The "Infinite Session" Bug**
Your funnel state (`visitor_stages`) does not respect time boundaries. If a unique visitor triggers an `ENTRY` in January, leaves, and comes back in December to buy a coffee (`PURCHASE`), your system counts that as a successful funnel conversion. Analytics *must* be scoped to sessions or distinct date ranges.

### **Computer Vision "Identity Switches"**
In `tracker.py`, you tie the entire session funnel to the `track_id` assigned by YOLO/ByteTrack. ByteTrack loses identities easily when people cross paths or step behind a shelf (Identity Switches). When the tracker assigns them a new ID, your funnel logic assumes the original person dropped off, and a brand new person magically appeared in the billing zone.

### **Zone Overlaps**
In `tracker.py`, your zone detection loops through polygons and `break`s on the first match. If an edge case occurs where zones physically overlap in `store_layout.json`, the system behaves non-deterministically based on the dictionary key ordering, silently missing events.

---

## 3. Weak Design Decisions

### **Synchronous DB calls in Async FastAPI**
You paired an asynchronous framework (FastAPI) with a synchronous SQLAlchemy setup. Every time your app queries the database, the entire FastAPI event loop freezes for all other users. You aren't actually getting any of the concurrency benefits of FastAPI.

### **Hardcoded Infrastructure**
You hardcoded `sqlite:///./events.db` directly into `database.py`. A 12-factor production application should *always* read its database connection strings from Environment Variables, allowing ops to instantly swap out SQLite for Postgres without touching code.

---

## 4. Quick Wins: Maximum Score Boost for Minimal Effort

If you want to boost your score drastically before submitting, implement these **high-ROI, low-effort fixes**:

### 1. Add Date Boundaries (Fixes Infinite Sessions & delays OOM)
Add `start_date` and `end_date` query parameters to your `/metrics` and `/funnel` endpoints. Apply `.filter(Event.timestamp >= start_date, Event.timestamp <= end_date)`. 
*   *Why:* This proves to the reviewer you understand that analytics are temporal, and bounding the query drastically reduces the risk of in-memory crashes.

### 2. Parameterize the Database Configuration
Replace the hardcoded SQLite string with `os.getenv("DATABASE_URL", "sqlite:///./events.db")`.
*   *Why:* Shows you understand 12-factor app deployment and prepares the system for a production PostgreSQL switch.

### 3. Add Pagination / Limits
In the funnel query, add a hard limit (e.g., `.limit(10000)`) or clearly comment `# TODO: Refactor to batch processing or materialized views for production scale`. 
*   *Why:* Acknowledging a tech-debt limitation proactively is often just as good as fixing it in a time-boxed hiring challenge.

### 4. Background Tasks for Ingestion
Wrap the `db.bulk_save_objects()` call inside FastAPI's native `BackgroundTasks`. 
*   *Why:* This immediately frees up the `POST` endpoint to return a `202 Accepted` instantly to the camera pipeline, ensuring network latency doesn't bottleneck the edge hardware. It takes 3 lines of code to implement.
