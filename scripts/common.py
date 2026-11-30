"""Shared helpers: corpus loading, text statistics, llm-pricebook access, JSON IO."""

from __future__ import annotations

import hashlib
import json
import pathlib
import unicodedata
import urllib.request

import regex
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
MEASUREMENTS = ROOT / "data" / "measurements.json"
PRICEBOOK_URL = "https://lynshen-team.github.io/ai-almanac/prices/v1/models.json"
USER_AGENT = "llm-token-ruler (+https://github.com/LynShen-Team/llm-token-ruler)"

# --- text statistics -------------------------------------------------------------------------------------------

HAN = regex.compile(r"\p{Han}")
# Characters Microsoft Word counts one by one as "East Asian characters" (中文字符和朝鲜语单词):
# Han, kana, hangul, and East Asian / full-width punctuation, plus the curly quotes, dashes and middle dots
# used in Chinese text.
CJK_CHAR = regex.compile(
    r"[\p{Han}\p{Hiragana}\p{Katakana}\p{Hangul}　-〿＀-￯‘’“”—…·・]"
)
# A run of other letters/digits counts as one word (非中文单词), as in Word.
OTHER_WORD = regex.compile(
    r"(?:(?![\p{Han}\p{Hiragana}\p{Katakana}\p{Hangul}])[\p{L}\p{N}\p{M}])+(?:['’\-.](?:(?![\p{Han}\p{Hiragana}\p{Katakana}\p{Hangul}])[\p{L}\p{N}\p{M}])+)*"
)
LATIN_WORD = regex.compile(r"[\p{Latin}\p{N}]+(?:['’\-][\p{Latin}\p{N}]+)*")


def text_stats(text: str) -> dict:
    """Counts used as denominators. See README "What is counted"."""
    return {
        "chars": len(text),
        "hanzi": len(HAN.findall(text)),
        "zi": len(CJK_CHAR.findall(text)) + len(OTHER_WORD.findall(text)),
        "words": len(LATIN_WORD.findall(text)),
        "lines": text.count("\n") + (0 if text.endswith("\n") else 1),
        "utf8_bytes": len(text.encode("utf-8")),
    }


UNIT_FIELD = {"hanzi": "hanzi", "zi": "zi", "char": "chars", "word": "words"}

# --- corpus ----------------------------------------------------------------------------------------------------


def load_manifest() -> dict:
    return yaml.safe_load((CORPUS_DIR / "manifest.yaml").read_text(encoding="utf-8"))


def load_corpus() -> list[dict]:
    """Manifest entries with `text`, `sha256` and `stats` attached. Fails on unnormalised text."""
    out = []
    for s in load_manifest()["samples"]:
        raw = (CORPUS_DIR / "texts" / f"{s['id']}.txt").read_bytes()
        text = raw.decode("utf-8")
        if unicodedata.normalize("NFC", text) != text or "\r" in text:
            raise SystemExit(f"corpus/texts/{s['id']}.txt must be NFC with \\n line ends")
        out.append({**s, "text": text, "sha256": hashlib.sha256(raw).hexdigest(), "stats": text_stats(text)})
    return out


# --- llm-pricebook ---------------------------------------------------------------------------------------------


def http_json(url: str, *, data: dict | None = None, headers: dict | None = None, timeout: int = 60):
    body = None if data is None else json.dumps(data).encode("utf-8")
    h = {"User-Agent": USER_AGENT, **({"Content-Type": "application/json"} if body else {}), **(headers or {})}
    req = urllib.request.Request(url, data=body, headers=h, method="POST" if body else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def load_pricebook(path: str | None = None) -> dict:
    if path:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    return http_json(PRICEBOOK_URL, timeout=120)


def covered_models(pricebook: dict) -> list[dict]:
    """Models this project reports on: everything in llm-pricebook that is not deprecated."""
    return [m for m in pricebook["models"] if m["status"] != "deprecated"]


# --- json ------------------------------------------------------------------------------------------------------


def read_json(path: pathlib.Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: pathlib.Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
