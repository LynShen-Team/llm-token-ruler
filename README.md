# llm-token-ruler

How many tokens the same text becomes on each large language model, and what it costs, measured only with
official tokenizers and official token-counting APIs, with a focus on Chinese.

**Site:** https://lynshen-team.github.io/llm-token-ruler/ (English: [/en/](https://lynshen-team.github.io/llm-token-ruler/en/)) · **中文:** [README.zh-CN.md](README.zh-CN.md)

## Use the data

| file | stable URL |
|---|---|
| Results JSON (all models, all samples) | `https://lynshen-team.github.io/llm-token-ruler/v1/results.json` |
| Results CSV (one row per model and sample) | `https://lynshen-team.github.io/llm-token-ruler/v1/results.csv` |
| JSON Schema for `results.json` | `https://lynshen-team.github.io/llm-token-ruler/v1/results.schema.json` |
| Raw token counts | `https://lynshen-team.github.io/llm-token-ruler/v1/measurements.json` ([schema](https://lynshen-team.github.io/llm-token-ruler/v1/measurements.schema.json)) |
| Corpus texts | `https://lynshen-team.github.io/llm-token-ruler/v1/corpus/<sample>.txt` |

The `v1` path will not change shape in a breaking way. A breaking change would ship under `v2` with `v1` kept.
The site rebuilds every day, so costs follow the latest prices; token counts change only through a reviewed pull
request.

```sh
curl -s https://lynshen-team.github.io/llm-token-ruler/v1/results.json \
  | jq '.models[] | select(.method) | {name, per_1k_hanzi: .zh.tokens_per_1k_hanzi}'
```

```jsonc
{
  "headline": { "samples": ["zh-news", "zh-chat", "zh-wiki", "udhr-zh"], "hanzi": 2877, "chars": 3497 },
  "models": [{
    "key": "deepseek/deepseek-flash",           // llm-pricebook key: provider/model id
    "status": "active",                         // active | preview | legacy (deprecated models are left out)
    "method": "hf-deepseek-v4.1-flash",        // id in "methods"; null when not measured
    "not_measured": null,                       // or { "reason": "needs_key", "secret": "ANTHROPIC_API_KEY" }
    "tokens": { "zh-news": 594, ... },          // raw token count of every corpus text
    "zh": {                                     // the modern Chinese samples together
      "tokens": 2082,
      "tokens_per_1k_hanzi": 723.7,
      "hanzi_per_1m_tokens": 1381844,
      "cost_per_10k_hanzi": {
        "currency": "CNY",                      // as the provider publishes it
        "input": 0.014473, "output": 0.057894,
        "converted": { "input": { "CNY": 0.014473, "USD": 0.002175 }, ... }  // display only
      }
    },
    "samples": { "zh-news": { "tokens": 594, "tokens_per_1k_units": 686.7, "units_per_1m_tokens": 1456229, "tokens_per_1k_chars": 569.0, "cost_per_10k_units": {...} }, ... },
    "price": { "currency": "CNY", "input": 2, "output": 8, "source": "https://...", "verified": "2026-11-30" }
  }],
  "summary": { "fewest_tokens": [...], "cheapest_input": [...], "cheapest_output": [...] }
}
```

(Abridged from the DeepSeek record on 2026-11-30; read the live file for current values.)

## What is measured

- **Official sources only.**
  - OpenAI: [tiktoken](https://github.com/openai/tiktoken), for the model ids that `tiktoken.encoding_name_for_model()` maps to an encoding.
  - DeepSeek, Qwen, Zhipu GLM, Kimi, MiniMax, StepFun, Mistral: the tokenizer file each provider publishes on its own
    Hugging Face account, applied only to the API model with the same name as that open-weight release
    ([`config/methods.yaml`](config/methods.yaml)). The file's commit and SHA-256 are recorded.
  - Anthropic, OpenAI (newer models), Google Gemini, xAI, ByteDance Doubao, Alibaba (closed Qwen models), Zhipu
    (closed GLM models): the provider's own token-counting API, run by a scheduled workflow when the repository has
    the key as a secret.
  - A model none of these covers is marked **not measured**. Nothing is estimated or borrowed from a similar model.
- **Plain text.** No chat template, no begin/end special tokens. Counting APIs count a whole request, so each text
  is also counted as the single letter `x` in the same request, and `count(text) − count("x") + 1` is reported.
  This removes the message framing; it is exact whenever `x` is one token.
- **Units.**
  - *characters* = Unicode code points; *hanzi* = characters of the Han script; *zi* (字数) = the word count
    Microsoft Word shows for Chinese (each CJK character or full-width punctuation mark counts 1, each run of other
    letters or digits counts 1); *words* = Latin-script words and numbers.
  - *Tokens per 1,000 Han characters* = all tokens of the modern Chinese samples ÷ their Han characters × 1,000.
    Punctuation and the occasional Latin word are part of the text, so their tokens are included.
  - Each sample also has its own unit (Han characters for Chinese, characters for Japanese and code, words for
    English, *zi* for mixed Chinese/English).
- **Cost.** tokens per unit × 10,000 × price per 1M tokens ÷ 1,000,000, with the main price (`prices[0]`: standard
  tier, no region) from [ai-almanac](https://github.com/LynShen-Team/ai-almanac/tree/main/prices). Costs stay in the currency
  the provider publishes. The `converted` CNY/USD values use the ECB reference rate in `prices.fx` and are for
  comparison only. Output cost assumes the model writes text that tokenizes the same way.
- **Which models.** Every model in llm-pricebook that is not deprecated. The first screen of the site compares
  active models with a non-zero price.

## The corpus

Eleven fixed texts in [`corpus/texts/`](corpus/texts/), described in [`corpus/manifest.yaml`](corpus/manifest.yaml)
with source, exact revision and licence. Their character, Han-character, *zi* and word counts are in
`results.json` → `corpus[].stats` and on the site.

| sample | what | licence |
|---|---|---|
| `zh-news` | two Chinese Wikinews articles | CC BY 4.0 |
| `zh-chat` | a user/assistant chat, written for this project | CC0 1.0 |
| `zh-wiki` | Chinese Wikipedia, 大熊猫 | CC BY-SA 4.0 |
| `udhr-zh` / `udhr-en` | Universal Declaration of Human Rights, preamble and articles 1–10, official Chinese and English texts | public domain (UN) |
| `zh-classical` | *Shiji* chapter 7, classical Chinese, traditional characters | public domain (punctuation CC BY-SA 4.0) |
| `zh-en-tech` | Chinese Wikipedia, Git: Chinese with English terms | CC BY-SA 4.0 |
| `ja-wiki` | Japanese Wikipedia, 機械学習 | CC BY-SA 4.0 |
| `ja-literature` | Natsume Soseki, 吾輩は猫である (Aozora Bunko) | public domain |
| `code-python` | CPython `Lib/textwrap.py` | PSF 2.0 |
| `code-zh-comments` | Python with Chinese comments, written for this project | CC0 1.0 |

`zh-news`, `zh-chat`, `zh-wiki` and `udhr-zh` together are the "modern Chinese" headline set.

## Re-measuring

- [`measure.yml`](.github/workflows/measure.yml) runs every day. It downloads the current tokenizer files, counts
  again, and compares with [`data/measurements.json`](data/measurements.json). If any count changed (a new
  tokenizer file, a new tiktoken in `uv.lock`, a corpus edit), it pushes the new counts to the branch
  `measure/auto` and opens an issue labelled `measurement` that lists every change and links the branch (a pull
  request instead, where the repository lets Actions open one). A maintainer reviews it and merges the branch.
- Once a week it also calls the token-counting APIs for providers whose key is set.
- [`pages.yml`](.github/workflows/pages.yml) rebuilds the site daily with the latest prices.
- [`ci.yml`](.github/workflows/ci.yml) validates the corpus manifest, the measurements and the generated results
  against their JSON Schemas on every push and pull request.

Run it yourself (Python 3.12 and [uv](https://docs.astral.sh/uv/)):

```sh
uv run scripts/measure_local.py      # official open tokenizers, no key needed
ANTHROPIC_API_KEY=... uv run scripts/measure_api.py --provider anthropic
uv run scripts/build.py              # writes dist/
```

## FAQ

**How many tokens is one Chinese character?**
It depends on the tokenizer. On the modern Chinese samples here (2026-11-30) it ranged from about 0.68 tokens per
Han character (Kimi K3) to 1.11 (Mistral Small 4), with OpenAI's o200k_base at 0.94. The site's first screen shows the current spread, and `results.json` → `zh.tokens_per_1k_hanzi`
has the number for each model. Rare characters usually take more tokens than common ones.

**Why do models differ so much?**
Each tokenizer has its own vocabulary. One trained with a lot of Chinese stores common words (两个字、三个字的词) as
single tokens, so a sentence needs fewer tokens. One with fewer Chinese entries spends at least one token per
character, and splits characters it does not know into two or three byte-level tokens.

**Is English just as different?**
Much less. Compare `udhr-en` with `udhr-zh`: the same passage in English gives similar counts on every model,
while the Chinese text spreads widely.

**Does fewer tokens mean cheaper?**
Not by itself. Cost is tokens × price, and prices differ far more than token counts. That is why the site shows
both, and why the cost columns use each model's own token count.

**Why is a model "not measured"?**
Its provider publishes neither a tokenizer file for it nor a public counting API we can call without a key, or
the key has not been added yet. We do not guess from a similar model.

**Why not count with a chat template?**
Templates differ per model and per API version and add the same few tokens to every request. Plain text isolates
what the tokenizer does to your content.

**Is this what I will be billed?**
It is close for the content itself. Your bill also includes the system prompt, the chat template, tool definitions,
images, cached-token discounts and output you did not plan, and is priced at whatever the provider charges on the day.

**Can I use this commercially?**
Yes. Code is MIT, data is CC BY 4.0, corpus texts are under their own licences (see [DATA_LICENSE.md](DATA_LICENSE.md)).

## Licence

- Code (scripts, site, workflows): [MIT](LICENSE).
- Data (`data/`, `corpus/manifest.yaml`, generated `results.json` / `results.csv`): [CC BY 4.0](DATA_LICENSE.md).
- Corpus texts: their own licences, see [DATA_LICENSE.md](DATA_LICENSE.md).

Made by LynShen-Team
