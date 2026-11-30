"""Build results.json / results.csv and the static site from the corpus, the measurements and llm-pricebook.

    uv run scripts/build.py [--pricebook models.json] [--out dist]

Validates corpus/manifest.yaml, data/measurements.json and the generated results.json against their schemas and
fails on any mismatch (missing counts, measurements taken on a different corpus, unknown models).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import shutil

import jsonschema
import yaml

from common import MEASUREMENTS, ROOT, UNIT_FIELD, covered_models, load_corpus, load_manifest, load_pricebook, read_json, write_json
from render import render_site

SITE_URL = "https://lynshen-team.github.io/llm-token-ruler/"
REPO_URL = "https://github.com/LynShen-Team/llm-token-ruler"
PRICEBOOK_SITE = "https://lynshen-team.github.io/ai-almanac/prices/"


def load_schema(name: str) -> dict:
    return json.loads((ROOT / "schema" / name).read_text(encoding="utf-8"))


def validate(instance, schema_name: str, what: str) -> None:
    schema = load_schema(schema_name)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        msg = "\n".join(f"  {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in errors[:20])
        raise SystemExit(f"{what} does not match {schema_name}:\n{msg}")


def r(x: float | None, nd: int) -> float | None:
    return None if x is None else round(x, nd)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pricebook")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)

    validate(load_manifest(), "manifest.schema.json", "corpus/manifest.yaml")
    corpus = load_corpus()
    sample_ids = [s["id"] for s in corpus]
    measurements = read_json(MEASUREMENTS)
    if measurements is None:
        raise SystemExit("data/measurements.json is missing: run scripts/measure_local.py")
    validate(measurements, "measurements.schema.json", "data/measurements.json")
    current = {s["id"]: s["sha256"] for s in corpus}
    if measurements["corpus"] != current:
        raise SystemExit("data/measurements.json was measured on a different corpus: run scripts/measure_local.py")
    corpus_hash = hashlib.sha256(json.dumps(current, sort_keys=True).encode()).hexdigest()

    config = yaml.safe_load((ROOT / "config" / "methods.yaml").read_text(encoding="utf-8"))
    api_by_provider = {a["provider"]: a for a in config["api"]}
    pricebook = load_pricebook(args.pricebook)
    fx = pricebook["fx"]
    per_usd = fx["per_usd"]
    providers = {p["id"]: p for p in pricebook["providers"]}
    models = covered_models(pricebook)
    known_keys = {m["key"] for m in models}

    method_of: dict[str, dict] = {}
    stale: set[str] = set()
    for meth in measurements["methods"]:
        if set(meth["counts"]) != set(sample_ids):
            raise SystemExit(f"{meth['id']}: counts do not cover exactly the corpus samples")
        if meth["kind"] == "api" and meth.get("corpus_sha256") != corpus_hash:
            stale.update(meth["models"])
            continue
        for key in meth["models"]:
            if key in method_of:
                raise SystemExit(f"{key} is measured by two methods: {method_of[key]['id']} and {meth['id']}")
            method_of[key] = meth
    orphan = sorted(k for k in method_of if k not in known_keys)
    if orphan:
        print("note: measured models not in llm-pricebook (or deprecated), skipped:", ", ".join(orphan))

    headline_ids = [s["id"] for s in corpus if s["headline"]]
    zh_hanzi = sum(s["stats"]["hanzi"] for s in corpus if s["headline"])
    zh_chars = sum(s["stats"]["chars"] for s in corpus if s["headline"])
    units = {s["id"]: s["stats"][UNIT_FIELD[s["unit"]]] for s in corpus}

    def convert(amount: float | None, currency: str) -> dict:
        if amount is None:
            return {"CNY": None, "USD": None}
        usd = amount / per_usd[currency]
        return {"CNY": r(usd * per_usd["CNY"], 6), "USD": r(usd, 6)}

    rows = []
    for m in models:
        meth = method_of.get(m["key"])
        p = m["prices"][0] if m["prices"] else None
        price = None
        if p:
            price = {
                "currency": p["currency"],
                "input": p["input"],
                "output": p["output"],
                "when": p.get("when"),
                "source": p.get("source") or m["sources"].get("pricing"),
                "verified": m.get("verified"),
            }
        rec = {
            "key": m["key"],
            "provider": m["provider"],
            "provider_name": providers[m["provider"]]["name"],
            "provider_name_zh": providers[m["provider"]].get("name_zh") or providers[m["provider"]]["name"],
            "id": m["id"],
            "name": m.get("name") or m["id"],
            "status": m["status"],
            "method": meth["id"] if meth else None,
            "not_measured": None,
            "tokens": None,
            "zh": None,
            "samples": None,
            "price": price,
        }
        if not meth:
            api = api_by_provider.get(m["provider"])
            if m["key"] in stale:
                rec["not_measured"] = {"reason": "stale", "secret": api["secret"] if api else None}
            elif api:
                rec["not_measured"] = {"reason": "needs_key", "secret": api["secret"]}
            else:
                rec["not_measured"] = {"reason": "no_official_source", "secret": None}
            rows.append(rec)
            continue
        counts = meth["counts"]
        rec["tokens"] = {k: counts[k] for k in sample_ids}
        zh_tokens = sum(counts[k] for k in headline_ids)
        tph = zh_tokens / zh_hanzi  # tokens per hanzi
        rec["zh"] = {
            "tokens": zh_tokens,
            "tokens_per_1k_hanzi": r(tph * 1000, 1),
            "hanzi_per_1m_tokens": round(1e6 / tph),
            "cost_per_10k_hanzi": None,
        }
        rec["samples"] = {}
        for s in corpus:
            tpu = counts[s["id"]] / units[s["id"]]
            rec["samples"][s["id"]] = {
                "tokens": counts[s["id"]],
                "tokens_per_1k_units": r(tpu * 1000, 1),
                "units_per_1m_tokens": round(1e6 / tpu),
                "tokens_per_1k_chars": r(counts[s["id"]] / s["stats"]["chars"] * 1000, 1),
            }
        if price:
            cur = price["currency"]

            def cost(tpu: float, per_1m: float | None) -> float | None:
                return None if per_1m is None else tpu * 10_000 * per_1m / 1e6

            ci, co = cost(tph, price["input"]), cost(tph, price["output"])
            rec["zh"]["cost_per_10k_hanzi"] = {
                "currency": cur,
                "input": r(ci, 6),
                "output": r(co, 6),
                "converted": {"input": convert(ci, cur), "output": convert(co, cur)},
            }
            for s in corpus:
                tpu = counts[s["id"]] / units[s["id"]]
                ci, co = cost(tpu, price["input"]), cost(tpu, price["output"])
                rec["samples"][s["id"]]["cost_per_10k_units"] = {
                    "currency": cur,
                    "input": r(ci, 6),
                    "output": r(co, 6),
                    "converted": {"input": convert(ci, cur), "output": convert(co, cur)},
                }
        rows.append(rec)

    # Summary for the first screen: tokenizers grouped by identical Chinese counts; cheapest active paid models.
    groups: dict[int, dict] = {}
    for rec in rows:
        if rec["zh"] and rec["status"] in ("active", "preview"):
            g = groups.setdefault(rec["zh"]["tokens"], {"tokens_per_1k_hanzi": rec["zh"]["tokens_per_1k_hanzi"], "hanzi_per_1m_tokens": rec["zh"]["hanzi_per_1m_tokens"], "models": []})
            g["models"].append(rec["key"])
    token_rank = [groups[k] for k in sorted(groups)]

    def cheapest(side: str) -> list[dict]:
        cands = []
        for rec in rows:
            c = rec["zh"] and rec["zh"]["cost_per_10k_hanzi"]
            if not c or rec["status"] != "active" or not rec["price"]:
                continue
            if not rec["price"][side]:
                continue  # free or not offered
            cands.append({"key": rec["key"], "currency": c["currency"], "amount": c[side], "CNY": c["converted"][side]["CNY"], "USD": c["converted"][side]["USD"]})
        return sorted(cands, key=lambda x: (x["USD"], x["key"]))

    results = {
        "version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "site": SITE_URL,
        "units": {
            "tokens_per_1k_hanzi": "tokens per 1,000 Han characters, over the headline Chinese samples (punctuation tokens included)",
            "cost_per_10k_hanzi": "cost of 10,000 Han characters of the headline Chinese samples, sent as input or produced as output",
            "price": "per 1M tokens, llm-pricebook prices[0] (standard tier, no region)",
        },
        "prices": {
            "source": "https://lynshen-team.github.io/ai-almanac/prices/v1/models.json",
            "generated_at": pricebook["generated_at"],
            "fx": {"date": fx["date"], "source": fx["source"], "per_usd": {k: per_usd[k] for k in ("USD", "CNY") if k in per_usd}},
        },
        "corpus": [
            {
                "id": s["id"],
                "title": s["title"],
                "lang": s["lang"],
                "kind": s["kind"],
                "unit": s["unit"],
                "headline": s["headline"],
                "stats": s["stats"],
                "sha256": s["sha256"],
                "text_url": f"{SITE_URL}v1/corpus/{s['id']}.txt",
                "source": s["source"],
                "license": s["license"],
                "notes": s.get("notes"),
            }
            for s in corpus
        ],
        "headline": {"samples": headline_ids, "hanzi": zh_hanzi, "chars": zh_chars},
        "methods": [
            {k: meth[k] for k in ("id", "kind", "provider", "label", "models", "basis", "source", "measured_at")}
            for meth in measurements["methods"]
        ],
        "models": rows,
        "summary": {
            "fewest_tokens": token_rank,
            "cheapest_input": cheapest("input")[:10],
            "cheapest_output": cheapest("output")[:10],
        },
    }
    validate(results, "results.schema.json", "results.json")

    if out.exists():
        shutil.rmtree(out)
    v1 = out / "v1"
    write_json(v1 / "results.json", results)
    (v1 / "results.csv").write_text(to_csv(results), encoding="utf-8")
    for name in ("results.schema.json", "measurements.schema.json", "manifest.schema.json"):
        shutil.copy(ROOT / "schema" / name, v1 / name)
    shutil.copy(MEASUREMENTS, v1 / "measurements.json")
    (v1 / "corpus").mkdir(parents=True, exist_ok=True)
    for s in corpus:
        shutil.copy(ROOT / "corpus" / "texts" / f"{s['id']}.txt", v1 / "corpus" / f"{s['id']}.txt")
    render_site(results, out, SITE_URL, REPO_URL, PRICEBOOK_SITE)
    measured = sum(1 for x in rows if x["method"])
    print(f"{len(rows)} models, {measured} measured, {len(measurements['methods'])} methods, {len(corpus)} samples -> {out}")
    return 0


CSV_COLUMNS = [
    "provider", "model", "name", "status", "method", "sample", "unit", "units", "tokens",
    "tokens_per_1k_units", "units_per_1m_tokens", "currency", "input_per_1m", "output_per_1m",
    "input_cost_per_10k_units", "output_cost_per_10k_units",
    "input_cost_per_10k_units_cny", "output_cost_per_10k_units_cny",
    "input_cost_per_10k_units_usd", "output_cost_per_10k_units_usd", "fx_date", "not_measured",
]


def to_csv(results: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    fx_date = results["prices"]["fx"]["date"]
    samples = [("zh", "hanzi", results["headline"]["hanzi"])] + [(s["id"], s["unit"], s["stats"][UNIT_FIELD[s["unit"]]]) for s in results["corpus"]]
    for m in results["models"]:
        p = m["price"] or {}
        base = [m["provider"], m["id"], m["name"], m["status"], m["method"] or ""]
        if not m["method"]:
            nm = m["not_measured"]
            note = nm["reason"] + (f" ({nm['secret']})" if nm.get("secret") else "")
            w.writerow(base + ["", "", "", "", "", "", p.get("currency", ""), p.get("input", ""), p.get("output", ""), "", "", "", "", "", "", fx_date, note])
            continue
        for sid, unit, n in samples:
            if sid == "zh":
                z = m["zh"]
                tokens, per1k, per1m, c = z["tokens"], z["tokens_per_1k_hanzi"], z["hanzi_per_1m_tokens"], z["cost_per_10k_hanzi"]
            else:
                x = m["samples"][sid]
                tokens, per1k, per1m, c = x["tokens"], x["tokens_per_1k_units"], x["units_per_1m_tokens"], x.get("cost_per_10k_units")
            c = c or {"input": "", "output": "", "converted": {"input": {"CNY": "", "USD": ""}, "output": {"CNY": "", "USD": ""}}}
            cv = c["converted"]
            w.writerow(base + [sid, unit, n, tokens, per1k, per1m, p.get("currency", ""), p.get("input", ""), p.get("output", ""),
                               fmt(c["input"]), fmt(c["output"]), fmt(cv["input"]["CNY"]), fmt(cv["output"]["CNY"]),
                               fmt(cv["input"]["USD"]), fmt(cv["output"]["USD"]), fx_date, ""])
    return buf.getvalue()


def fmt(x) -> str:
    return "" if x is None or x == "" else f"{x:.6f}".rstrip("0").rstrip(".")


if __name__ == "__main__":
    raise SystemExit(main())
