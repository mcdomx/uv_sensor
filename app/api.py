import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from app.display import start_display
from app.sensor import get_state, start_sensor, subscribe, unsubscribe


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_sensor()
    try:
        start_display()
    except Exception:
        logging.exception("LCD display failed to start; continuing without it")
    yield


app = FastAPI(title="UV Sensor API", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/uv/latest")
async def uv_latest() -> dict:
    data = get_state()
    if data is None:
        raise HTTPException(status_code=503, detail="No sensor reading yet")
    return data


async def _sse_generator() -> AsyncGenerator[str, None]:
    loop = asyncio.get_event_loop()
    queue = subscribe(loop)
    try:
        while True:
            reading = await queue.get()
            yield f"data: {json.dumps(reading)}\n\n"
    except asyncio.CancelledError:
        pass
    finally:
        unsubscribe(loop, queue)


@app.get("/uv/stream")
async def uv_stream() -> StreamingResponse:
    return StreamingResponse(_sse_generator(), media_type="text/event-stream")
