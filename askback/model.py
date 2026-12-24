from __future__ import annotations

import json
import urllib.error
import urllib.request

from .core import Ask


def chat(base: str, model: str, key: str = "") -> Ask:
    """Any server with an OpenAI-style /chat/completions address, local ones included."""
    def ask(text: str) -> str:
        body = json.dumps({"model": model, "messages": [{"role": "user", "content": text}]}).encode()
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        request = urllib.request.Request(base.rstrip("/") + "/chat/completions", body, headers)
        try:
            with urllib.request.urlopen(request, timeout=180) as r:
                return json.load(r)["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as e:
            raise ValueError(f"the model server answered {e.code} {e.reason}") from None
        except OSError as e:
            raise ValueError(f"cannot reach the model server at {base}: {e}") from None
        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
            raise ValueError("the model server's reply was not in the expected form") from None
    return ask
