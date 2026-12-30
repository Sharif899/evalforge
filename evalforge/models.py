"""Model runners.

Each runner calls one provider's OpenAI compatible chat completions
endpoint with a key taken only from an environment variable. Keys are
never logged, printed, or stored. Temperature is 0, so runs are as
reproducible as the provider allows.

For the live baseline run in this workspace the keys come from Sherif's
connected accounts through the helper scripts in
~/workspace/custom-connectors/; see scripts/run_baseline.py, which calls
those helpers and feeds the same scoring and storage code below.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


class ModelError(RuntimeError):
    """A model call failed. The message never contains a key."""


@dataclass
class ModelResponse:
    text: str
    latency_ms: float
    prompt_chars: int
    response_chars: int

    @property
    def est_prompt_tokens(self) -> int:
        return max(1, self.prompt_chars // 4)

    @property
    def est_response_tokens(self) -> int:
        return max(1, self.response_chars // 4)


class _HttpChatClient:
    """One chat completions call over HTTPS, redirects refused."""

    def __init__(self, endpoint: str, api_key_env: str, model: str, user_agent: str):
        self.endpoint = endpoint
        self.model = model
        self.user_agent = user_agent
        self.api_key = os.environ.get(api_key_env, "")
        if not self.api_key:
            raise ModelError(
                f"missing API key: set {api_key_env} in the environment"
            )

    def complete(self, prompt: str, system: str | None = None,
                 max_tokens: int = 400, timeout: int = 60) -> ModelResponse:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "User-Agent": self.user_agent,
            },
            method="POST",
        )
        opener = urllib.request.build_opener(_NoRedirect())
        started = time.monotonic()
        try:
            with opener.open(request, timeout=timeout) as response:
                raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise ModelError("provider response too large")
                body = json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read(4096).decode("utf-8", errors="replace")[:300]
            if self.api_key:
                detail = detail.replace(self.api_key, "[redacted]")
            raise ModelError(f"provider returned {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ModelError(f"provider request failed: {exc.reason}") from exc
        latency_ms = (time.monotonic() - started) * 1000.0
        text = body["choices"][0]["message"]["content"] or ""
        return ModelResponse(
            text=text,
            latency_ms=latency_ms,
            prompt_chars=len(prompt) + len(system or ""),
            response_chars=len(text),
        )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ModelError("redirect refused, verify the endpoint")


GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


def gemini_client(model: str = "gemini-3.5-flash-lite") -> _HttpChatClient:
    return _HttpChatClient(
        GEMINI_ENDPOINT, "GEMINI_API_KEY", model, "evalforge/0.1"
    )


def groq_client(model: str = "openai/gpt-oss-120b") -> _HttpChatClient:
    return _HttpChatClient(
        GROQ_ENDPOINT, "GROQ_API_KEY", model, "evalforge/0.1"
    )


MODELS = {
    "gemini-3.5-flash-lite": gemini_client,
    "openai/gpt-oss-120b": groq_client,
    "openai/gpt-oss-20b": groq_client,
}


def get_client(model: str) -> _HttpChatClient:
    """Build the runner for a model name, or raise a clear error."""
    try:
        factory = MODELS[model]
    except KeyError as exc:
        raise ModelError(f"unknown model: {model}") from exc
    return factory(model)
