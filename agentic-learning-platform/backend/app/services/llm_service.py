"""Small JSON-generation interface for workers and the local workbench."""

import json
from typing import Protocol

import httpx


class StructuredModel(Protocol):
    def generate(self, instruction: str, data: dict, schema: dict) -> str: ...


class ModelUnavailable(Exception):
    def __init__(self, message: str, *, retryable: bool):
        super().__init__(message)
        self.retryable = retryable


class ChatCompletionsModel:
    def __init__(
        self, base_url: str, model: str, api_key: str, *, timeout: float,
        reasoning_effort: str | None = None,
    ):
        self.endpoint = f"{base_url.rstrip('/')}/chat/completions"
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort

    def generate(self, instruction: str, data: dict, schema: dict) -> str:
        body = {"model": self.model, "stream": False, "messages": [
            {"role": "system", "content": (
                f"{instruction}\nReturn one JSON object matching this schema, without Markdown.\n"
                f"{json.dumps(schema, separators=(',', ':'))}"
            )},
            {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
        ]}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        try:
            response = httpx.post(
                self.endpoint, headers={"Authorization": f"Bearer {self.api_key}"}, timeout=self.timeout,
                json=body,
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise TimeoutError("Planner model timed out") from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise ModelUnavailable(
                "Planner model endpoint could not complete the request.",
                retryable=status in (408, 429) or status >= 500,
            ) from exc
        except httpx.RequestError as exc:
            raise ModelUnavailable("Planner model endpoint is unavailable.", retryable=True) from exc

        try:
            message = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError("Planner model returned an invalid completion") from exc
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Planner model returned no structured content")
        return message
