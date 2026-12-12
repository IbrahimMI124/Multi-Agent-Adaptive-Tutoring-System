"""Proxy LibreChat's bridge requests through a shared local Unix socket."""

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

SOCKET = "/bridge/codex.sock"
app = FastAPI()


@app.api_route("/v1/{path:path}", methods=["GET", "POST"])
async def forward(path: str, request: Request):
    headers = {k: v for k, v in request.headers.items() if k in ("authorization", "content-type")}
    async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=SOCKET), timeout=210) as client:
        try:
            upstream = await client.request(
                request.method, f"http://bridge/v1/{path}", headers=headers, content=await request.body()
            )
        except httpx.RequestError:
            return JSONResponse(
                {"error": {"message": "The local Codex bridge is unavailable. Check the user service."}},
                status_code=503,
            )

    # The Codex adapter emits SSE only after the CLI turn finishes.
    return Response(upstream.content, upstream.status_code, media_type=upstream.headers.get("content-type"))
