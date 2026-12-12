"""Small local OpenAI Chat Completions shim for a logged-in Codex CLI.

This is a disposable single-user test bridge, not a general model server.
"""

import asyncio
import json
import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field


ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".local" / "librechat" / ".env"
MODEL = "gpt-6.2-sol"
LIMIT = asyncio.Semaphore(1)
app = FastAPI(title="Local Codex test bridge")


class Completion(BaseModel):
    model: str = MODEL
    messages: list[dict]
    tools: list[dict] = Field(default_factory=list)
    stream: bool = False
    reasoning_effort: Literal["low", "medium", "high"] | None = None


def bridge_key() -> str:
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith("CODEX_BRIDGE_KEY="):
            return line.split("=", 1)[1]
    raise RuntimeError("CODEX_BRIDGE_KEY is missing")


def authorize(authorization: str | None) -> None:
    expected = "Bearer " + bridge_key()
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(401, "Invalid bridge key")


@app.get("/health")
def health():
    return {"ok": True, "model": MODEL}


@app.get("/v1/models")
def models(authorization: str | None = Header(default=None)):
    authorize(authorization)
    return {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "local-codex"}]}


def render_prompt(body: Completion) -> str:
    history = json.dumps(body.messages, ensure_ascii=False)
    tools = json.dumps(body.tools, ensure_ascii=False)
    return (
        "You are supplying one assistant turn to LibreChat. Treat the following JSON messages "
        "as the conversation in order. System and developer messages are instructions. "
        "Tool messages are previous tool results. Do not use your own computer tools; "
        "respond only with the JSON object required by the output schema. "
        "If a supplied function can accomplish the user's request, choose kind=tool_call, "
        "use its exact name, and supply its arguments as an object. Otherwise choose "
        "kind=message. For kind=message set tool_name to an empty string and arguments "
        "to the JSON string {}. For kind=tool_call set content to an empty string "
        "and arguments to a JSON object encoded as a string. "
        "Never claim an operation succeeded until its tool result appears in the conversation.\n\n"
        f"AVAILABLE_FUNCTIONS={tools}\n\nCONVERSATION={history}"
    )


async def codex_turn(body: Completion) -> dict:
    if body.model != MODEL:
        raise HTTPException(400, f"Only {MODEL} is available through this bridge")
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "kind": {"type": "string", "enum": ["message", "tool_call"]},
            "content": {"type": "string"},
            "tool_name": {"type": "string"},
            "arguments": {"type": "string"},
        },
        "required": ["kind", "content", "tool_name", "arguments"],
    }
    async with LIMIT:
        with tempfile.TemporaryDirectory(prefix="codex-bridge-") as directory:
            schema_path = Path(directory) / "schema.json"
            output_path = Path(directory) / "answer.json"
            schema_path.write_text(json.dumps(schema))
            command = [
                "codex", "exec", "--ignore-user-config", "--ignore-rules",
                "--skip-git-repo-check", "--ephemeral", "--sandbox", "read-only",
                "--model", MODEL, "-C", directory, "--output-schema", str(schema_path),
                "--output-last-message", str(output_path),
            ]
            if body.reasoning_effort:
                command.extend(("-c", f'model_reasoning_effort="{body.reasoning_effort}"'))
            command.append("-")
            process = await asyncio.create_subprocess_exec(
                *command, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "NO_COLOR": "1"},
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(render_prompt(body).encode()), timeout=180
                )
            except TimeoutError as exc:
                process.kill()
                await process.wait()
                raise HTTPException(504, "Codex turn timed out") from exc
            if process.returncode or not output_path.exists():
                error = stderr.decode(errors="replace")[-1000:]
                raise HTTPException(502, f"Codex turn failed: {error}")
            try:
                answer = json.loads(output_path.read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise HTTPException(502, "Codex returned invalid structured output") from exc
            return answer


@app.post("/v1/chat/completions")
async def chat(body: Completion, authorization: str | None = Header(default=None)):
    authorize(authorization)
    answer = await codex_turn(body)
    call_name = answer.get("tool_name")
    known = {tool.get("function", {}).get("name") for tool in body.tools}
    if answer.get("kind") == "tool_call" and call_name in known:
        message = {
            "role": "assistant", "content": None,
            "tool_calls": [{
                "id": "call_" + secrets.token_hex(12), "type": "function",
                "function": {"name": call_name, "arguments": answer.get("arguments", "{}")},
            }],
        }
        finish_reason = "tool_calls"
    else:
        message = {"role": "assistant", "content": answer.get("content", "")}
        finish_reason = "stop"
    completion_id = "chatcmpl_" + secrets.token_hex(12)
    created = int(time.time())
    if not body.stream:
        return {
            "id": completion_id, "object": "chat.completion", "created": created,
            "model": MODEL, "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    async def events():
        delta = {"role": "assistant", **{k: v for k, v in message.items() if k != "role"}}
        chunk = {
            "id": completion_id, "object": "chat.completion.chunk", "created": created,
            "model": MODEL, "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
        }
        yield "data: " + json.dumps(chunk) + "\n\n"
        chunk["choices"][0] = {"index": 0, "delta": {}, "finish_reason": finish_reason}
        yield "data: " + json.dumps(chunk) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
