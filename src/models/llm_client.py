"""LLM client for CoverageBench-SL5.

Design constraints (knowledge.md §1.5, §6; PREREG §5):

* a live provider without its key fails closed with ``MissingCredentialError``;
  there is no fallback to the mock provider;
* the key is read from the environment (``ADAPTION_API_KEY`` for Adaption) and is
  redacted from every log line and exception this module produces;
* successful responses are cached on disk with an atomic write
  (temp file + ``os.replace``), so a grid of hundreds of runs can be resumed
  without paying twice and concurrent workers cannot read a half-written file;
* transient HTTP failures (429/5xx, timeouts) retry with exponential backoff and
  jitter; malformed JSON is repaired by a tolerant extractor before a dedicated
  retry;
* a thread-safe ``BudgetGuard`` refuses further calls once ``--max-usd`` or
  ``--max-tokens`` is reached.

The mock is a placeholder generator: it must never look like ground truth, so it
emits neutral categories, no SL5 control identifiers and ``mock: true`` on every
threat. Results produced from it are never reportable.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

DEFAULT_TIMEOUT = 120
TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})
ADAPTION_BASE_URL = "https://api.prod.adaptionlabs.ai/api/v1"
ADAPTION_ENV_KEY = "ADAPTION_API_KEY"

# Deliberately NOT RAND category names: the mock must not imitate the ground truth.
_DEFAULT_THREAT_CATEGORIES = ["Mock category A", "Mock category B"]
_LEVELS = ["nation-state", "insider", "criminal", "script-kiddie"]

_REDACT_PATTERNS = (
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+"),
    re.compile(r"(?i)(x-api-key\s*[:=]\s*)\S+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"),
)


class MissingCredentialError(RuntimeError):
    """The provider needs an environment key that is not set. Never falls back."""


class ProviderError(RuntimeError):
    """A provider call failed in a way retrying cannot fix."""


class BudgetExceededError(RuntimeError):
    """The run would exceed its approved token or USD budget."""


class SchemaValidationError(ValueError):
    """The response was not the JSON shape the caller required."""


# --------------------------------------------------------------------------- #
# Self-healing JSON extraction


def _strip_code_fences(text: str) -> str:
    """Remove markdown fences, keeping the fenced payload when there is one."""
    fenced = re.findall(r"```(?:json|jsonc)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return max(fenced, key=len).strip()
    return re.sub(r"^\s*```(?:json)?|```\s*$", "", text, flags=re.MULTILINE).strip()


def extract_json(text: Any, expect: Optional[str] = None) -> Any:
    """Parse JSON from a noisy LLM response.

    Handles a fenced block, leading/trailing prose and the common trailing comma.
    ``expect`` is ``"object"`` or ``"array"``; a shape mismatch raises
    ``SchemaValidationError`` so the caller can retry instead of crashing the grid.
    """
    if text is None:
        raise SchemaValidationError("empty response")
    raw = str(text).strip()
    if not raw:
        raise SchemaValidationError("empty response")
    cleaned = _strip_code_fences(raw)
    candidates = [cleaned, raw]
    for opener, closer in (("[", "]"), ("{", "}")):
        start, end = cleaned.find(opener), cleaned.rfind(closer)
        if start != -1 and end > start:
            candidates.append(cleaned[start : end + 1])
    last_error: Optional[Exception] = None
    for candidate in candidates:
        for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
            try:
                value = json.loads(attempt)
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                continue
            if expect == "array" and not isinstance(value, list):
                last_error = SchemaValidationError(f"expected a JSON array, got {type(value).__name__}")
                continue
            if expect == "object" and not isinstance(value, dict):
                last_error = SchemaValidationError(f"expected a JSON object, got {type(value).__name__}")
                continue
            return value
    raise SchemaValidationError(f"no JSON{(' ' + expect) if expect else ''} found: {last_error}")


# --------------------------------------------------------------------------- #
# Atomic, thread-safe disk cache


def cache_key(*parts: Any) -> str:
    """Stable sha256 over the call identity (provider, model, prompts, seed, temp...)."""
    blob = json.dumps([str(p) for p in parts], sort_keys=False, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class DiskCache:
    """One JSON file per key; writes go through a temp file and ``os.replace``."""

    def __init__(self, directory: Any) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        return self.directory / f"{key}.json"

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        path = self.path_for(key)
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def put(self, key: str, payload: Dict[str, Any]) -> None:
        path = self.path_for(key)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.{random.randrange(1 << 30)}.tmp")
        try:
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass


# --------------------------------------------------------------------------- #
# Budget guard


class BudgetGuard:
    """Thread-safe accounting of real tokens and estimated USD.

    A guard may have a ``parent``: the child keeps the numbers for one run (so a
    record reports *its own* usage, not the grid's cumulative total) and forwards
    every call to the parent, which enforces the approved ceiling across all
    children. ``cost_known=True`` on a parent is how the parent gates ``max_usd``
    when its children are the ones holding the per-model prices.
    """

    def __init__(
        self,
        max_usd: Optional[float] = None,
        max_tokens: Optional[int] = None,
        price_input_per_million: Optional[float] = None,
        price_output_per_million: Optional[float] = None,
        parent: Optional["BudgetGuard"] = None,
        cost_known: Optional[bool] = None,
    ) -> None:
        self.max_usd = None if max_usd is None else float(max_usd)
        self.max_tokens = None if max_tokens is None else int(max_tokens)
        self.price_input_per_million = price_input_per_million
        self.price_output_per_million = price_output_per_million
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.estimated_usd = 0.0
        self.calls = 0
        self.cost_known = (
            price_input_per_million is not None and price_output_per_million is not None
        )
        if cost_known is not None:
            self.cost_known = bool(cost_known)
        self.parent = parent
        self._lock = threading.Lock()

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def estimate_usd(self, prompt_tokens: Optional[int], completion_tokens: Optional[int]) -> Optional[float]:
        if not self.cost_known or prompt_tokens is None or completion_tokens is None:
            return None
        return (
            float(prompt_tokens) * float(self.price_input_per_million) / 1_000_000.0
            + float(completion_tokens) * float(self.price_output_per_million) / 1_000_000.0
        )

    def ensure_capacity(self) -> None:
        """Refuse the next call *before* it is paid for."""
        if self.parent is not None:
            self.parent.ensure_capacity()
        with self._lock:
            if self.max_tokens is not None and self.total_tokens >= self.max_tokens:
                raise BudgetExceededError(
                    f"token budget exhausted: {self.total_tokens} >= {self.max_tokens}"
                )
            if self.max_usd is not None and self.cost_known and self.estimated_usd >= self.max_usd:
                raise BudgetExceededError(
                    f"USD budget exhausted: {self.estimated_usd:.6f} >= {self.max_usd:.6f}"
                )

    def record(
        self,
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
        estimated_usd: Optional[float],
    ) -> None:
        with self._lock:
            self._add(prompt_tokens, completion_tokens, estimated_usd)
            error = self._exceeded()
        if self.parent is not None:
            self.parent.record_totals(prompt_tokens, completion_tokens, estimated_usd)
        if error:
            raise BudgetExceededError(error)

    def record_totals(
        self,
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
        estimated_usd: Optional[float],
    ) -> None:
        """Account a child guard's call; USD is passed in already converted."""
        with self._lock:
            self._add(prompt_tokens, completion_tokens, estimated_usd)
            error = self._exceeded()
        if self.parent is not None:
            self.parent.record_totals(prompt_tokens, completion_tokens, estimated_usd)
        if error:
            raise BudgetExceededError(error)

    def _add(
        self,
        prompt_tokens: Optional[int],
        completion_tokens: Optional[int],
        estimated_usd: Optional[float],
    ) -> None:
        self.calls += 1
        if prompt_tokens is not None:
            self.prompt_tokens += int(prompt_tokens)
        if completion_tokens is not None:
            self.completion_tokens += int(completion_tokens)
        if estimated_usd is not None:
            self.estimated_usd += float(estimated_usd)

    def _exceeded(self) -> Optional[str]:
        if self.max_tokens is not None and self.total_tokens > self.max_tokens:
            return f"token budget exceeded: {self.total_tokens} > {self.max_tokens}"
        if self.max_usd is not None and self.cost_known and self.estimated_usd > self.max_usd:
            return f"USD budget exceeded: {self.estimated_usd:.6f} > {self.max_usd:.6f}"
        return None

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "calls": self.calls,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "estimated_usd": self.estimated_usd if self.cost_known else None,
                "cost_known": self.cost_known,
                "max_tokens": self.max_tokens,
                "max_usd": self.max_usd,
            }


# --------------------------------------------------------------------------- #
# Client


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class LLMClient:
    """Provider wrapper with cache, retries, schema repair, usage and a budget guard."""

    PROVIDER_ENV = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "adaption": ADAPTION_ENV_KEY,
    }

    def __init__(
        self,
        provider: str = "mock",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        seed: int = 42,
        temperature: float = 0.0,
        responses: Any = None,
        cache_dir: Any = None,
        timeout: int = DEFAULT_TIMEOUT,
        max_retries: int = 4,
        base_delay: float = 0.5,
        max_delay: float = 8.0,
        budget: Optional[BudgetGuard] = None,
        prices: Optional[Dict[str, float]] = None,
        schema_version: str = "response-v1",
        sleep: Callable[[float], None] = time.sleep,
        **kwargs: Any,
    ) -> None:
        if provider not in {"mock", "openai", "anthropic", "local", "adaption"}:
            raise ValueError(f"Unknown provider: {provider!r}")
        self.provider = provider
        self.model = model
        self._api_key = api_key
        self.base_url = base_url
        self.seed = int(seed)
        self.temperature = float(temperature)
        self.responses = responses
        self.cache = DiskCache(cache_dir) if cache_dir is not None else None
        self.timeout = int(timeout)
        self.max_retries = int(max_retries)
        self.base_delay = float(base_delay)
        self.max_delay = float(max_delay)
        self.sleep = sleep
        self.schema_version = str(schema_version)
        self.kwargs = dict(kwargs)
        self.prices = dict(prices) if prices else None
        self.budget = budget
        if self.budget is None and self.prices:
            self.budget = BudgetGuard(
                price_input_per_million=self.prices.get("input_per_million"),
                price_output_per_million=self.prices.get("output_per_million"),
            )
        self.last_usage: Dict[str, Any] = {}
        self._last_finish_reason: Optional[str] = None
        self.log: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        # single-flight: concurrent workers asking for the same key make one paid call
        self._key_locks: Dict[str, threading.Lock] = {}
        self._key_locks_guard = threading.Lock()

    # ------------------------------------------------------------------ #
    # Key handling

    @property
    def api_key(self) -> Optional[str]:
        if self._api_key:
            return self._api_key
        env_name = self.PROVIDER_ENV.get(self.provider)
        return os.environ.get(env_name) if env_name else None

    def _require_key(self) -> str:
        key = self.api_key
        if not key:
            env_name = self.PROVIDER_ENV.get(self.provider, "API_KEY")
            raise MissingCredentialError(
                f"provider '{self.provider}' requires {env_name} to be set; "
                "refusing to fall back to mock (knowledge.md §1.5). "
                "Set the variable, or pass --mock explicitly if you really want mock output."
            )
        return key

    def redact(self, text: Any) -> str:
        out = "" if text is None else str(text)
        key = self.api_key
        if key:
            out = out.replace(key, "***")
        for pattern in _REDACT_PATTERNS:
            out = pattern.sub(lambda m: m.group(1) + "***" if m.groups() else "***", out)
        return out

    # ------------------------------------------------------------------ #
    # Public API

    @property
    def is_mock(self) -> bool:
        return self.provider == "mock"

    @classmethod
    def mock(cls, seed: int = 42, responses: Any = None) -> "LLMClient":
        return cls(provider="mock", seed=seed, responses=responses)

    def complete(
        self,
        prompt: Any,
        *,
        system: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: Optional[float] = None,
        expect: Optional[str] = None,
        retries: int = 2,
    ) -> str:
        """Return the response text; with ``expect`` validate and repair the JSON shape."""
        text_prompt = "" if prompt is None else str(prompt)
        system_text = None if system is None else str(system)
        temp = self.temperature if temperature is None else float(temperature)

        if expect is None:
            return self._complete_once(text_prompt, system_text, max_tokens, temp)

        attempts = max(1, int(retries) + 1)
        last_error: Optional[Exception] = None
        for attempt in range(attempts):
            note = "" if attempt == 0 else (
                "\n\nYour previous reply was not valid JSON. Return ONLY the JSON "
                f"value with no prose and no code fences."
            )
            text = self._complete_once(
                text_prompt + note,
                system_text,
                max_tokens,
                temp,
                attempt_suffix=f"repair{attempt}",
            )
            try:
                extract_json(text, expect=expect)
                return text
            except SchemaValidationError as exc:
                last_error = exc
        raise SchemaValidationError(f"schema not satisfied after {attempts} attempts: {last_error}")

    def complete_json(
        self,
        prompt: Any,
        *,
        expect: str = "array",
        system: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: Optional[float] = None,
        retries: int = 2,
    ) -> Any:
        text = self.complete(
            prompt,
            system=system,
            max_tokens=max_tokens,
            temperature=temperature,
            expect=expect,
            retries=retries,
        )
        return extract_json(text, expect=expect)

    def chat(
        self,
        messages: Any,
        *,
        max_tokens: int = 1024,
        temperature: Optional[float] = None,
        expect: Optional[str] = None,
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
        return self.complete(
            prompt, system=system, max_tokens=max_tokens, temperature=temperature, expect=expect
        )

    # ------------------------------------------------------------------ #
    # Cache + usage plumbing

    def _cache_key(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: int,
        temperature: float,
        attempt_suffix: str,
    ) -> str:
        return cache_key(
            self.provider,
            self.model or "",
            _sha(system or ""),
            _sha(prompt),
            self.seed,
            f"{temperature:.6f}",
            self.schema_version,
            max_tokens,
            attempt_suffix,
        )

    def _record_usage(self, usage: Any, *, cached: bool, content: str = "") -> None:
        usage = usage if isinstance(usage, dict) else {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        if completion_tokens is None:
            completion_tokens = usage.get("output_tokens")
        estimated = (
            self.budget.estimate_usd(prompt_tokens, completion_tokens)
            if self.budget is not None
            else None
        )
        record = {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": (
                int(prompt_tokens or 0) + int(completion_tokens or 0)
                if prompt_tokens is not None or completion_tokens is not None
                else None
            ),
            "estimated_usd": estimated,
            "usage_reported": bool(usage),
            "cached": bool(cached),
            "content_chars": len(content or ""),
        }
        with self._lock:
            self.last_usage = record
            self.log.append({"provider": self.provider, "model": self.model, **record})
        if not cached and self.budget is not None:
            self.budget.record(prompt_tokens, completion_tokens, estimated)

    def _complete_once(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: int,
        temperature: float,
        attempt_suffix: str = "",
    ) -> str:
        if self.provider == "mock":
            return self._mock_complete(prompt, max_tokens=max_tokens, temperature=temperature)

        key = self._cache_key(prompt, system, max_tokens, temperature, attempt_suffix)
        with self._key_lock(key):
            if self.cache is not None:
                hit = self.cache.get(key)
                if hit is not None and isinstance(hit.get("text"), str):
                    cached_text = hit["text"]
                    cached_fr = hit.get("finish_reason")
                    # Never reuse empty or truncated (finish_reason=length) replies.
                    if cached_text.strip() and cached_fr != "length":
                        self._record_usage(hit.get("usage"), cached=True, content=cached_text)
                        return cached_text

            if self.budget is not None:
                self.budget.ensure_capacity()

            if self.provider in ("openai", "adaption"):
                text = self._openai_compatible(prompt, system, max_tokens, temperature)
            elif self.provider == "anthropic":
                text = self._anthropic(prompt, system, max_tokens, temperature)
            elif self.provider == "local":
                text = self._local(prompt, system, max_tokens, temperature)
            else:  # pragma: no cover - constructor rejects other values
                raise ProviderError(f"Unsupported provider: {self.provider!r}")

            last_fr = getattr(self, "_last_finish_reason", None)
            # Never cache empty or truncated (finish_reason=length) replies.
            if self.cache is not None and str(text).strip() and last_fr != "length":
                self.cache.put(
                    key,
                    {
                        "text": text,
                        "usage": self.last_usage,
                        "finish_reason": last_fr,
                        "schema_version": self.schema_version,
                    },
                )
            return text

    def _key_lock(self, key: str) -> threading.Lock:
        with self._key_locks_guard:
            lock = self._key_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._key_locks[key] = lock
            return lock

    # ------------------------------------------------------------------ #
    # HTTP with retry/backoff

    def _backoff(self, attempt: int, retry_after: Optional[str] = None) -> None:
        delay = min(self.max_delay, self.base_delay * (2 ** attempt))
        delay *= 0.5 + random.random()  # jitter, no thundering herd
        if retry_after:
            try:
                delay = max(delay, min(self.max_delay, float(retry_after)))
            except (TypeError, ValueError):
                pass
        self.sleep(delay)

    def _post(self, url: str, payload: Dict[str, Any], headers: Dict[str, str]) -> Tuple[int, str]:
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=data,
            method="POST",
            headers={"Content-Type": "application/json", **headers},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return int(getattr(response, "status", 200)), response.read().decode("utf-8", "replace")

    def _post_with_retry(self, url: str, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            try:
                _status, raw = self._post(url, payload, headers)
            except urllib.error.HTTPError as exc:
                detail = self.redact(exc.read().decode("utf-8", "replace")[:400])
                last_error = f"HTTP {exc.code}: {detail}"
                if exc.code in TRANSIENT_STATUS and attempt < self.max_retries:
                    self._backoff(attempt, exc.headers.get("Retry-After") if exc.headers else None)
                    continue
                raise ProviderError(
                    f"provider={self.provider} model={self.model} {last_error}"
                ) from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    self._backoff(attempt)
                    continue
                raise ProviderError(
                    f"provider={self.provider} model={self.model} request failed: {self.redact(last_error)}"
                ) from None
            try:
                obj = json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                last_error = "response body was not JSON"
                if attempt < self.max_retries:
                    self._backoff(attempt)
                    continue
                raise ProviderError(f"provider={self.provider} {last_error}") from None
            if isinstance(obj, dict) and obj.get("error") and not obj.get("choices"):
                raise ProviderError(
                    f"provider={self.provider} error: {self.redact(json.dumps(obj['error'])[:300])}"
                )
            return obj if isinstance(obj, dict) else {"raw": obj}
        raise ProviderError(f"provider={self.provider} gave up: {self.redact(last_error)}")

    def _openai_compatible(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: int,
        temperature: float,
    ) -> str:
        key = self._require_key()
        base = self.base_url or (ADAPTION_BASE_URL if self.provider == "adaption" else "https://api.openai.com/v1")
        if not str(base).lower().startswith(("http://", "https://")):
            raise ProviderError(f"base_url must be http(s), got {base!r}")
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        model = self.model or ("deepseek-v4-flash" if self.provider == "adaption" else "gpt-4o-mini")
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
        }
        obj = self._post_with_retry(
            str(base).rstrip("/") + "/chat/completions",
            payload,
            {"Authorization": f"Bearer {key}"},
        )
        try:
            choice = obj["choices"][0]
            content = choice["message"]["content"] or ""
            self._last_finish_reason = choice.get("finish_reason")
        except (KeyError, IndexError, TypeError):
            raise ProviderError(
                f"provider={self.provider} response had no choices[0].message.content"
            ) from None
        self._record_usage(obj.get("usage"), cached=False, content=content)
        return str(content)

    def _anthropic(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: int,
        temperature: float,
    ) -> str:
        key = self._require_key()
        base = (self.base_url or "https://api.anthropic.com/v1").rstrip("/")
        payload: Dict[str, Any] = {
            "model": self.model or "claude-3-5-sonnet-latest",
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system
        obj = self._post_with_retry(
            base + "/messages",
            payload,
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
        )
        blocks = obj.get("content") or []
        content = "".join(
            str(block.get("text", "")) for block in blocks if isinstance(block, dict)
        )
        self._last_finish_reason = obj.get("stop_reason")
        self._record_usage(obj.get("usage"), cached=False, content=content)
        return content

    def _local(
        self,
        prompt: str,
        system: Optional[str],
        max_tokens: int,
        temperature: float,
    ) -> str:
        if not self.base_url:
            raise ProviderError("local provider requires base_url (http/https only)")
        if not str(self.base_url).lower().startswith(("http://", "https://")):
            raise ProviderError(f"local provider base_url must be http(s), got {self.base_url!r}")
        payload = {
            "prompt": prompt,
            "system": system,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "model": self.model,
        }
        obj = self._post_with_retry(str(self.base_url), payload, {})
        content = ""
        for field in ("text", "response", "content", "output"):
            if isinstance(obj.get(field), str):
                content = obj[field]
                break
        self._last_finish_reason = None
        self._record_usage(obj.get("usage"), cached=False, content=content)
        return content

    # ------------------------------------------------------------------ #
    # Deterministic mock

    def _seed_for(self, text: str) -> int:
        return self.seed ^ int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], 16)

    def _mock_complete(self, text: str, *, max_tokens: int = 1024, temperature: float = 0.0) -> str:
        self._record_usage({}, cached=False)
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


def mock_client(seed: int = 42, responses: Any = None) -> LLMClient:
    return LLMClient(provider="mock", seed=seed, responses=responses)


MockLLMClient = LLMClient
