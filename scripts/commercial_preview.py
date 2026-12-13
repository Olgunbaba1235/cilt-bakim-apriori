"""Isolated loopback landing preview for the commercial browser smoke test."""

from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
API = "http://127.0.0.1:18006"
LANDING = Path(__file__).resolve().parents[1] / "landing" / "index.html"


@app.get("/tanitim")
def landing():
    return FileResponse(LANDING, media_type="text/html")


@app.get("/api/planlar")
async def plans():
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        result = await client.get(API + "/planlar")
    return Response(result.content, status_code=result.status_code, media_type="application/json")


@app.post("/api/demo-talebi")
async def demo(request: Request):
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > 16 * 1024:
            raise HTTPException(413)
        body.extend(part)
    async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
        result = await client.post(API + "/demo-talebi", content=bytes(body), headers={"Content-Type": "application/json"})
    return Response(result.content, status_code=result.status_code, media_type="application/json")
