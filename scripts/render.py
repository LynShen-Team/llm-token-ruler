"""Static site: / (Chinese) and /en/ (English). The first screen and the default table are rendered here so the
numbers are in the HTML; site/app.js only re-renders the table when the reader sorts or switches corpus/currency."""

from __future__ import annotations

import html
import json
import pathlib
import shutil

from common import ROOT, UNIT_FIELD

E = html.escape

T = {
    "zh": {
        "lang": "zh-CN",
        "title": "同一段中文，各家大模型切成多少 token、花多少钱",
        "desc": "用各家官方分词器和计数接口，数同一批中文、日文、英文和代码文本在每个大模型上是多少 token，并按官方价格算出每万字的输入和输出费用。开放 JSON / CSV 数据。",
        "h1": "同样一段中文，哪个模型最省 token、最省钱？",
        "lead": "用各家官方分词器数同一批现代中文（{n} 段，共 {hanzi} 个汉字），价格取官方标价。",
        "fewest": "最省 token",
        "per1k": "每千汉字",
        "tokens": "token",
        "cheap_in": "输入最便宜",
        "cheap_out": "输出最便宜",
        "per10k": "每万汉字",
        "most": "最多的是 {name}：{v} token，多 {pct}%",
        "and_more": " 等 {n} 个模型",
        "conv_note": "人民币为换算值（{date} 欧洲央行汇率），美元和人民币标价见下表“原币”。只比在售模型，免费模型不计。",
        "bars_h": "每千汉字切成多少 token",
        "bars_note": "在售模型，按分词结果分组：同一组的模型分词完全一样。",
        "table_h": "完整对照",
        "corpus_label": "语料",
        "zh_all": "现代中文合计",
        "currency_label": "币种",
        "cur_orig": "原币",
        "show_legacy": "含旧型号",
        "show_untested": "含未测",
        "col_model": "模型",
        "col_per1k": "每千{unit} token",
        "col_per1m": "每百万 token ≈ {unit}",
        "col_in": "输入 / 万{unit}",
        "col_out": "输出 / 万{unit}",
        "col_method": "测量方式",
        "units": {"hanzi": "汉字", "zi": "字", "char": "字符", "word": "词"},
        "status": {"active": "", "preview": "预览", "legacy": "旧"},
        "method_kind": {"tiktoken": "tiktoken", "hf-tokenizers": "官方分词器", "hf-tiktoken": "官方分词器", "api": "官方计数接口"},
        "nm": {"needs_key": "未测：需要 {secret}", "no_official_source": "未测：没有官方分词器或计数接口", "stale": "未测：语料已更新，等待重测"},
        "free": "免费",
        "untested_h": "未测的模型",
        "untested_key": "需要官方计数接口的 key（仓库 secret {secret}）",
        "untested_none": "没有公开的官方分词器或计数接口",
        "corpus_h": "语料",
        "corpus_note": "全部是公开、可再分发的文本，按各自许可证使用。点“原文”可看到被测的全文。",
        "c_name": "样本", "c_chars": "字符数", "c_hanzi": "汉字数", "c_zi": "字数", "c_words": "英文词数", "c_source": "来源", "c_license": "许可证", "c_text": "原文",
        "headline_mark": "计入“现代中文合计”",
        "method_h": "怎么测的",
        "method": [
            "只用官方来源：OpenAI 用 tiktoken；DeepSeek、通义千问、智谱 GLM、Kimi、MiniMax、阶跃星辰、Mistral 用它们在 Hugging Face 官方账号发布的分词器文件，只对应同名的开源模型；Anthropic、Gemini 等用各家的 token 计数接口。",
            "数的是纯文本本身：不加对话模板、不加开头结尾的特殊 token。计数接口会多算几个消息外壳的 token，已用同一请求里只放一个字母“x”的结果扣掉，误差最多 1 个。",
            "“每千汉字”= 现代中文合计的 token 数 ÷ 汉字数 × 1000，标点等非汉字的 token 也算在内。费用 = 每个汉字的 token 数 × 1 万 × 每百万 token 单价。输出费用假设模型输出同样的文字。",
            "价格读 llm-pricebook 的主价格（标准档、不分区域），币种照官方原样；换算用欧洲央行参考汇率，只供比较。",
            "分词器文件或 tiktoken 版本变了会自动重测，结果有变化就开 issue 报告、新结果推到单独分支等人审核。拿不到官方来源的模型标“未测”，不估算。",
        ],
        "faq_h": "常见问题",
        "faq": [
            ("一个汉字是几个 token？", "看模型。按这里的现代中文样本，{best_name}每千汉字约 {best} token，{worst_name}约 {worst} token。也就是一个汉字大约 {lo}–{hi} 个 token。"),
            ("为什么不同模型差这么多？", "每家的词表不一样。中文词表收得多的分词器会把常用词整个当成一个 token；收得少的只能一个字一个 token，生僻字还会拆成好几个字节。"),
            ("英文也差这么多吗？", "差得少。同一段《世界人权宣言》英文版，各模型的 token 数接近；中文版差距明显更大。可以在“语料”里切换对比。"),
        ],
        "data_h": "数据",
        "data_rows": [("结果 JSON", "v1/results.json"), ("结果 CSV（每个模型每段语料一行）", "v1/results.csv"), ("JSON Schema", "v1/results.schema.json"), ("原始计数", "v1/measurements.json")],
        "updated": "数据生成于 {gen}，价格来自 llm-pricebook（{pb}）。",
        "license": "代码 MIT，数据 CC BY 4.0，语料按各自许可证。",
        "other_lang": ("English", "en/"),
        "nav": [("对照表", "#table"), ("语料", "#corpus"), ("方法", "#method"), ("数据", "#data")],
    },
    "en": {
        "lang": "en",
        "title": "How many tokens the same Chinese text costs on each LLM",
        "desc": "Token counts of the same Chinese, Japanese, English and code texts on each large language model, measured with official tokenizers and token-counting APIs, with the input and output cost at official prices. Open JSON / CSV data.",
        "h1": "Same Chinese text: which model uses the fewest tokens, and which costs least?",
        "lead": "The same modern Chinese texts ({n} samples, {hanzi} Han characters) counted with each provider's official tokenizer, priced at official list prices.",
        "fewest": "Fewest tokens",
        "per1k": "per 1,000 Han characters",
        "tokens": "tokens",
        "cheap_in": "Cheapest input",
        "cheap_out": "Cheapest output",
        "per10k": "per 10,000 Han characters",
        "most": "Most: {name} at {v} tokens, {pct}% more",
        "and_more": "and {n} models",
        "conv_note": "USD amounts converted at ECB reference rates of {date}; official currencies are in the table under “Official”. Models on sale only; free models are left out.",
        "bars_h": "Tokens per 1,000 Han characters",
        "bars_note": "Models on sale, grouped by identical tokenization.",
        "table_h": "Full comparison",
        "corpus_label": "Corpus",
        "zh_all": "Modern Chinese (all)",
        "currency_label": "Currency",
        "cur_orig": "Official",
        "show_legacy": "Older models",
        "show_untested": "Not measured",
        "col_model": "Model",
        "col_per1k": "Tokens / 1k {unit}",
        "col_per1m": "{unit} per 1M tokens",
        "col_in": "Input / 10k {unit}",
        "col_out": "Output / 10k {unit}",
        "col_method": "Measured with",
        "units": {"hanzi": "Han chars", "zi": "zi", "char": "chars", "word": "words"},
        "status": {"active": "", "preview": "preview", "legacy": "older"},
        "method_kind": {"tiktoken": "tiktoken", "hf-tokenizers": "official tokenizer", "hf-tiktoken": "official tokenizer", "api": "counting API"},
        "nm": {"needs_key": "Not measured: needs {secret}", "no_official_source": "Not measured: no official tokenizer or counting API", "stale": "Not measured: corpus changed, waiting for a new run"},
        "free": "free",
        "untested_h": "Models not measured",
        "untested_key": "Needs a key for the official counting API (repository secret {secret})",
        "untested_none": "No public official tokenizer or counting API",
        "corpus_h": "Corpus",
        "corpus_note": "Public, redistributable texts, each under its own licence. “Text” opens the exact text that was measured.",
        "c_name": "Sample", "c_chars": "Characters", "c_hanzi": "Han chars", "c_zi": "Zi (Word count)", "c_words": "Latin words", "c_source": "Source", "c_license": "Licence", "c_text": "Text",
        "headline_mark": "part of “Modern Chinese (all)”",
        "method_h": "Method",
        "method": [
            "Official sources only: tiktoken for OpenAI; the tokenizer files DeepSeek, Qwen, Zhipu GLM, Kimi, MiniMax, StepFun and Mistral publish on their own Hugging Face accounts, used only for the API model of the same name; the token-counting APIs of Anthropic, Google Gemini and others.",
            "Plain text is counted: no chat template and no special begin/end tokens. Counting APIs add a few tokens of message framing; these are removed by subtracting the count of the same request holding the single letter “x” (at most 1 token off).",
            "“Per 1,000 Han characters” = tokens of all modern Chinese samples ÷ their Han characters × 1,000, so punctuation tokens are included. Cost = tokens per character × 10,000 × price per 1M tokens. Output cost assumes the model writes the same text.",
            "Prices are llm-pricebook main prices (standard tier, no region) in the official currency; conversions use ECB reference rates and are for comparison only.",
            "When a tokenizer file or tiktoken changes, a scheduled job measures again; if any count moved it pushes the new counts to a review branch and opens an issue. Models without an official source are shown as not measured, never estimated.",
        ],
        "faq_h": "FAQ",
        "faq": [
            ("How many tokens is one Chinese character?", "It depends on the model. On these modern Chinese samples, {best_name} needs about {best} tokens per 1,000 Han characters and {worst_name} about {worst}: roughly {lo}–{hi} tokens per character."),
            ("Why do models differ so much?", "Their vocabularies differ. A tokenizer with many Chinese entries turns common words into one token each; one with few has to spend a token per character, and splits rare characters into several byte tokens."),
            ("Is English just as different?", "Much less. The English text of the same UDHR passage gives similar counts on every model, while the Chinese text spreads widely. Switch the corpus in the table to compare."),
        ],
        "data_h": "Data",
        "data_rows": [("Results JSON", "v1/results.json"), ("Results CSV (one row per model and sample)", "v1/results.csv"), ("JSON Schema", "v1/results.schema.json"), ("Raw counts", "v1/measurements.json")],
        "updated": "Generated {gen}; prices from llm-pricebook ({pb}).",
        "license": "Code MIT, data CC BY 4.0, corpus texts under their own licences.",
        "other_lang": ("中文", "../"),
        "nav": [("Table", "#table"), ("Corpus", "#corpus"), ("Method", "#method"), ("Data", "#data")],
    },
}

SYM = {"CNY": "¥", "USD": "$", "EUR": "€"}


def money(x: float | None, cur: str, approx: bool = False) -> str:
    if x is None:
        return "—"
    if x == 0:
        return f"{SYM.get(cur, cur + ' ')}0"
    digits = 2 if x >= 1 else (3 if x >= 0.1 else 4)
    s = f"{x:.{digits}f}"
    return ("≈" if approx else "") + SYM.get(cur, cur + " ") + s


def big(n: int, lang: str) -> str:
    if lang == "zh":
        return f"{n / 1e4:.0f} 万" if n >= 1e5 else f"{n:,}"
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n:,}"


def short_names(keys: list[str], names: dict, lang: str, limit: int = 2) -> str:
    sep = "、" if lang == "zh" else ", "
    shown = sep.join(names[k] for k in keys[:limit])
    if len(keys) > limit:
        shown += T["zh"]["and_more"].format(n=len(keys)) if lang == "zh" else f" and {len(keys) - limit} more"
    return shown


def render_site(results: dict, out: pathlib.Path, site_url: str, repo_url: str, pricebook_site: str) -> None:
    assets = out / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    for f in ("style.css", "app.js"):
        shutil.copy(ROOT / "site" / f, assets / f)
    (out / ".nojekyll").write_text("")
    for lang, sub in (("zh", ""), ("en", "en/")):
        page = render_page(results, lang, site_url, repo_url, pricebook_site, "" if lang == "zh" else "../")
        p = out / sub / "index.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(page, encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site_url}sitemap.xml\n")
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"  <url><loc>{site_url}</loc></url>\n  <url><loc>{site_url}en/</loc></url>\n</urlset>\n"
    )
    (out / "llms.txt").write_text(llms_txt(results, site_url), encoding="utf-8")


def render_page(res: dict, lang: str, site_url: str, repo_url: str, pb_site: str, base: str) -> str:
    t = T[lang]
    models = {m["key"]: m for m in res["models"]}
    names = {k: m["name"] for k, m in models.items()}
    head = res["headline"]
    summ = res["summary"]
    fx_date = res["prices"]["fx"]["date"]
    conv_cur = "CNY" if lang == "zh" else "USD"

    # --- answers ---
    ft = summ["fewest_tokens"]
    best, worst = ft[0], ft[-1]
    pct = round((worst["tokens_per_1k_hanzi"] / best["tokens_per_1k_hanzi"] - 1) * 100)

    def rank_list(items: list[dict], side: str) -> str:
        if not items:
            return ""
        first = items[0]
        rest = "".join(
            f'<li><span>{E(names[x["key"]])}</span><span class="v">{money(x[conv_cur], conv_cur, x["currency"] != conv_cur)}</span></li>'
            for x in items[1:4]
        )
        return (
            f'<p class="win">{E(names[first["key"]])}</p>'
            f'<p class="fig">{money(first[conv_cur], conv_cur, first["currency"] != conv_cur)}<span class="unit"> {t["per10k"]}</span></p>'
            f'<p class="orig">{E(models[first["key"]]["provider_name_zh" if lang == "zh" else "provider_name"])} · '
            f'{t["cur_orig"]} {money(first["amount"], first["currency"])}</p>'
            f"<ol>{rest}</ol>"
        )

    fewest_rest = "".join(
        f'<li><span>{E(short_names(g["models"], names, lang, 1))}</span><span class="v">{g["tokens_per_1k_hanzi"]:.0f}</span></li>'
        for g in ft[1:4]
    )
    answers = f"""
<div class="answers">
  <article class="answer">
    <h2>{t["fewest"]}</h2>
    <p class="win">{E(short_names(best["models"], names, lang))}</p>
    <p class="fig">{best["tokens_per_1k_hanzi"]:.0f}<span class="unit"> {t["tokens"]} {t["per1k"]}</span></p>
    <p class="orig">{E(t["most"].format(name=short_names(worst["models"], names, lang, 1), v=f'{worst["tokens_per_1k_hanzi"]:.0f}', pct=pct))}</p>
    <ol>{fewest_rest}</ol>
  </article>
  <article class="answer">
    <h2>{t["cheap_in"]}</h2>
    {rank_list(summ["cheapest_input"], "input")}
  </article>
  <article class="answer">
    <h2>{t["cheap_out"]}</h2>
    {rank_list(summ["cheapest_output"], "output")}
  </article>
</div>
<p class="note">{E(t["conv_note"].format(date=fx_date))}</p>"""

    # --- bars ---
    vmax = max(g["tokens_per_1k_hanzi"] for g in ft)
    bars = "".join(
        f'<li><span class="bl" title="{E(", ".join(names[k] for k in g["models"]))}">{E(short_names(g["models"], names, lang, 3))}</span>'
        f'<span class="bt"><span class="bf" style="width:{g["tokens_per_1k_hanzi"] / vmax * 100:.1f}%"></span></span>'
        f'<span class="bv">{g["tokens_per_1k_hanzi"]:.0f}</span></li>'
        for g in ft
    )

    # --- table (default view) ---
    unit = t["units"]["hanzi"]
    sp = " " if lang == "en" else ""
    options = f'<option value="zh">{E(t["zh_all"])}</option>' + "".join(
        f'<option value="{s["id"]}">{E(s["title"][lang])}</option>' for s in res["corpus"]
    )
    table_rows = render_rows(res, lang, "zh", conv_cur, False, False)

    # --- untested ---
    groups: dict[tuple, list] = {}
    for m in res["models"]:
        if m["not_measured"] and m["status"] != "legacy":
            nm = m["not_measured"]
            groups.setdefault((nm["reason"] == "no_official_source", nm["secret"] or "", m["provider"]), []).append(m)
    untested = ""
    for (none, secret, prov), ms in sorted(groups.items()):
        label = t["untested_none"] if none else t["untested_key"].format(secret=secret)
        pname = ms[0]["provider_name_zh" if lang == "zh" else "provider_name"]
        untested += (
            f'<li><b>{E(pname)}</b> <span class="muted">{E(label)}</span><br>'
            f'<span class="small">{E(("、" if lang == "zh" else ", ").join(m["name"] for m in ms))}</span></li>'
        )

    # --- corpus ---
    crow = ""
    for s in res["corpus"]:
        st = s["stats"]
        links = " ".join(f'<a href="{E(u)}" rel="nofollow">{i + 1}</a>' for i, u in enumerate(s["source"]["urls"]))
        crow += (
            f'<tr><td><b>{E(s["title"][lang])}</b>{" <span class=tag>" + t["headline_mark"] + "</span>" if s["headline"] else ""}'
            f'<div class="small muted">{E(s["source"]["name"])} {links}</div></td>'
            f'<td class="n">{st["chars"]:,}</td><td class="n">{st["hanzi"]:,}</td><td class="n">{st["zi"]:,}</td><td class="n">{st["words"]:,}</td>'
            f'<td><a href="{E(s["license"]["url"])}" rel="nofollow">{E(s["license"]["id"])}</a></td>'
            f'<td><a href="{base}v1/corpus/{s["id"]}.txt">{t["c_text"]}</a></td></tr>'
        )

    # --- faq ---
    lo = best["tokens_per_1k_hanzi"] / 1000
    hi = worst["tokens_per_1k_hanzi"] / 1000
    faq_vals = dict(
        best_name=short_names(best["models"], names, lang, 1), best=f'{best["tokens_per_1k_hanzi"]:.0f}',
        worst_name=short_names(worst["models"], names, lang, 1), worst=f'{worst["tokens_per_1k_hanzi"]:.0f}',
        lo=f"{lo:.2f}", hi=f"{hi:.2f}",
    )
    faq = "".join(f"<dt>{E(q)}</dt><dd>{E(a.format(**faq_vals))}</dd>" for q, a in t["faq"])
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a.format(**faq_vals)}} for q, a in t["faq"]],
    }
    ds_ld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": "llm-token-ruler",
        "description": t["desc"],
        "url": site_url + ("" if lang == "zh" else "en/"),
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "isAccessibleForFree": True,
        "dateModified": res["generated_at"],
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": site_url + "v1/results.json"},
            {"@type": "DataDownload", "encodingFormat": "text/csv", "contentUrl": site_url + "v1/results.csv"},
        ],
    }

    method = "".join(f"<li>{E(x)}</li>" for x in t["method"])
    data_rows = "".join(f'<li><span>{E(label)}</span><a href="{base}{path}"><code>{site_url}{path}</code></a></li>' for label, path in t["data_rows"])
    nav = "".join(f'<a href="{h}">{E(x)}</a>' for x, h in t["nav"])
    other_label, other_href = t["other_lang"]
    canonical = site_url + ("" if lang == "zh" else "en/")
    i18n = {k: t[k] for k in ("units", "status", "method_kind", "nm", "free", "col_per1k", "col_per1m", "col_in", "col_out")}

    return f"""<!doctype html>
<html lang="{t['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(t['title'])} · llm-token-ruler</title>
<meta name="description" content="{E(t['desc'])}">
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="zh-CN" href="{site_url}">
<link rel="alternate" hreflang="en" href="{site_url}en/">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 16 16%22%3E%3Crect x=%221%22 y=%227%22 width=%2214%22 height=%222%22 fill=%22%230f5257%22/%3E%3Crect x=%221%22 y=%224%22 width=%222%22 height=%228%22 fill=%22%230f5257%22/%3E%3Crect x=%2213%22 y=%224%22 width=%222%22 height=%228%22 fill=%22%230f5257%22/%3E%3C/svg%3E">
<link rel="stylesheet" href="{base}assets/style.css">
<script type="application/ld+json">{json.dumps(ds_ld, ensure_ascii=False)}</script>
<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="{base if base else './'}">llm-token-ruler</a>
  <nav>{nav}<a href="{other_href}" hreflang="{'en' if lang == 'zh' else 'zh-CN'}">{other_label}</a><a href="{repo_url}">GitHub</a></nav>
</div></header>
<main class="wrap">
<section class="hero">
  <h1>{E(t['h1'])}</h1>
  <p class="lead">{E(t['lead'].format(n=len(head['samples']), hanzi=f"{head['hanzi']:,}"))}</p>
  {answers}
</section>

<section class="block">
  <h2>{E(t['bars_h'])}</h2>
  <p class="note">{E(t['bars_note'])}</p>
  <ol class="bars">{bars}</ol>
</section>

<section class="block" id="table">
  <h2>{E(t['table_h'])}</h2>
  <div class="controls">
    <label>{E(t['corpus_label'])} <select id="corpus">{options}</select></label>
    <span class="seg" role="group" aria-label="{E(t['currency_label'])}">
      <button type="button" data-cur="orig">{E(t['cur_orig'])}</button><button type="button" data-cur="CNY"{' class="on"' if conv_cur == 'CNY' else ''}>¥</button><button type="button" data-cur="USD"{' class="on"' if conv_cur == 'USD' else ''}>$</button>
    </span>
    <label class="chk"><input type="checkbox" id="legacy"> {E(t['show_legacy'])}</label>
    <label class="chk"><input type="checkbox" id="untested"> {E(t['show_untested'])}</label>
  </div>
  <div class="tablewrap">
  <table class="grid" id="grid">
    <thead><tr>
      <th data-k="name">{E(t['col_model'])}</th>
      <th class="n" data-k="per1k" aria-sort="ascending">{E(t['col_per1k'].format(unit=unit))}</th>
      <th class="n" data-k="per1m">{E(t['col_per1m'].format(unit=unit))}</th>
      <th class="n" data-k="in">{E(t['col_in'].format(unit=unit))}</th>
      <th class="n" data-k="out">{E(t['col_out'].format(unit=unit))}</th>
      <th data-k="method">{E(t['col_method'])}</th>
    </tr></thead>
    <tbody>{table_rows}</tbody>
  </table>
  </div>
</section>

<section class="block">
  <h2>{E(t['untested_h'])}</h2>
  <ul class="untested">{untested}</ul>
</section>

<section class="block" id="corpus">
  <h2>{E(t['corpus_h'])}</h2>
  <p class="note">{E(t['corpus_note'])}</p>
  <div class="tablewrap"><table class="grid corpus">
    <thead><tr><th>{t['c_name']}</th><th class="n">{t['c_chars']}</th><th class="n">{t['c_hanzi']}</th><th class="n">{t['c_zi']}</th><th class="n">{t['c_words']}</th><th>{t['c_license']}</th><th></th></tr></thead>
    <tbody>{crow}</tbody>
  </table></div>
</section>

<section class="block two" id="method">
  <div><h2>{E(t['method_h'])}</h2><ul class="method">{method}</ul></div>
  <div><h2>{E(t['faq_h'])}</h2><dl class="faq">{faq}</dl></div>
</section>

<section class="block" id="data">
  <h2>{E(t['data_h'])}</h2>
  <ul class="data">{data_rows}</ul>
  <p class="note">{E(t['updated'].format(gen=res['generated_at'][:10], pb=res['prices']['generated_at'][:10]))} <a href="{pb_site}">llm-pricebook</a></p>
</section>
</main>
<footer class="wrap foot">
  <p>{E(t['license'])} <a href="{repo_url}">GitHub</a></p>
  <p>Made by LynShen-Team</p>
</footer>
<script>window.RULER={{lang:"{lang}",base:"{base}",cur:"{conv_cur}",i18n:{json.dumps(i18n, ensure_ascii=False)}}};</script>
<script src="{base}assets/app.js" defer></script>
</body>
</html>
"""


def render_rows(res: dict, lang: str, sample: str, cur: str, legacy: bool, untested: bool) -> str:
    """Rows sorted by tokens per 1k units (ascending). Mirrors site/app.js renderRows()."""
    t = T[lang]
    rows = []
    for m in res["models"]:
        if m["status"] == "legacy" and not legacy:
            continue
        if not m["method"] and not untested:
            continue
        rows.append(m)

    def metric(m):
        if not m["method"]:
            return None
        return m["zh"] if sample == "zh" else m["samples"][sample]

    rows.sort(key=lambda m: (metric(m) is None, (metric(m) or {}).get("tokens_per_1k_hanzi" if sample == "zh" else "tokens_per_1k_units", 0), m["name"]))
    out = []
    for m in rows:
        x = metric(m)
        pname = m["provider_name_zh" if lang == "zh" else "provider_name"]
        st = t["status"][m["status"]]
        name = f'<b>{E(m["name"])}</b>{" <span class=tag>" + st + "</span>" if st else ""}<div class="small muted">{E(pname)} · <code>{E(m["id"])}</code></div>'
        if not x:
            nm = m["not_measured"]
            out.append(f'<tr class="nm"><td>{name}</td><td colspan="5" class="muted">{E(t["nm"][nm["reason"]].format(secret=nm["secret"]))}</td></tr>')
            continue
        per1k = x["tokens_per_1k_hanzi"] if sample == "zh" else x["tokens_per_1k_units"]
        per1m = x["hanzi_per_1m_tokens"] if sample == "zh" else x["units_per_1m_tokens"]
        c = x["cost_per_10k_hanzi"] if sample == "zh" else x.get("cost_per_10k_units")

        def cell(side):
            if not c:
                return "—"
            if c[side] == 0:
                return t["free"]
            if cur == "orig" or cur == c["currency"]:
                return money(c[side], c["currency"])
            return money(c["converted"][side][cur], cur, True)

        meth = next(mm for mm in res["methods"] if mm["id"] == m["method"])
        out.append(
            f'<tr><td>{name}</td><td class="n strong">{per1k:.0f}</td><td class="n">{big(per1m, lang)}</td>'
            f'<td class="n">{cell("input")}</td><td class="n">{cell("output")}</td>'
            f'<td class="small"><a href="{E(meth["source"]["url"])}" rel="nofollow">{E(t["method_kind"][meth["kind"]])}</a></td></tr>'
        )
    return "".join(out)


def llms_txt(res: dict, site_url: str) -> str:
    names = {m["key"]: m["name"] for m in res["models"]}
    lines = [
        "# llm-token-ruler",
        "",
        "> How many tokens the same text becomes on each large language model, measured with official tokenizers "
        "and token-counting APIs, and what it costs at official list prices. Focus on Chinese.",
        "",
        f"- Results JSON: {site_url}v1/results.json",
        f"- Results CSV: {site_url}v1/results.csv",
        f"- JSON Schema: {site_url}v1/results.schema.json",
        f"- Chinese page: {site_url}",
        f"- English page: {site_url}en/",
        "",
        f"## Tokens per 1,000 Han characters (modern Chinese, {res['headline']['hanzi']} Han characters, generated {res['generated_at'][:10]})",
        "",
    ]
    for g in res["summary"]["fewest_tokens"]:
        lines.append(f"- {g['tokens_per_1k_hanzi']:.0f}: {', '.join(names[k] for k in g['models'])}")
    return "\n".join(lines) + "\n"
