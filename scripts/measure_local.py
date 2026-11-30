"""Count tokens of every corpus text with the official open tokenizers (no API key needed).

    uv run scripts/measure_local.py [--pricebook models.json] [--cache .cache/tokenizers] [--summary out.md]

Writes the local methods in data/measurements.json and keeps the API methods that are already there.
Only tokenizer files are downloaded; no model code is executed. The Kimi split pattern is read from
tokenization_kimi.py with `ast` (as a string literal), not imported.

A method whose models and counts did not change keeps its old record, so a new upstream commit that does not
change the tokenizer does not produce a diff.
"""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import hashlib
import pathlib
import sys
import time
import urllib.error
import urllib.request

import tiktoken
import tiktoken.model
import tokenizers
import yaml
from tiktoken.load import load_tiktoken_bpe
from tokenizers import Tokenizer

from common import MEASUREMENTS, ROOT, USER_AGENT, covered_models, http_json, load_corpus, load_pricebook, read_json, write_json

HF_FILE = "https://huggingface.co/{repo}/resolve/{rev}/{file}"


def fetch(repo: str, file: str, cache: pathlib.Path) -> tuple[pathlib.Path, str]:
    """Download `file` at the commit main resolves to. Returns (path, commit sha). Retries network errors."""
    for attempt in range(4):
        try:
            commit = http_json(f"https://huggingface.co/api/models/{repo}/revision/main")["sha"]
            dest = cache / repo.replace("/", "__") / commit / file
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                req = urllib.request.Request(HF_FILE.format(repo=repo, rev=commit, file=file), headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=300) as resp:
                    tmp = dest.with_suffix(".part")
                    tmp.write_bytes(resp.read())
                tmp.rename(dest)
            print(f"  {repo}@{commit[:12]} {file}", file=sys.stderr)
            return dest, commit
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 3:
                raise
            print(f"  retry {repo} {file}: {e}", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise AssertionError


def kimi_pattern(source: str) -> str:
    """Return the `pat_str` class attribute of tokenization_kimi.py, evaluated as a literal "|".join([...])."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pat_str" for t in node.targets):
            v = node.value
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                return v.value
            if (
                isinstance(v, ast.Call)
                and isinstance(v.func, ast.Attribute)
                and v.func.attr == "join"
                and isinstance(v.func.value, ast.Constant)
                and len(v.args) == 1
                and isinstance(v.args[0], (ast.List, ast.Tuple))
            ):
                parts = [ast.literal_eval(e) for e in v.args[0].elts]
                return v.func.value.value.join(parts)
    raise SystemExit("pat_str not found in tokenization_kimi.py")


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pricebook", help="local copy of llm-pricebook models.json (default: fetch)")
    ap.add_argument("--cache", default=str(ROOT / ".cache" / "tokenizers"))
    ap.add_argument("--summary", help="write a Markdown summary of changes here")
    args = ap.parse_args()
    cache = pathlib.Path(args.cache)

    corpus = load_corpus()
    pricebook = load_pricebook(args.pricebook)
    known = {m["key"]: m for m in covered_models(pricebook)}
    config = yaml.safe_load((ROOT / "config" / "methods.yaml").read_text(encoding="utf-8"))
    today = dt.date.today().isoformat()
    new: list[dict] = []
    problems: list[str] = []

    def count_all(encode) -> dict:
        return {s["id"]: len(encode(s["text"])) for s in corpus}

    # OpenAI: tiktoken's own model -> encoding table.
    by_encoding: dict[str, list[str]] = {}
    for m in known.values():
        if m["provider"] != config["tiktoken"]["provider"]:
            continue
        try:
            enc_name = tiktoken.model.encoding_name_for_model(m["id"])
        except KeyError:
            continue
        by_encoding.setdefault(enc_name, []).append(m["key"])
    for enc_name, keys in sorted(by_encoding.items()):
        enc = tiktoken.get_encoding(enc_name)
        new.append(
            {
                "id": f"tiktoken-{enc_name}",
                "kind": "tiktoken",
                "provider": "openai",
                "label": f"tiktoken {enc_name}",
                "models": sorted(keys),
                "basis": "tiktoken.encoding_name_for_model() maps these model ids to this encoding.",
                "source": {
                    "url": "https://github.com/openai/tiktoken",
                    "library": f"tiktoken {tiktoken.__version__}",
                    "encoding": enc_name,
                },
                "measured_at": today,
                "counts": count_all(lambda s: enc.encode(s, disallowed_special=())),
            }
        )

    # Hugging Face: one download per file, counts shared by identical files.
    by_hash: dict[str, dict] = {}
    for entry in config["huggingface"]:
        repo, file, kind = entry["repo"], entry["file"], entry.get("kind", "hf-tokenizers")
        models = [k for k in entry["models"] if k in known]
        missing = [k for k in entry["models"] if k not in known]
        if missing:
            problems.append(f"{repo}: not in llm-pricebook (or deprecated): {', '.join(missing)}")
        if not models:
            continue
        path, commit = fetch(repo, file, cache)
        digest = sha256(path)
        source = {
            "url": f"https://huggingface.co/{repo}/blob/{commit}/{file}",
            "repo": repo,
            "revision": commit,
            "file": file,
            "file_sha256": digest,
        }
        if kind == "kimi-tiktoken":
            pat_path, _ = fetch(repo, entry["pattern_file"], cache)
            pattern = kimi_pattern(pat_path.read_text(encoding="utf-8"))
            key = digest + hashlib.sha256(pattern.encode()).hexdigest()
            source["library"] = f"tiktoken {tiktoken.__version__}"
            source["pattern_from"] = f"https://huggingface.co/{repo}/blob/{commit}/{entry['pattern_file']}"
            if key not in by_hash:
                ranks = load_tiktoken_bpe(str(path))
                enc = tiktoken.Encoding(name=repo, pat_str=pattern, mergeable_ranks=ranks, special_tokens={})
                by_hash[key] = count_all(lambda s: enc.encode(s, disallowed_special=()))
        else:
            key = digest
            source["library"] = f"tokenizers {tokenizers.__version__}"
            if key not in by_hash:
                tok = Tokenizer.from_file(str(path))
                tok.no_truncation()
                tok.no_padding()
                by_hash[key] = count_all(lambda s: tok.encode(s, add_special_tokens=False).ids)
        new.append(
            {
                "id": "hf-" + repo.split("/", 1)[1].lower(),
                "kind": "hf-tiktoken" if kind == "kimi-tiktoken" else "hf-tokenizers",
                "provider": known[models[0]]["provider"],
                "label": f"{repo} {file}",
                "models": models,
                "basis": entry.get("basis")
                or "Open-weight release of the same model on the provider's official Hugging Face account.",
                "source": source,
                "measured_at": today,
                "counts": dict(by_hash[key]),
            }
        )

    old = read_json(MEASUREMENTS, {"version": 1, "methods": []})
    old_by_id = {m["id"]: m for m in old["methods"]}
    changes: list[str] = []
    merged = []
    for m in new:
        prev = old_by_id.get(m["id"])
        if prev and prev["counts"] == m["counts"] and prev["models"] == m["models"]:
            merged.append(prev)
            continue
        if prev is None:
            changes.append(f"- new: `{m['id']}` ({', '.join(m['models'])})")
        else:
            diff = [f"{k} {prev['counts'].get(k)}→{v}" for k, v in m["counts"].items() if prev["counts"].get(k) != v]
            what = ", ".join(diff) if diff else "models " + ", ".join(m["models"])
            changes.append(f"- changed: `{m['id']}`: {what}")
        merged.append(m)
    new_ids = {m["id"] for m in new}
    for m in old["methods"]:
        if m["kind"] == "api":
            merged.append(m)
        elif m["id"] not in new_ids:
            changes.append(f"- removed: `{m['id']}`")

    merged.sort(key=lambda m: (m["kind"] == "api", m["provider"], m["id"]))
    out = {
        "version": 1,
        "corpus": {s["id"]: s["sha256"] for s in corpus},
        "methods": merged,
    }
    if old.get("corpus") and old["corpus"] != out["corpus"]:
        changes.insert(0, "- corpus texts changed")
    write_json(MEASUREMENTS, out)

    lines = ["## Local tokenizers", ""]
    lines += changes or ["No change in token counts."]
    if problems:
        lines += ["", "### Configuration notes", ""] + [f"- {p}" for p in problems]
    text = "\n".join(lines) + "\n"
    if args.summary:
        pathlib.Path(args.summary).write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
