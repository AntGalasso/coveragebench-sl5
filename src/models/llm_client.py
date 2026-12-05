"""LLM client wrapper with deterministic mock mode for CoverageBench-SL5.

The mock is a placeholder generator: it must never look like ground truth, so it
emits neutral categories, no SL5 control identifiers (knowledge.md §4 forbids
inventing them) and a `mock: true` marker on every threat. Results produced from
it are never reportable.

Non-mock providers fail loudly when the key, SDK or endpoint is missing: there is
no fallback to mock (knowledge.md §1.5).
"""

from __future__ import annotations

import hashlib
import json
import os
import random
from typing import Any, Dict, List, Optional


# Deliberately NOT RAND category names: the mock must not imitate the ground truth.
_DEFAULT_THREAT_CATEGORIES = ["Mock category A", "Mock category B"]

_LEVELS = ["nation-state", "insider", "criminal", "script-kiddie"]


class LLMClient:
    """Thin wrapper around LLM providers with a deterministic mock mode."""

    def __init__(
        self,
        provider: str = "mock",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        seed: int = 42,
        temperature: float = 0.0,
        responses: Any = None,
        **kwargs: Any,
    ) -> None:
        if provider not in {"mock", "openai", "anthropic", "local"}:
            raise ValueError(f"Unknown provider: {provider!r}")
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.seed = int(seed)
        self.temperature = float(temperature)
        self.responses = responses
        self.kwargs = dict(kwargs)

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"

    @classmethod
    def mock(cls, seed: int = 42, responses: Any = None) -> "LLMClient":
        return cls(provider="mock", seed=seed, responses=responses)

    # ------------------------------------------------------------------ #
    def complete(
        self,
        prompt: Any,
        *,
        system: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: Optional[float] = None,
    ) -> str:
        temp = self.temperature if temperature is None else float(temperature)
        text_prompt = "" if prompt is None else str(prompt)
        full_text = text_prompt
        if system is not None:
            full_text = str(system) + "\n" + full_text

        if self.provider == "mock":
            return self._mock_complete(full_text, max_tokens=max_tokens, temperature=temp)

        if self.provider == "openai":
            return self._openai_complete(full_text, system=system, max_tokens=max_tokens, temperature=temp)
        if self.provider == "anthropic":
            return self._anthropic_complete(full_text, system=system, max_tokens=max_tokens, temperature=temp)
        if self.provider == "local":
            return self._local_complete(full_text, system=system, max_tokens=max_tokens, temperature=temp)
        raise RuntimeError(f"Unsupported provider: {self.provider!r}")

    def chat(
        self,
        messages: Any,
        *,
        max_tokens: int = 1024,
        temperature: Optional[float] = None,
    ) -> str:
        system = None
        parts: List[str] = []
        if isinstance(messages, (list, tuple)):
            for m in messages:
                if isinstance(m, dict):
                    role = m.get("role", "")
                    content = m.get("content", "")
                else:
                    role = getattr(m, "role", "")
                    content = getattr(m, "content", "")
                if str(role).lower() == "system":
                    system = content
                else:
                    parts.append(str(content))
        else:
            parts.append(str(messages))
        prompt = "\n".join(parts)
        return self.complete(prompt, system=system, max_tokens=max_tokens, temperature=temperature)

    # ------------------------------------------------------------------ #
    def _seed_for(self, text: str) -> int:
        h = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return self.seed ^ int(h[:12], 16)

    def _mock_complete(self, text: str, *, max_tokens: int = 1024, temperature: float = 0.0) -> str:
        # responses dict: first key (insertion order) contained in prompt
        if isinstance(self.responses, dict):
            low = text.lower()
            for key, val in self.responses.items():
                if str(key).lower() in low:
                    if isinstance(val, str):
                        return val
                    try:
                        return json.dumps(val)
                    except (TypeError, ValueError):
                        return str(val)
        # default deterministic mock response
        rng = random.Random(self._seed_for(text))
        n = rng.randint(2, 4)
        threats: List[Dict[str, Any]] = []
        for i in range(n):
            cat = _DEFAULT_THREAT_CATEGORIES[rng.randrange(len(_DEFAULT_THREAT_CATEGORIES))]
            threats.append(
                {
                    "id": f"MOCK-{i + 1}",
                    "title": f"Mock threat {i + 1}",
                    "category": cat,
                    "asset": "Mock asset",
                    "prerequisites": ["mock prerequisite"],
                    "capability_level": _LEVELS[rng.randrange(len(_LEVELS))],
                    "in_scope": bool(rng.random() > 0.3),
                    "sl5_controls": [],
                    "mock": True,
                }
            )
        return json.dumps(threats)

    # ------------------------------------------------------------------ #
    # Non-mock providers (lazy imports, clear errors, no mock fallback)
    def _openai_complete(self, prompt, *, system=None, max_tokens=1024, temperature=0.0):
        try:
            import openai
        except ImportError as exc:
            raise ImportError("openai SDK not installed; install 'openai' to use provider='openai'") from exc
        api_key = self.api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "provider='openai' requires OPENAI_API_KEY; refusing to fall back to mock"
            )
        kwargs = {"api_key": api_key}
        if self.base_url:
            kwargs["base_url"] = self.base_url
        client = openai.OpenAI(**kwargs)
        msgs = []
        if system is not None:
            msgs.append({"role": "system", "content": str(system)})
        msgs.append({"role": "user", "content": prompt})
        model = self.model or "gpt-4o-mini"
        resp = client.chat.completions.create(
            model=model, messages=msgs, max_tokens=max_tokens, temperature=temperature
        )
        try:
            return resp.choices[0].message.content or ""
        except Exception:
            return str(resp)

    def _anthropic_complete(self, prompt, *, system=None, max_tokens=1024, temperature=0.0):
        try:
            import anthropic
        except ImportError as exc:
            raise ImportError("anthropic SDK not installed; install 'anthropic' to use provider='anthropic'") from exc
        api_key = self.api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError(
                "provider='anthropic' requires ANTHROPIC_API_KEY; refusing to fall back to mock"
            )
        client = anthropic.Anthropic(api_key=api_key, base_url=self.base_url) if self.base_url else anthropic.Anthropic(api_key=api_key)
        kwargs = {"model": self.model or "claude-3-5-sonnet-latest", "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}], "temperature": temperature}
        if system is not None:
            kwargs["system"] = str(system)
        resp = client.messages.create(**kwargs)
        try:
            return "".join(b.text for b in resp.content if getattr(b, "text", None))
        except Exception:
            return str(resp)

    def _local_complete(self, prompt, *, system=None, max_tokens=1024, temperature=0.0):
        if not self.base_url:
            raise RuntimeError("local provider requires base_url (http/https only)")
        if not str(self.base_url).lower().startswith(("http://", "https://")):
            raise RuntimeError(f"local provider base_url must be http(s), got {self.base_url!r}")
        import urllib.request
        payload = {
            "prompt": prompt,
            "system": system,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "model": self.model,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base_url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read().decode("utf-8")
        except Exception as exc:
            raise RuntimeError(f"local provider request failed: {exc}") from exc
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                for key in ("text", "response", "content", "output"):
                    if key in obj:
                        return str(obj[key])
            return raw
        except json.JSONDecodeError:
            return raw


def mock_client(seed: int = 42, responses: Any = None) -> LLMClient:
    return LLMClient(provider="mock", seed=seed, responses=responses)


MockLLMClient = LLMClient
