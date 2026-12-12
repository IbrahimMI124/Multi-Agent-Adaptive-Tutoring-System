"""Model boundary for assessment; never includes learner profiles in grading."""
import json
from typing import Protocol

import httpx


class AssessmentModel(Protocol):
    def generate(self, instruction: str, payload: dict, schema: dict) -> str: ...


class ModelUnavailable(Exception):
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


class ChatCompletionsModel:
    def __init__(self, base_url: str, model: str, key: str, timeout: float = 150):
        self.url = base_url.rstrip('/') + '/chat/completions'
        self.model, self.key, self.timeout = model, key, timeout

    def generate(self, instruction: str, payload: dict, schema: dict) -> str:
        try:
            response = httpx.post(self.url, headers={'Authorization': f'Bearer {self.key}'}, timeout=self.timeout,
                json={'model': self.model, 'stream': False, 'messages': [
                    {'role': 'system', 'content': instruction + '\nReturn only JSON matching this schema: ' + json.dumps(schema)},
                    {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)},
                ]})
            response.raise_for_status()
            value = response.json()['choices'][0]['message']['content']
            if not isinstance(value, str) or not value.strip():
                raise ValueError('Empty model output')
            return value
        except httpx.TimeoutException as exc:
            raise TimeoutError from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise ModelUnavailable('Assessment model request failed.', status in (408, 429) or status >= 500) from exc
        except httpx.RequestError as exc:
            raise ModelUnavailable('Assessment model is unavailable.') from exc
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError('Invalid model response') from exc
