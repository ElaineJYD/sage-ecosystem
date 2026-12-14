#!/usr/bin/env python3
"""Annotate spoken-English errors in a transcript.

Design boundary: this skill is a *method*, not a product prompt. It scores items
by three objective properties — can a machine verify it, is the evidence locatable
in the transcript, can a concrete rewrite be produced — instead of carrying any
private preference ordering or scoring weights.

Two modes:

- ``--mock``: deterministic rule table, no network, used by tests and demos.
- live: any OpenAI-compatible chat endpoint (DashScope compatible mode or OpenAI).

Usage:
    python scripts/annotate.py --input examples/input.json --mock
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RUBRIC = ROOT / "references" / "rubric.md"

# Public example configuration. Values are intentionally generic and differ from
# any private production tuning.
DEFAULT_CONFIG: dict[str, Any] = {
    "types": ["grammar", "word"],
    "min_words": 6,
    "min_confidence": 0.75,
    "max_items": 3,
    "max_per_type": 1,
}

# Deterministic seed rules for --mock. Textbook-level English errors only.
MOCK_RULES: tuple[dict[str, str], ...] = (
    {"pattern": r"\bI\s+am\s+agree\b", "type": "grammar", "subtype": "verb_form",
     "evidence": "I am agree", "suggestion": "I agree", "confidence": "0.95"},
    {"pattern": r"\b(he|she|it)\s+go\b", "type": "grammar", "subtype": "subject_verb_agreement",
     "evidence": None, "suggestion": None, "confidence": "0.9"},
    {"pattern": r"\bdiscuss\s+about\b", "type": "word", "subtype": "collocation",
     "evidence": "discuss about", "suggestion": "discuss", "confidence": "0.9"},
    {"pattern": r"\bmore\s+better\b", "type": "grammar", "subtype": "comparative",
     "evidence": "more better", "suggestion": "better", "confidence": "0.92"},
)

PUNCT = " .,!?;:\"'()[]{}"
NOISE_HINTS = ("um", "uh", "erm", "you know", "I mean")


def normalize(text: str) -> str:
    """Lower-case, strip punctuation, collapse whitespace."""
    lowered = text.lower()
    for char in PUNCT:
        lowered = lowered.replace(char, " ")
    return re.sub(r"\s+", " ", lowered).strip()


def words(text: str) -> list[str]:
    return [token for token in re.split(r"\s+", text.strip()) if token]


def contains(evidence: str, transcript: str) -> bool:
    needle = normalize(evidence)
    return bool(needle) and needle in normalize(transcript)


def format_only(evidence: str, suggestion: str) -> bool:
    return normalize(evidence) == normalize(suggestion)


def looks_like_noise(evidence: str) -> bool:
    lowered = normalize(evidence)
    return any(lowered == hint or lowered.startswith(hint + " ") for hint in NOISE_HINTS)


def parse_json_object(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def validate(items: list[Any], transcript: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Apply the public contract: evidence substring, no format-only items, caps."""
    kept: list[dict[str, Any]] = []
    per_type: dict[str, int] = {}
    for raw in items:
        if not isinstance(raw, dict):
            continue
        err_type = str(raw.get("type", ""))
        evidence = str(raw.get("evidence", "")).strip()
        suggestion = str(raw.get("suggestion", "")).strip()
        try:
            confidence = float(raw.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0
        if err_type not in config["types"]:
            continue
        if not evidence or not suggestion:
            continue
        if not contains(evidence, transcript):
            continue
        if format_only(evidence, suggestion):
            continue
        if looks_like_noise(evidence):
            continue
        if confidence < float(config["min_confidence"]):
            continue
        if per_type.get(err_type, 0) >= int(config.get("max_per_type", 1)):
            continue
        per_type[err_type] = per_type.get(err_type, 0) + 1
        kept.append(
            {
                "type": err_type,
                "subtype": str(raw.get("subtype", "other")),
                "evidence": evidence,
                "suggestion": suggestion,
                "confidence": round(confidence, 2),
            }
        )
        if len(kept) >= int(config["max_items"]):
            break
    return kept


def metrics(transcript: str, duration_s: float | None) -> dict[str, Any]:
    count = len(words(transcript))
    wpm = None
    if duration_s and duration_s > 0:
        wpm = int(round(count / (float(duration_s) / 60.0)))
    return {"words": count, "wpm": wpm}


def annotate_mock(transcript: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for rule in MOCK_RULES:
        match = re.search(rule["pattern"], transcript, flags=re.IGNORECASE)
        if not match:
            continue
        evidence = rule["evidence"] or match.group(0)
        suggestion = rule["suggestion"]
        if suggestion is None:
            # Generic subject-verb agreement rewrite: "he go" -> "he goes".
            verb = match.group(0).split()[-1]
            suggestion = match.group(0)[: -len(verb)] + verb + "es"
        found.append(
            {
                "type": rule["type"],
                "subtype": rule["subtype"],
                "evidence": evidence,
                "suggestion": suggestion,
                "confidence": float(rule["confidence"]),
            }
        )
    return found


def build_messages(transcript: str, context: str | None, config: dict[str, Any]) -> list[dict[str, str]]:
    rubric = RUBRIC.read_text(encoding="utf-8")
    system = (
        rubric
        + "\n\nReturn only a JSON object shaped as "
        '{"items":[{"type":"...","subtype":"...","evidence":"...","suggestion":"...","confidence":0.0}]}. '
        "Every evidence value must be copied verbatim from the transcript. "
        "Return an empty items array when nothing qualifies."
    )
    payload = {
        "transcript": transcript,
        "context": context or "",
        "config": config,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def call_llm(provider: str, messages: list[dict[str, str]], timeout: float = 20.0) -> str:
    if provider == "dashscope":
        url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
        key = os.environ.get("DASHSCOPE_API_KEY", "")
        model = os.environ.get("DASHSCOPE_MODEL", "qwen-plus")
    elif provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        key = os.environ.get("OPENAI_API_KEY", "")
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    else:
        raise SystemExit(f"unknown provider: {provider}")
    if not key:
        raise SystemExit(f"{provider} API key is not set in the environment")

    body = json.dumps({"model": model, "messages": messages, "temperature": 0}).encode()
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{provider} HTTP {exc.code}: {exc.read()[:200]!r}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"{provider} unreachable: {exc.reason}") from exc
    return payload["choices"][0]["message"]["content"]


def annotate(
    transcript: str,
    context: str | None = None,
    config: dict[str, Any] | None = None,
    duration_s: float | None = None,
    mock: bool = False,
    provider: str = "dashscope",
) -> dict[str, Any]:
    merged = dict(DEFAULT_CONFIG, **(config or {}))
    if len(words(transcript)) < int(merged["min_words"]):
        return {"items": [], "metrics": metrics(transcript, duration_s)}

    if mock:
        raw_items = annotate_mock(transcript, merged)
    else:
        raw = call_llm(provider, build_messages(transcript, context, merged))
        parsed = parse_json_object(raw)
        if parsed is None:
            raise SystemExit("model returned no JSON object")
        raw_items = parsed.get("items") or []

    return {"items": validate(list(raw_items), transcript, merged), "metrics": metrics(transcript, duration_s)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="annotate spoken-English errors")
    parser.add_argument("--input", required=True, help="JSON file with transcript/context/config")
    parser.add_argument("--mock", action="store_true", help="use the deterministic rule table")
    parser.add_argument("--provider", default="dashscope", choices=["dashscope", "openai"])
    options = parser.parse_args(argv)

    payload = json.loads(Path(options.input).read_text(encoding="utf-8"))
    result = annotate(
        transcript=payload["transcript"],
        context=payload.get("context"),
        config=payload.get("config"),
        duration_s=payload.get("duration_s"),
        mock=options.mock,
        provider=options.provider,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
