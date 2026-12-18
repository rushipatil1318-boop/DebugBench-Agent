"""Collect the same reply and token fields from Ollama and hosted chat models."""

import json
import math
import os
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx


@dataclass
class Reply:
    text: str
    input_tokens: int | None
    output_tokens: int | None


class Chat:
    def __init__(self, backend, require_tool=False):
        self.require_tool = require_tool
        self.backend = backend
        self.local = backend == "ollama"
        if backend not in ("ollama", "api"):
            raise ValueError(f"Unknown backend {backend}")
        self.model = (
            os.getenv("OLLAMA_MODEL", "qwen2.5-coder:1.5b")
            if self.local
            else os.getenv("API_MODEL")
        )
        self.base = (
            os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
            if self.local
            else os.getenv("API_BASE", "https://api.openai.com/v1")
        ).rstrip("/")
        url = urlparse(self.base)
        if url.username or url.password or url.query or url.fragment or not url.hostname:
            raise ValueError("Use a base URL without credentials or query parameters")
        if self.local and url.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Only loopback Ollama servers are supported")
        if not self.local and (url.scheme != "https" or not self.model or not os.getenv("API_KEY")):
            raise ValueError("API runs need HTTPS, API_MODEL and API_KEY")
        self.rates = self.pricing()

    def pricing(self):
        if self.local:
            return (0.0, 0.0)
        values = [os.getenv(f"API_{side}_USD_PER_MILLION") for side in ("INPUT", "OUTPUT")]
        if not all(values):
            return None
        rates = tuple(map(float, values))
        if not all(math.isfinite(x) and x >= 0 for x in rates):
            raise ValueError("Invalid API prices")
        return rates

    def cost(self, sent, received):
        """Leave costs unknown when a provider omits usage or prices are missing."""
        if not self.rates or None in (sent, received):
            return None
        return round((sent * self.rates[0] + received * self.rates[1]) / 1e6, 8)

    def complete(self, messages, schema=None):
        body = dict(model=self.model, messages=messages, stream=False)
        headers = {}
        if self.local:
            path = "/api/chat"
            body.update(
                format=schema or "json",
                options=dict(temperature=0, seed=42, num_ctx=8192, num_predict=800, num_thread=4),
            )
        else:
            path = "/chat/completions"
            key = os.environ["API_KEY"]
            headers = (
                {"api-key": key}
                if os.getenv("API_AUTH") == "api-key"
                else {"Authorization": f"Bearer {key}"}
            )
            body.update(response_format={"type": "json_object"}, max_completion_tokens=1200)
            if schema:
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "first_tool", "schema": schema},
                }
        response = httpx.post(
            self.base + path, headers=headers, json=body, timeout=180, trust_env=not self.local
        )
        if not response.is_success:
            raise RuntimeError(f"{self.backend} HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError("Provider returned a non-JSON response") from exc
        if not isinstance(data, dict) or (not self.local and not data.get("choices")):
            raise RuntimeError("Provider returned no completion")
        if self.local:
            return Reply(
                data["message"]["content"], data.get("prompt_eval_count"), data.get("eval_count")
            )
        usage = data.get("usage") or {}
        return Reply(
            data["choices"][0]["message"]["content"] or "",
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )


def action(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj
