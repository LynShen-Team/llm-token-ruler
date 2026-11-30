"""Count tokens with the providers' official token-counting APIs.

    ANTHROPIC_API_KEY=... uv run scripts/measure_api.py [--pricebook models.json] [--summary out.md]

Runs every provider in config/methods.yaml `api` whose secret is set in the environment; the others are skipped
and keep whatever is already in data/measurements.json. Keys are read from the environment only and are never
written or printed.

Counting APIs count a whole request, which can include a few tokens of message framing. Every text is therefore
counted twice: once as-is and once as the single character "x" in the same request shape, and the result is
`count(text) - count("x") + 1`. This removes the framing exactly when "x" is one token, which holds for every
tokenizer measured here; endpoints that count raw text are unaffected.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error

import yaml

from common import MEASUREMENTS, ROOT, covered_models, http_json, load_corpus, load_pricebook, read_json, write_json

BASELINE = "x"


def counter(kind: str, endpoint: str, key: str, model: str):
    """Return f(text) -> int for one model."""
    if kind == "anthropic-count-tokens":
        h = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        return lambda t: http_json(endpoint, data={"model": model, "messages": [{"role": "user", "content": t}]}, headers=h)["input_tokens"]
    if kind == "openai-input-tokens":
        h = {"Authorization": f"Bearer {key}"}
        return lambda t: http_json(endpoint, data={"model": model, "input": t}, headers=h)["input_tokens"]
    if kind == "gemini-count-tokens":
        h = {"x-goog-api-key": key}
        url = endpoint.format(model=model)
        return lambda t: http_json(url, data={"contents": [{"role": "user", "parts": [{"text": t}]}]}, headers=h)["totalTokens"]
    if kind == "xai-tokenize-text":
        h = {"Authorization": f"Bearer {key}"}
        return lambda t: len(http_json(endpoint, data={"model": model, "text": t}, headers=h)["token_ids"])
    if kind == "ark-tokenization":
        h = {"Authorization": f"Bearer {key}"}
        return lambda t: http_json(endpoint, data={"model": model, "text": [t]}, headers=h)["data"][0]["total_tokens"]
    if kind == "dashscope-tokenizer":
        h = {"Authorization": f"Bearer {key}"}
        return lambda t: http_json(
            endpoint, data={"model": model, "input": {"messages": [{"role": "user", "content": t}]}}, headers=h
        )["usage"]["input_tokens"]
    if kind == "zhipu-tokenizer":
        h = {"Authorization": f"Bearer {key}"}
        return lambda t: http_json(endpoint, data={"model": model, "messages": [{"role": "user", "content": t}]}, headers=h)["usage"]["prompt_tokens"]
    raise ValueError(kind)


def with_retry(fn, text: str) -> int:
    for attempt in range(5):
        try:
            return int(fn(text))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(5 * (attempt + 1))
                continue
            detail = e.read()[:300].decode("utf-8", "replace")
            raise RuntimeError(f"HTTP {e.code}: {detail}") from None
    raise RuntimeError("retries exhausted")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pricebook")
    ap.add_argument("--summary")
    ap.add_argument("--provider", action="append", help="only these providers")
    args = ap.parse_args()

    corpus = load_corpus()
    corpus_hash = hashlib.sha256(json.dumps({s["id"]: s["sha256"] for s in corpus}, sort_keys=True).encode()).hexdigest()
    pricebook = load_pricebook(args.pricebook)
    config = yaml.safe_load((ROOT / "config" / "methods.yaml").read_text(encoding="utf-8"))
    data = read_json(MEASUREMENTS, {"version": 1, "methods": []})
    local_models = {k for m in data["methods"] if m["kind"] != "api" for k in m["models"]}
    today = dt.date.today().isoformat()
    by_id = {m["id"]: m for m in data["methods"]}
    lines = ["## Token-counting APIs", ""]

    for api in config["api"]:
        prov = api["provider"]
        if args.provider and prov not in args.provider:
            continue
        key = os.environ.get(api["secret"], "").strip()
        if not key:
            lines.append(f"- {prov}: skipped, secret `{api['secret']}` is not set")
            continue
        models = [m for m in covered_models(pricebook) if m["provider"] == prov and m["key"] not in local_models]
        ok = failed = 0
        sub: list[str] = []
        for m in models:
            fn = counter(api["kind"], api["endpoint"], key, m["id"])
            try:
                base = with_retry(fn, BASELINE)
                counts = {s["id"]: with_retry(fn, s["text"]) - base + 1 for s in corpus}
            except Exception as e:  # noqa: BLE001 - report and continue with the next model
                failed += 1
                sub.append(f"  - {m['key']}: failed ({str(e)[:200]})")
                continue
            mid = f"api-{prov}-{m['id'].lower()}"
            prev = by_id.get(mid)
            if prev and prev["counts"] == counts and prev.get("corpus_sha256") == corpus_hash:
                ok += 1
                continue
            if prev:
                diff = [f"{k} {prev['counts'].get(k)}→{v}" for k, v in counts.items() if prev["counts"].get(k) != v]
                sub.append(f"  - changed `{mid}`: {', '.join(diff) or 'corpus'}")
            else:
                sub.append(f"  - new `{mid}`")
            by_id[mid] = {
                "id": mid,
                "kind": "api",
                "provider": prov,
                "label": f"{prov} token counting API ({m['id']})",
                "models": [m["key"]],
                "basis": "Counted by the provider's own API for this model id.",
                "source": {"url": api["docs"], "endpoint": api["endpoint"], "baseline": BASELINE, "baseline_tokens": base},
                "corpus_sha256": corpus_hash,
                "measured_at": today,
                "counts": counts,
            }
            ok += 1
        lines.append(f"- {prov}: {ok} model(s) measured, {failed} failed")
        lines += sub

    methods = sorted(by_id.values(), key=lambda m: (m["kind"] == "api", m["provider"], m["id"]))
    write_json(MEASUREMENTS, {**data, "methods": methods})
    text = "\n".join(lines) + "\n"
    if args.summary:
        pathlib.Path(args.summary).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
