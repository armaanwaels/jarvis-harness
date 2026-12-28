"""Model adapters. A model is anything with `name` and `complete(messages) -> (text, usage)`.

    MockModel    replays a script; used by the tests, including the ones that play a hostile model
    LocalModel   a server on this machine that speaks the OpenAI chat format (Ollama, LM Studio, llama.cpp, MLX)

LocalModel has no network code of its own. It hands a URL and a body to egress.post_json, which refuses any host
that is not this machine.
"""

from __future__ import annotations

import json

from . import egress


class ModelError(Exception):
    """The model could not be reached or answered in a shape the adapter does not understand."""


class MockModel:
    name = "mock"

    def __init__(self, script):
        self._script = list(script)
        self.calls = []

    def complete(self, messages):
        self.calls.append([dict(m) for m in messages])
        if not self._script:
            raise ModelError("mock script ran out")
        step = self._script.pop(0)
        text = step(messages) if callable(step) else step
        return text, {"gen_ai.usage.input_tokens": None, "gen_ai.usage.output_tokens": None}


class LocalModel:
    def __init__(self, base_url: str, model: str, timeout: float = 300.0, temperature: float = 0.0):
        self.base_url = base_url.rstrip("/")
        self.name = model
        self.timeout = timeout
        self.temperature = temperature
        egress.check_url(self.base_url + "/v1/chat/completions")     # refuse a non-local server at construction

    def complete(self, messages):
        body = json.dumps({"model": self.name, "messages": messages, "stream": False,
                           "temperature": self.temperature}).encode()
        try:
            raw = egress.post_json(self.base_url + "/v1/chat/completions", body, timeout=self.timeout)
            reply = json.loads(raw)
            text = reply["choices"][0]["message"]["content"]
        except egress.EgressRefused:
            raise
        except (OSError, ValueError, KeyError, IndexError, TypeError) as err:
            raise ModelError(f"local model call failed: {type(err).__name__}") from None
        usage = reply.get("usage") or {}
        return text or "", {
            "gen_ai.usage.input_tokens": usage.get("prompt_tokens"),
            "gen_ai.usage.output_tokens": usage.get("completion_tokens"),
        }
