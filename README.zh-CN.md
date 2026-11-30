# llm-token-ruler

同一段文字（重点是中文）在各家大模型上切成多少 token、实际花多少钱。只用官方分词器和官方计数接口来数。

**网站：** https://lynshen-team.github.io/llm-token-ruler/ （英文版 [/en/](https://lynshen-team.github.io/llm-token-ruler/en/)）· **English:** [README.md](README.md)

## 数据地址

| 文件 | 固定网址 |
|---|---|
| 结果 JSON（全部模型、全部语料） | `https://lynshen-team.github.io/llm-token-ruler/v1/results.json` |
| 结果 CSV（每个模型每段语料一行） | `https://lynshen-team.github.io/llm-token-ruler/v1/results.csv` |
| `results.json` 的 JSON Schema | `https://lynshen-team.github.io/llm-token-ruler/v1/results.schema.json` |
| 原始计数 | `https://lynshen-team.github.io/llm-token-ruler/v1/measurements.json`（[schema](https://lynshen-team.github.io/llm-token-ruler/v1/measurements.schema.json)） |
| 语料原文 | `https://lynshen-team.github.io/llm-token-ruler/v1/corpus/<样本>.txt` |

`v1` 路径下的结构不会做不兼容的改动，要改就另开 `v2`，`v1` 保留。网站每天重建，费用跟着最新价格走；token 数只有经过 PR 审核才会变。

```sh
curl -s https://lynshen-team.github.io/llm-token-ruler/v1/results.json \
  | jq '.models[] | select(.method) | {name, 每千汉字: .zh.tokens_per_1k_hanzi}'
```

字段说明见 [README.md](README.md#use-the-data) 和 [results.schema.json](schema/results.schema.json)。

## 测量口径

- **只用官方来源。**
  - OpenAI：用 [tiktoken](https://github.com/openai/tiktoken)，只用于 `tiktoken.encoding_name_for_model()` 能对上编码的模型。
  - DeepSeek、通义千问、智谱 GLM、Kimi、MiniMax、阶跃星辰、Mistral：用各家在 Hugging Face 官方账号发布的分词器文件，只用在与开源版本同名的 API 模型上（见 [`config/methods.yaml`](config/methods.yaml)），并记录文件的 commit 和 SHA-256。
  - Anthropic、OpenAI 新模型、Google Gemini、xAI、字节豆包、阿里闭源千问、智谱闭源 GLM：用各家的 token 计数接口，仓库里有对应 key（secret）时由定时任务调用。
  - 以上都覆盖不到的模型标“未测”，不估算，也不拿相近模型代替。
- **数纯文本。** 不加对话模板，不加开头结尾的特殊 token。计数接口数的是整个请求，所以每段文字都会在同样的请求里再数一次只有字母 `x` 的情况，报告 `count(文本) − count("x") + 1`，扣掉消息外壳；`x` 是 1 个 token 时结果精确。
- **单位。**
  - 字符数 = Unicode 字符数；汉字数 = 汉字（Han 文字）的个数；字数 = 按 Word 的中文字数规则（每个中日韩字符或全角标点算 1，每串连续的其他字母或数字算 1）；英文词数 = 拉丁字母单词和数字。
  - “每千汉字多少 token” = 现代中文样本的 token 总数 ÷ 汉字总数 × 1000，标点等非汉字的 token 也算在里面；“每百万 token 约多少汉字”是它的倒数。
  - 每段语料也有各自的单位：中文按汉字，日文和代码按字符，英文按词，中英混排按字数。
- **费用。** 每单位 token 数 × 1 万 × 每百万 token 单价 ÷ 100 万。单价取 [ai-almanac](https://github.com/LynShen-Team/ai-almanac/tree/main/prices) 的主价格（`prices[0]`：标准档、不分区域），币种照官方原样；`converted` 里的人民币、美元是按 `prices.fx` 的欧洲央行参考汇率换算的，只供比较。输出费用假设模型输出的是同样的文字。
- **哪些模型。** llm-pricebook 里所有没被弃用的模型。网站第一屏只比在售、价格不为 0 的模型。

## 语料

11 段固定文本在 [`corpus/texts/`](corpus/texts/)，来源、具体版本和许可证写在 [`corpus/manifest.yaml`](corpus/manifest.yaml)。每段的字符数、汉字数、字数、英文词数在 `results.json` → `corpus[].stats` 和网站上。

| 样本 | 内容 | 许可证 |
|---|---|---|
| `zh-news` | 中文维基新闻两篇 | CC BY 4.0 |
| `zh-chat` | 用户和助手的对话，本项目自写 | CC0 1.0 |
| `zh-wiki` | 中文维基百科“大熊猫” | CC BY-SA 4.0 |
| `udhr-zh` / `udhr-en` | 《世界人权宣言》序言和第 1–10 条，联合国中文、英文正式文本 | 公有领域（联合国文件） |
| `zh-classical` | 《史记·项羽本纪》开头，文言，繁体 | 公有领域（维基文库标点 CC BY-SA 4.0） |
| `zh-en-tech` | 中文维基百科“Git”，中英混排 | CC BY-SA 4.0 |
| `ja-wiki` | 日文维基百科“機械学習” | CC BY-SA 4.0 |
| `ja-literature` | 夏目漱石《我是猫》开头（青空文库） | 公有领域 |
| `code-python` | CPython `Lib/textwrap.py` | PSF 2.0 |
| `code-zh-comments` | 带中文注释的 Python，本项目自写 | CC0 1.0 |

`zh-news`、`zh-chat`、`zh-wiki`、`udhr-zh` 合起来是“现代中文合计”。

## 自动重测

- [`measure.yml`](.github/workflows/measure.yml) 每天跑一次：下载最新的分词器文件重新计数，和 [`data/measurements.json`](data/measurements.json) 比较。任何一个数变了（分词器文件更新、`uv.lock` 里的 tiktoken 升级、语料修改），就把新结果推到 `measure/auto` 分支，并开一个带 `measurement` 标签的 issue 列出每一处变化、附上分支链接（仓库允许 Actions 开 PR 时改为开 PR），由维护者审核后合并。
- 每周一另外调用一次各家的计数接口（只调有 key 的）。
- [`pages.yml`](.github/workflows/pages.yml) 每天用最新价格重建网站。
- [`ci.yml`](.github/workflows/ci.yml) 每次推送和 PR 都按 JSON Schema 校验语料清单、原始计数和生成的结果。

自己跑（需要 Python 3.12 和 [uv](https://docs.astral.sh/uv/)）：

```sh
uv run scripts/measure_local.py      # 官方开源分词器，不需要 key
ANTHROPIC_API_KEY=... uv run scripts/measure_api.py --provider anthropic
uv run scripts/build.py              # 输出到 dist/
```

## 常见问题

**一个汉字是几个 token？**
看分词器。在这里的现代中文样本上（2026-11-30），从每个汉字约 0.68 个 token（Kimi K3）到 1.11 个（Mistral Small 4）不等，OpenAI 的 o200k_base 约 0.94 个。当前各模型的数字见网站第一屏，或 `results.json` 里的 `zh.tokens_per_1k_hanzi`。生僻字通常比常用字占的 token 多。

**为什么不同模型差这么多？**
每家的词表不一样。中文训练得多的分词器会把常用的两字词、三字词整个存成一个 token，一句话用的 token 就少；中文词条少的分词器每个字至少一个 token，不认识的字还要拆成两三个字节 token。

**英文也差这么多吗？**
差得少。比较 `udhr-en` 和 `udhr-zh`：同一段话的英文版在各模型上的 token 数很接近，中文版差距明显更大。

**token 少就一定便宜吗？**
不一定。费用 = token 数 × 单价，而各家单价的差距比 token 数的差距大得多。所以网站两个都列，费用也按每个模型自己的 token 数算。

**为什么有的模型标“未测”？**
厂商既没有发布对应的分词器文件，也没有不用 key 就能调的计数接口，或者 key 还没加到仓库里。我们不拿相近模型的结果去猜。

**为什么不套对话模板？**
各模型、各接口版本的模板都不一样，而且每次请求只多固定几个 token。只数纯文本，才能看清分词器对内容本身做了什么。

**这就是实际账单吗？**
对内容本身来说很接近。实际账单还包括系统提示词、对话模板、工具定义、图片、缓存折扣和输出长度，并按厂商当天的价格计费。

**可以商用吗？**
可以。代码 MIT，数据 CC BY 4.0，语料按各自许可证（见 [DATA_LICENSE.md](DATA_LICENSE.md)）。

## 许可证

- 代码（脚本、网站、工作流）：[MIT](LICENSE)。
- 数据（`data/`、`corpus/manifest.yaml`、生成的 `results.json` / `results.csv`）：[CC BY 4.0](DATA_LICENSE.md)。
- 语料原文：各自的许可证，见 [DATA_LICENSE.md](DATA_LICENSE.md)。

Made by LynShen-Team
