import logging
import json
import time
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .database import engine
from .models import Base
from .ingestion import router as ingestion_router
from .metrics import router as metrics_router
from .funnel import router as funnel_router
from .anomalies import router as anomalies_router
from .health import router as health_router
from .heatmap import router as heatmap_router

# Initialize database
Base.metadata.create_all(bind=engine)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(title="Store Intelligence API", version="1.0.0")

@app.middleware("http")
async def structured_logging_middleware(request: Request, call_next):
    trace_id = str(uuid.uuid4())
    start_time = time.time()
    
    response = await call_next(request)
    
    latency_ms = round((time.time() - start_time) * 1000, 2)
    log_data = {
        "trace_id": trace_id,
        "endpoint": request.url.path,
        "method": request.method,
        "status_code": response.status_code,
        "latency_ms": latency_ms
    }
    logging.info(json.dumps(log_data))
    return response

app.include_router(ingestion_router)
app.include_router(metrics_router)
app.include_router(funnel_router)
app.include_router(anomalies_router)
app.include_router(health_router)
app.include_router(heatmap_router)

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logging.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})

@app.get("/")
def root():
    return {"message": "Store Intelligence API is running"}
