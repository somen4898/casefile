"""Local Ollama over the standard library. Free to run."""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

URL = "http://localhost:11434"


class Unreachable(Exception):
    pass


@dataclass
class Reply:
    text: str
    tokens_in: int
    tokens_out: int
    seconds: float


class Ollama:
    def __init__(self, model: str, temperature: float = 0):
        self._model, self._temperature = model, temperature

    def complete(self, system: str, prompt: str, schema: dict | None = None) -> Reply:
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self._temperature,
                "seed": 0,
                # Ollama defaults to a small window and silently cuts the start of longer prompts.
                "num_ctx": 16384,
                # The model can loop forever; a cut answer is invalid JSON and gets the retry.
                "num_predict": 2000,
            },
        }
        if self._model.startswith("qwen"):
            body["think"] = False  # gemma3 has no thinking mode to switch off
        if schema:
            body["format"] = schema
        request = urllib.request.Request(
            f"{URL}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as error:
            # Ollama answered, for example that the model is not installed.
            raise ValueError(f"Ollama refused the request: {error.read().decode()}") from error
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            raise Unreachable(f"Ollama is not reachable at {URL}: {error}") from error
        return Reply(
            answer["message"]["content"],
            answer.get("prompt_eval_count", 0),
            answer["eval_count"],
            time.monotonic() - start,
        )
