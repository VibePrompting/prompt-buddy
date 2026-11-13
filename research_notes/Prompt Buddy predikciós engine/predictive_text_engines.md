# Predictive text / autocomplete engines and small local LMs for live Hungarian+English "ghost text" prompt completion (Windows, CPU, no admin, Python 3.14)

Research date: 2026-10-14. Wheel availability was verified locally on the target machine (Windows 11, Python 3.14.6, pip 26.1.2) with `pip download --only-binary=:all: --no-deps`. That is a first-hand check, labelled "[local pip check 2026-10-14]" below. Note: several WebFetch reads of PyPI listings were truncated and gave wrong answers (they said there were no cp314 wheels for ctranslate2 and onnxruntime-genai). The local pip check overrides them.

## Q1. Classical/statistical engines (KenLM, Presage, n-gram, SymSpell, trie/frequency completion). Can they learn incrementally from one user's text? How does Hungarian agglutination affect them?

### Takeaway
The only purpose-built "predictive text" engine is Presage (C++), and its pure-Python port is pressagio. Both are n-gram engines that learn from the user's own text, and pressagio installs on Py3.14 as a pure wheel. KenLM is a fast n-gram query and estimation library, but it is static (no incremental learning) and has no Windows wheel. For Hungarian, a word-level n-gram/trie layer built from the user's own prompt history is cheap and personal. However, agglutination splits the vocabulary into many inflected forms, so the n-gram counts stay sparse.

### Cited Findings
- **Presage**: "intelligent predictive text entry platform" with a modular, pluggable architecture whose language model can combine statistical, syntactic and semantic sources. It ships a `text2ngram` tool that builds n-gram databases (SQLite) from a training corpus. The FAQ says 1-, 2- and 3-gram tables "work well" and that the goal is to minimize keystrokes for a specific user by training on text that user produced — [Presage features](https://presage.sourceforge.io/features); [Presage FAQ (GitHub mirror)](https://github.com/Manouchehri/presage/blob/master/FAQ)
- From Presage 0.7, the smoothed n-gram predictor "learns on the fly" from the context and the text currently being entered (dynamic/incremental learning) — [Presage 0.7 news](https://presage.sourceforge.io/news/presage-0.7)
- Presage's latest documented version is 0.9.2~beta. It is old, C++, and distributed via SourceForge/OSDN/Debian. No Windows Python wheel was found — [Presage docs 0.9.2~beta](https://presage.sourceforge.io/documentation/presage/doc/html/index.html); [Debian source 0.9.1](https://sources.debian.org/src/presage/0.9.1-2.7/FAQ)
- **pressagio**: a pure-Python port of Presage (part of the Poio project). It predicts word completions for the last token from n-gram models, under the Apache-2.0 license. The repo has about 84 commits and gives no clear sign of recent maintenance — [cidles/pressagio](https://github.com/cidles/pressagio)
- pressagio 0.1.6 is available as `py2.py3-none-any` and downloads fine on Python 3.14 / Windows — [local pip check 2026-10-14]
- **KenLM**: the PyPI `kenlm` 0.3.0 (2025-04-07) is a source distribution only, with no wheels — [PyPI kenlm](https://pypi.org/project/kenlm/). `pip download --only-binary=:all: kenlm` on Py3.14/Windows: "No matching distribution found". It therefore needs an MSVC/C++ build toolchain — [local pip check 2026-10-14]. Reports of `kenlm` wheel build failures on Windows exist — [DeepPavlov MR](https://gitlab.deeppavlov.ai/deeppavlov/DeepPavlov/-/merge_requests/1580)
- **SymSpell (symspellpy 6.10.0)**: a pure-Python `py3-none-any` wheel installs on Py3.14 — [local pip check 2026-10-14]. (It is a spelling-correction / word-segmentation algorithm. Its prefix-completion use is not a documented feature. See Gaps.)
- **Trie/frequency building blocks with Py3.14 Windows wheels**: `marisa-trie` 1.4.1 (cp314 win_amd64, a compiled succinct trie with prefix search), `pygtrie` 2.6.2 (pure Python), `nltk` 3.10.3 (pure Python, includes `nltk.lm` n-gram models) — [local pip check 2026-10-14]
- **Hunspell-compatible morphology in pure Python**: `spylls` 0.1.7 (`py2.py3-none-any`) installs on Py3.14. It could load a Hungarian Hunspell dictionary (`hu_HU`) for morphology-aware suggestions — [local pip check 2026-10-14] (Hungarian dictionary quality and spylls speed were not verified.)

### Inferences
- The best fit for "predict the user's own phrasing" is a **personal n-gram + prefix trie** built from the user's prompt history (pressagio, or a few hundred lines on `marisa-trie`/dicts). It learns incrementally (just increment counts), costs about 0 ms on CPU, and is fully private. It also covers repeated boilerplate phrases exactly ("Kérlek, írd meg…", "Válaszolj magyarul"), which is where the biggest keystroke savings in prompts are likely.
- **Hungarian agglutination**: one lemma has many surface forms (case suffixes, possessives, verb conjugation; e.g. ház → házban, házamban, házainkból). Consequences:
  1. Word-level n-gram tables are much sparser than for English, so the next-word prediction has lower hit rate for a given corpus size.
  2. **Prefix completion of the current word** (completing "fejleszt" to "fejlesztés"/"fejlesztői") still works well from a frequency trie, but the right suffix depends on syntax. A frequency-only trie will often pick the most common form rather than the grammatically right one.
  3. Mitigations: (a) learn from the user's own text, because personal vocabulary is narrower; (b) phrase-level (multi-word) completion keyed on longer prefixes; (c) subword/BPE-level models (= small neural LMs) that compose suffixes; (d) optionally use a Hunspell `hu_HU` morphology via spylls to generate valid inflections.
  These are reasoned consequences. No measured study of Hungarian n-gram keystroke savings was found.
- KenLM is not worth the build pain for this use case. It is optimized for querying large static ARPA/binary models, and it cannot learn incrementally (the model must be re-estimated with `lmplz`).

### Gaps
- No measured keystroke-saving rates for Hungarian word prediction (Presage or otherwise) were found.
- No published Python package doing SymSpell-based *prefix completion* was verified. Using SymSpell for completion would be a custom adaptation (its strength is edit-distance lookup, useful for typo-tolerant prefix matching).
- pressagio's Py3.14 runtime compatibility (beyond install) and its maintenance status were not verified. Its last-release date was not obtained.
- No current Windows binary for Presage was located.

## Q2. Code-autocomplete architectures to borrow (Copilot ghost text, FIM, Continue.dev, Sourcegraph Cody, Tabby): documented design patterns

### Takeaway
Production ghost-text systems share a common recipe:
- debounce of about 150–250 ms, plus smart "trigger immediately" heuristics
- aggressive cancellation of stale requests (about 45% of Copilot requests are "typed through")
- a hard latency budget of about 150–300 ms for single-line results
- small models specialized for the completion format (FIM)
- prefix/suffix context budgeting
- post-processing (truncate at natural boundaries, drop repeats, drop low-confidence results)
- acceptance-rate telemetry as the main KPI (Cody about 30%)

All of these transfer directly to a prompt-completion tool.

### Cited Findings
- **GitHub Copilot (QCon SF 2024, David Cheney)**:
  - more than 400M completion requests/day, peak about 8,000 req/s, **mean response time <200 ms**
  - **about 45% of requests are "typed through"**: the user keeps typing and the response is obsolete. Copilot cancels them via HTTP/2 stream cancellation rather than waiting longer
  - triggering is a **hybrid debounce**: a fixed timer after keypresses, plus a lightweight prediction model that detects word boundaries, plus immediate requests on certain inputs

  — [InfoQ: GitHub Copilot presentation](https://www.infoq.com/presentations/github-copilot/)
- Copilot shows suggestions as "ghost text" (Tab accepts, typing dismisses). It prioritizes the active file plus snippets from neighbouring tabs ranked by similarity, and it re-ranks and filters suggestions. This comes from a secondary system-design write-up, not primary GitHub engineering — [techinterview.org system design](https://www.techinterview.org/post/3233474464/system-design-design-github-copilot-ai-code-assistant-code-completion-context-retrieval-model-serving-latency-privacy/). That source states an end-to-end budget of "<500 ms, ideally <300 ms", with model inference of 100–300 ms (secondary source, treat as indicative).
- **Continue.dev autocomplete defaults**:
  - `debounceDelay` 250 ms
  - `modelTimeout` 150 ms
  - `maxPromptTokens` 1024
  - `prefixPercentage` 0.3
  - `maxSuffixPercentage` 0.2
  - `multilineCompletions` "auto"/"always"/"never"
  - `onlyMyCode` true

  It recommends specialized FIM-trained models (Qwen2.5-Coder 1.5B/7B, Codestral, Mercury Coder) over larger general models, because "the models … are trained with a highly specific prompt format" — [Continue docs: autocomplete](https://docs.continue.dev/customize/deep-dives/autocomplete)
- **Sourcegraph Cody, "Lifecycle of a code AI completion" (2023-10-31)**:
  - Pipeline: Planning → Retrieval → Generation → Post-processing.
  - Single- vs multi-line decision by heuristics/Tree-sitter. Multi-line gets more latency budget.
  - Retrieval is a "sliding-window Jaccard similarity" over recent files. Embeddings were tried but deprioritized.
  - P75 latency was cut from 1.8 s to <900 ms via: token-limit tuning and stop words; streaming with early termination; connection reuse; async logging; limiting parallel requests; and **request recycling** when the document state stabilizes.
  - Post-processing: Levenshtein filter against repeating surrounding text; truncation at indentation/syntax boundaries; a confidence score from aggregated token probabilities.
  - Main KPI is the **acceptance rate (~30%)**. Partial acceptance is counted from ≥1 word. Retention of accepted text is tracked over time. A 50 ms latency regression was visible in telemetry within hours.
  - Moving from Claude Instant to StarCoder lowered latency and raised acceptance.
  - Cody's prompt engineering for Claude used XML tags, trimming trailing whitespace (fewer empty responses), and "putting words in Claude's mouth" (assistant prefill).

  — [Sourcegraph blog](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
- **Tabby**: a self-hosted, open-source Copilot alternative. Latest noted release v0.30 (2025-07-02), about 33.9k stars, active through Dec 2025. Its quick-start uses StarCoder-1B and it is GPU-oriented. CPU/Windows support was not documented on the README page read — [TabbyML/tabby](https://github.com/TabbyML/tabby)

### Inferences
These are the design patterns to adopt for Prompt Buddy.
- **Two tiers**:
  1. A local n-gram/trie runs on *every keystroke* (≈0 ms) for current-word and phrase completion.
  2. A local small LM or Claude Haiku runs after a debounce (about 200–300 ms of idle typing, or immediately after a space/punctuation as a word-boundary trigger, à la Copilot) for sentence-level continuations.
- **Cancellation is mandatory**: abort or ignore any in-flight request when the text changes. Expect about 40–50% of requests to be wasted (Copilot data).
- **Prefix-reuse cache**: if the user types characters that match the beginning of the currently shown suggestion, keep showing the remainder without a new request. This is the "typed-through" fast path. Also cache by the exact prefix string (LRU).
- **Stop conditions** for prompts (an analog of Cody's line/indent truncation): end of sentence ('.', '?', '!'), newline, or N words (e.g. ≤8–12 words). Cap `max_tokens` small (e.g. 16–24) for latency.
- **Filters**: drop suggestions that repeat text already in the prompt (Levenshtein), drop low-probability suggestions (mean token logprob threshold), and drop language mismatches (a Hungarian prefix must not get an English suffix).
- **Telemetry**: track shown/accepted/partially-accepted (word-by-word accept, e.g. Ctrl+→) and keystrokes saved. Use these to tune debounce and thresholds, and feed accepted text back into the personal n-gram model.
- **FIM**: relevant if the user edits in the middle of the prompt. General small chat models are not FIM-trained, while coder models (Qwen2.5-Coder) are FIM-trained but code-centric. For prose, plain prefix continuation with a base (non-instruct) model is the simplest.
- **Claude Haiku as the tier-2**: Cody's experience shows that assistant prefill (put the user's text as the start of the assistant turn) plus short `max_tokens` plus stop sequences is the established trick for using a chat API as a completer.

### Gaps
- No primary GitHub engineering post with exact Copilot debounce milliseconds or cache design was found. The "lightweight word-boundary prediction model" is described only qualitatively.
- Continue's caching (LRU prefix cache) and context-retrieval internals were not documented on the docs page read. They are in source code (`core/autocomplete`), which was not inspected.
- Tabby CPU latency and Windows support were not verified.

## Q3. Small local LMs on CPU: runtimes (llama.cpp / llama-cpp-python, ONNX Runtime GenAI, CTranslate2, transformers) and models; Windows/Py3.14 installability, speed

### Takeaway
All four runtimes now install on Windows + Python 3.14 from prebuilt wheels with no compiler and no admin rights [local pip check]. llama-cpp-python is the most practical: one `py3-none-win_amd64` wheel from the official CPU index, GGUF models, prompt (KV) cache reuse. Realistic sub-2B models in Q4 quantization generate roughly 10–30 tok/s on a modest CPU (Raspberry Pi 5 ≈ 8–12 tok/s for 1–1.7B models). A 5–10-token ghost completion is therefore plausible within about 0.3–1 s on a laptop, but this was not measured on the target hardware.

### Cited Findings
- **Runtime installability on Windows / Python 3.14.6** — [local pip check 2026-10-14]:
  - `llama-cpp-python` 0.3.36: `llama_cpp_python-0.3.36-py3-none-win_amd64.whl` (7.4 MB) from `--extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu`. It is a version-agnostic wheel (ctypes binding), so Py3.14 works without a compiler.
  - `onnxruntime-genai` 0.18.0: `cp314-cp314-win_amd64` wheel; `onnxruntime` 1.31.0 cp314 win_amd64.
  - `ctranslate2` 4.8.3: cp314 win_amd64 wheel.
  - `torch` 2.14.1 cp314 win_amd64 (118 MB CPU wheel); `transformers` 5.19.0 (pure); `tokenizers` 0.23.3 (abi3 win_amd64); `sentencepiece` 0.2.2 cp314 win_amd64.
- llama-cpp-python 0.3.36 was released 2026-10-01. On main PyPI it is **source-only** (needs Visual Studio/MinGW; w64devkit is suggested if the compiler setup fails). Prebuilt CPU wheels come from the extra index above — [PyPI llama-cpp-python](https://pypi.org/project/llama-cpp-python/); [CPU wheel index](https://abetlen.github.io/llama-cpp-python/whl/cpu/llama-cpp-python/). Older versions (e.g. 0.3.18/0.3.19) had per-Python cp310–cp314 wheels; 0.3.36 uses a single `py3-none` wheel — [same index](https://abetlen.github.io/llama-cpp-python/whl/cpu/llama-cpp-python/)
- Third-party wheel collections also exist: AIencoder/llama-cpp-wheels (claims about 8,333 wheels incl. Py3.14 and AVX/AVX2/AVX512 variants) and sergey21000/llama-cpp-python-wheels. These are unofficial, so supply-chain trust is a concern — [HF AIencoder/llama-cpp-wheels](https://huggingface.co/datasets/AIencoder/llama-cpp-wheels/commit/ab94b2c35c406275e24727f71f97d9e01d8581e0); [sergey21000 wheels](https://github.com/sergey21000/llama-cpp-python-wheels)
- **CPU throughput (Raspberry Pi 5, Ollama/llama.cpp, Q4_K_M)**: Qwen2.5 1.5B 9.97 tok/s; Llama 3.2 1B-instruct 11.22; SmolLM2 1.7B 8.23; Gemma3 1B 11.53; BitNet b1.58 2B 8.13 (bitnet.cpp) — [Stratosphere IPS RPi LLM performance notes](https://stratospherelinuxips.readthedocs.io/en/develop/_sources/immune/research_rpi_llm_performance.md.txt). RPi 5 is much weaker than a modern x86 laptop CPU, so this is a lower bound.
- Qwen2.5-0.5B on a 2-vCPU system with llama.cpp: about 30.5 tok/s generation and about 77 tok/s prompt processing. Qwen2.5-0.5B variants via llama-cpp-python, 8 threads, ctx 512: 12.5–16.7 tok/s. These come from search-result snippets of community benchmark pages (not read in full; treat as indicative) — [edge-cpu-gguf-tuner](https://clawhub.ai/orionshaowswmw/edge-cpu-gguf-tuner); [dispatchAI/speed-benchmark](https://huggingface.co/datasets/dispatchAI/speed-benchmark)
- **Models (license / Hungarian)**:
  - **Qwen3-0.6B and Qwen3-1.7B** (2025-04-29): Apache-2.0, 32K context. Qwen3 lists **Hungarian** among its 119 supported languages (Uralic family) — [Qwen3 blog](https://qwenlm.github.io/blog/qwen3/)
  - **EuroLLM-1.7B** (2024-09-24): Apache-2.0, 1.657B params (1.133B non-embedding). It covers 35 languages including **Hungarian**; FLORES-200 MT average 86.89. An Instruct variant exists. It is not preference-aligned — [HF utter-project/EuroLLM-1.7B](https://huggingface.co/utter-project/EuroLLM-1.7B)
  - **Gemma 3**: sizes 270M, 1B, 4B, 12B, 27B. A search summary of NVIDIA's model card claims 140+ languages across sizes — [NVIDIA Gemma-3-1b-it model card](https://build.nvidia.com/google/gemma-3-1b-it/modelcard). My prior knowledge is that Google described 1B as English-focused and 4B+ as multilingual. This conflicts with the summary and was not verified against the primary Google model card. The Google Gemma docs now also list Gemma 3n and **Gemma 4** — [ai.google.dev Gemma docs](https://ai.google.dev/gemma/docs/core)
  - **PULI LlumiX Llama-3.1** (NYTK): 8.03B, continually pretrained from Llama 3.1 8B Instruct on 8.08B words of Hungarian, 16K context. That is too large for low-latency CPU ghost text — [featherless.ai model page](https://featherless.ai/models/NYTK/PULI-LlumiX-Llama-3.1)
  - **PULI-GPT-3SX** (NYTK, 2023): 6.85B params, GPT-NeoX, 36.3B words, **CC-BY-NC-4.0 (non-commercial)**, 2048 context — [HF NYTK/PULI-GPT-3SX](https://huggingface.co/NYTK/PULI-GPT-3SX)
  - **Racka** (2026): a Hungarian adaptation of **Qwen3-4B** via LoRA continual pretraining. It uses a replaced/adapted tokenizer with "substantially improved tokenization fertility for Hungarian". It was trained on 160B tokens (44% HU) and won the best paper award at MSZNY 2026. The abstract reports only "modest but stable" gains. Model availability was not stated in the abstract — [arXiv 2601.01244](https://arxiv.org/abs/2601.01244)
- Continue recommends Qwen2.5-Coder 1.5B as the open local autocomplete model (FIM-trained) — [Continue docs](https://docs.continue.dev/customize/deep-dives/autocomplete)

### Inferences
- **Recommended local stack to prototype**: llama-cpp-python CPU wheel plus a Q4_K_M GGUF of **Qwen3-0.6B / Qwen3-1.7B (base)** or **EuroLLM-1.7B (base)**. Use base (non-instruct) models for raw continuation. Keep a persistent `Llama` instance and reuse the KV cache for the growing prefix, so only new tokens need prompt processing. Generate with `max_tokens` about 12–20 and stop at `.`/`\n`.
- Rough latency arithmetic (not measured):
  - At about 20 tok/s generation, 8 tokens ≈ 0.4 s, plus prompt processing of new tokens only (with cache reuse).
  - Hungarian costs more tokens per word than English for non-Hungarian-optimized tokenizers (implied by Racka's tokenizer-fertility motivation), so a 6-word Hungarian completion may need about 12–20 tokens.
  - That makes a local 0.6–1.7B model roughly comparable to Haiku's about 1 s for sentence-level completion. It is not clearly faster, but it is offline/free/private. For word-level completion, the n-gram/trie layer is far faster.
- ONNX Runtime GenAI and CTranslate2 are viable alternatives with cp314 wheels, but they need model conversion (ONNX/CT2 format). llama.cpp's GGUF ecosystem has the most ready-made quantized models. transformers+torch works but is the heaviest (118 MB torch wheel, slower CPU inference, larger RAM).
- 7–8B Hungarian models (PULI LlumiX, PULI-GPT-3SX) are too slow for keystroke-level ghost text on CPU, and PULI-GPT-3SX is non-commercial.

### Gaps
- **No first-hand latency measurement on the target laptop**. Strongly recommended: benchmark Qwen3-0.6B/1.7B and EuroLLM-1.7B Q4_K_M via llama-cpp-python, measuring time-to-first-token with and without prefix-cache reuse, and tok/s for 16-token completions.
- Exact Hungarian tokenizer fertility (tokens/word) for Qwen3, EuroLLM, Gemma and Llama 3.2 was not found in sources read.
- Whether a GGUF for Racka exists, or whether its weights are public, was not verified.
- ONNX Runtime GenAI CPU benchmarks for these small models on Windows were not found.
- Gemma 3 1B language coverage is conflicting (see above). Gemma 4 small sizes and their Hungarian support were not researched.
- Llama 3.2 1B officially supports 8 languages (my prior knowledge; Hungarian is not among them). This was not verified in this session.

## Q4. Is there evidence that a small local model gives acceptable Hungarian completions?

### Takeaway
**Evidence is missing.** No source was found that evaluates ≤2B models on Hungarian next-phrase/autocomplete quality. Indirect evidence:
- Some small models explicitly include Hungarian in training: Qwen3 and EuroLLM.
- Hungarian benchmarks exist (HuLU, OpenHuEval), but the results found are for larger models.
- Hungarian-specific research still targets 4B–8B models (Racka, PULI LlumiX).

This suggests sub-2B Hungarian quality is a known weak spot.

### Cited Findings
- EuroLLM-1.7B was trained with Hungarian among 35 languages. It scores 86.89 average on FLORES-200 translation, but its general-reasoning scores are modest (ARC-Challenge ≈0.35, below Gemma-2B) — [HF EuroLLM-1.7B](https://huggingface.co/utter-project/EuroLLM-1.7B)
- Qwen3 lists Hungarian among 119 supported languages, but no per-language quality numbers for 0.6B/1.7B were found — [Qwen3 blog](https://qwenlm.github.io/blog/qwen3/)
- OpenHuEval is a benchmark for Hungarian-specific LLM capability, and HuLU is a Hungarian language-understanding benchmark. Neither was found to report sub-2B generation quality for autocomplete — [OpenHuEval arXiv 2503.21500](https://arxiv.org/pdf/2503.21500)
- The Racka authors (2026) report only "modest but stable" Hungarian adaptation gains even at 4B, and needed a new tokenizer for Hungarian efficiency — [arXiv 2601.01244](https://arxiv.org/abs/2601.01244)
- NYTK's Hungarian LLMs are 6.85B–8B (PULI-GPT-3SX, PULI LlumiX). No sub-2B PULI model was found in this session — [HF PULI-GPT-3SX](https://huggingface.co/NYTK/PULI-GPT-3SX); [PULI LlumiX](https://featherless.ai/models/NYTK/PULI-LlumiX-Llama-3.1)

### Inferences
- Expect a 0.6–1.7B model to produce grammatically plausible but generic Hungarian continuations. The risks are wrong suffix agreement, code-switching to English, and bland phrasing. It will not reproduce the user's personal phrasing unless conditioned on it.
- **Practical mitigation**:
  - Put a few of the user's own past prompts (retrieved by similarity, as in Cody's Jaccard retrieval) in front of the prefix as few-shot context, which steers style.
  - Accept LM suggestions only above a confidence threshold.
  - Let the personal n-gram layer win for exact phrase matches.
  - Optional later step: LoRA fine-tune a small base model on the user's own prompt history. This is not researched here.
- Because quality is unproven, the safest architecture is: personal n-gram/trie (instant, word plus phrase) → optional local small LM (evaluated by an A/B acceptance-rate test) → Claude Haiku 4.5 for sentence-level ghost text when online. Build a small Hungarian eval: hold out 100–200 real user prompts, cut each at random points, and measure exact-match/accepted-word rate and keystrokes saved per engine.

### Gaps
- No public measurement of Hungarian autocomplete acceptance or keystroke savings for any small LM. This must be measured in-house.
- No comparison of Qwen3-0.6B/1.7B vs EuroLLM-1.7B vs Gemma 3 1B on Hungarian text perplexity was found.
- huBERT (an NYTK encoder model) was not researched in depth. As an encoder (masked LM) it is not suited to left-to-right generation and could at most rerank candidates (an inference, not a sourced claim).
- OpenEuroLLM (an EU project) model releases as of Oct 2026 were not checked.
