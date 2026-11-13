# Two-tier (fast local + cloud LLM) architecture for real-time text prediction/completion

Research date: 2026-10-14. Context: Prompt Buddy = Windows desktop overlay, Python 3.14 + PySide6, CPU only, no admin; today uses Claude Haiku 4.5 (~1 s) for completion/scoring, Sonnet 5.5 for edits, plus a local word-frequency vocabulary.
Dating convention: each finding carries its source year where known; anything before 2024 is marked **[older]**.

## Q1. How do production systems (Copilot, Gboard/SwiftKey/Apple, Grammarly, Continue/Tabby, Cursor Tab, Microsoft Word, Gmail) architect inline suggestions, and what latency do they treat as acceptable?

### Takeaway
Every production system splits work by latency budget: on-device/local layers answer in ~20-100 ms (keyboards, Grammarly, Gmail Smart Compose targets), while cloud inline completion runs in the ~250-900 ms range (Cursor p50 260 ms, Cody p75 < 900 ms) and is hidden behind debounce, caching, and streaming. A 1 s cloud round trip is at or above the slow end of what code assistants ship, so the local tier has to cover the "instant" experience on its own.

### Cited Findings
**Latency thresholds (hard numbers found)**
- Gboard (2018) **[older]**: the on-device next-word model has to respond within **20 ms**, stay at tens of MB, and use little CPU. Production model: a single-layer CIFG-LSTM with 670 units, 1.4 M params, 10 k vocab, **1.4 MB after quantization**. — [Hard et al., Federated Learning for Mobile Keyboard Prediction](https://ar5iv.labs.arxiv.org/abs/1811.03604)
- Gmail Smart Compose (KDD 2019) **[older]**: requires **p90 latency < 60 ms**, based on the ~0.1 s threshold at which users perceive responsiveness. Moving compute to TPUs brought average latency down to tens of ms. — [Chen et al., Gmail Smart Compose: Real-Time Assisted Writing](https://ar5iv.arxiv.org/html/1906.00080); [arXiv PDF](https://arxiv.org/pdf/1906.00080)
- Grammarly (Apr 2025): real-time grammar suggestions have to arrive in **< 100 ms**. The on-device model needs **at least 50 tokens/s**. They achieved ~210 tok/s on an M2 Mac with a ~1B-param Llama-based model at 4-bit quantization (−70 % memory). — [Grammarly Engineering: Efficient on-device writing assistance](https://www.grammarly.com/blog/engineering/efficient-on-device-writing-assistance/); [On-device models at scale](https://www.grammarly.com/blog/engineering/on-device-models-scale/)
- Cursor Tab "Fusion" model (date per blog; approx. early 2025): server **p50 latency went from 475 ms to 260 ms**, and context grew from 5.5 k to 13 k tokens. Original framing of the problem: the suggestion has to arrive before the next keystroke makes it stale. — [Cursor blog: Tab update](https://cursor.com/en/blog/tab-update)
- Sourcegraph Cody (Oct 2023) **[older]**: cut single-line completion **p75 end-to-end from 1.8 s to < 900 ms**. — [Sourcegraph: The lifecycle of a code AI completion](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
- GitHub Copilot (Oct 23 2025): the new custom completions model delivered **35 % lower latency** and 3x throughput. GitHub states no absolute ms target. — [GitHub blog: The road to better completions](https://github.blog/ai-and-ml/github-copilot/the-road-to-better-completions-building-a-faster-smarter-github-copilot-with-a-new-custom-model/)
- UNVERIFIED / secondary only: "production systems aim for < 200 ms" and "latency above 600 ms collapses accept rate" come from a system-design interview site and a glossary, not from GitHub. Do not cite these as Copilot facts. — [techinterview.org](https://www.techinterview.org/post/3233474464/system-design-design-github-copilot-ai-code-assistant-code-completion-context-retrieval-model-serving-latency-privacy/)
- Copilot Arena (2025) uses "a sampling strategy optimized to reduce latency" and reports that slower completions get fewer votes. The abstract gives no concrete numbers. — [Copilot Arena, arXiv 2502.09328](https://arxiv.org/abs/2502.09328)

**Architecture patterns**
- Gboard **[older]**: the legacy system was a **5-gram FST LM** (1.25 M n-grams, 164 k unigrams, Katz smoothing) augmented with personal history, contacts, and email models. A federated CIFG-LSTM replaced it. Top-1 recall in a live experiment: n-gram 5.24 %, server-trained CIFG 5.76 %, federated CIFG 5.82 % (top-3: 11.05 / 13.63 / 13.75 %). — [Hard et al. 2018](https://ar5iv.labs.arxiv.org/abs/1811.03604)
- Gboard (2023): all next-word-prediction neural LMs in Gboard are trained with federated learning **with differential privacy guarantees**, across more than 20 LMs. — [Xu et al., Federated Learning of Gboard LMs with DP, arXiv 2305.18465](https://arxiv.org/pdf/2305.18465)
- Caveat: a 2022 paper shows attacks that recover user text from the federated updates of the Gboard next-word model. "Federated" does not automatically mean "private". — [arXiv 2210.16947](https://arxiv.org/pdf/2210.16947)
- Gmail Smart Compose **[older]**: a **hybrid of a personal n-gram model and a global neural LM**, combined by linear interpolation P = α·P_personal + (1−α)·P_global with the best α ≈ 0.4. This gave +6 % relative CTR and +10 % relative ExactMatch. A suggestion is shown only when the **length-normalized log-probability confidence exceeds a threshold**. Encoder states for the **prefix are cached** between keystrokes. — [Chen et al. 2019](https://ar5iv.arxiv.org/html/1906.00080)
- Apple iOS 17 (2023) **[older]**: autocorrect and inline predictive text run on an **on-device transformer LM**. Inline predictions are accepted with space, and the model learns the user's frequent phrases on device. — press coverage of WWDC 2023, e.g. [iMore](https://www.imore.com/ios/ios-17/apple-is-fixing-autocorrect-with-ios-17) (secondary source. I did not fetch an Apple ML Research primary page).
- Grammarly: spelling and grammar moved on-device, motivated by offline use ("Wi-Fi cuts out"), privacy, and real-time feel. Complex rewrites stay in the cloud for now, and compressing them for local use is a future plan. This is the same local-fast/cloud-heavy split Prompt Buddy is considering. — [Grammarly 2025](https://www.grammarly.com/blog/engineering/efficient-on-device-writing-assistance/)
- Microsoft Word/Outlook text predictions: grey inline text, Tab accepts, Esc rejects. The model uses the current document's context and adapts to the user's style. The service is cloud-side, but "data does not leave the tenant boundary" and content isn't stored or seen by humans unless donated via feedback. No latency or architecture details are published. — [Microsoft Support: Editor text predictions in Word](https://support.microsoft.com/en-us/Word/editor-text-predictions-in-word)
- Continue.dev: **debounce** (config `debounceDelay`, docs example 250 ms) means it doesn't fire on every keystroke. A **cache** reuses the completion for a cursor position it has already seen, so backspace instantly re-shows the old suggestion. Post-processing strips special tokens, stops early, fixes indentation, and drops repetitive output. Other knobs: `maxPromptTokens`, `modelTimeout`, `prefixPercentage`, `maxSuffixPercentage`, `useCache`. — [Continue docs: How autocomplete works](https://docs.continue.dev/ide-extensions/autocomplete/how-it-works)
- Sourcegraph Cody **[older]**:
  - Single-line requests go to a fast model. Multi-line requests accept higher latency for quality, which amounts to **routing by request type**.
  - **Streaming with early termination**: the response is cut once the model starts generating content past the logical unit.
  - About **1 in 10 requests is served by recycling a previous completion** when the document changed only minimally.
  - TCP/HTTP connection reuse at every hop.
  - Post-processing uses Levenshtein dedup, syntactic truncation, LLM token probabilities, and regex filters.
  - Lesson learned: over-filtering makes users say "it doesn't work".
  - — [Sourcegraph 2023](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
- Cursor: **speculative edits** use the existing file content as draft tokens, reaching ~1,000 tok/s on a 70B model (~13x). This only helps when the output largely copies the input, as in edit/rewrite tasks. — [Cursor: Instant apply](https://cursor.com/blog/instant-apply)
- UNVERIFIED (secondary blog): "Cursor retrains Tab with RL every 90 minutes from accepts/rejects." The Cursor tab-update page I fetched does not state this. — [theaiengineer.substack.com](https://theaiengineer.substack.com/p/how-cursor-actually-works)

### Inferences
- The latency tiers line up consistently: < 20 ms for a word prediction on a keyboard, < 60-100 ms for phrase or grammar suggestions, and ~250-900 ms for cloud multi-token completion. For Prompt Buddy: the **local layer (n-gram/word-frequency) should own the < 50 ms word/phrase completion**. Cloud completion (~1 s on Haiku 4.5) is only viable as a "second wave" suggestion that replaces or extends the local one, and it must be cache- and debounce-protected.
- Gmail's α-interpolation of a personal n-gram with a global LM maps directly onto "local word-frequency vocab + LLM". Use the local model to rerank or filter LLM candidates, or to backfill them, and show a candidate only above a confidence threshold.
- The Cody/Continue pattern carries over directly to a PySide6 app: debounce → cancel stale in-flight request → check cache keyed by prefix → stream → truncate early → post-filter. All of it runs client-side, with no server needed.

### Gaps
- No primary source found for Copilot's absolute latency SLO (ms) or debounce value. The Copilot client is closed-source.
- Tabby docs/source not fetched (search returned nothing relevant). No data on Tabby's debounce or cancellation.
- SwiftKey architecture (n-gram + neural hybrid) not found in a primary source this session.
- No Apple Machine Learning Research primary page fetched on the iOS 17 transformer LM (size, latency).
- Microsoft Word predictions: no published latency or model info.

## Q2. Request scheduling, caching, cascades/routing, streaming, cost control: what does research and practice say, and does it apply to a single-user app?

### Takeaway
Cascade/routing research (FrugalGPT, RouteLLM) reports 2x to ~98 % cost reductions, but it relies on learned scorers and preference data built for high-volume servers. For a single-user app, the transferable parts are the cheap ones: a completion cache, a rule- or confidence-based escalation (local → Haiku → Sonnet), and per-task model choice. Speculative decoding needs control over inference, so with a hosted API it is not applicable except as an idea ("speculative edits" style output reuse).

### Cited Findings
- **FrugalGPT** (2023) **[older]** names three strategies. **Prompt adaptation** shortens prompts. **LLM approximation** uses completion caches or cheaper fine-tuned models. **LLM cascade** queries models from cheap to expensive and stops when a learned scorer judges the answer reliable. It matches GPT-4 quality with **up to 98 % cost reduction**, or gains +4 % accuracy at equal cost. — [Chen, Zaharia, Zou, arXiv 2305.05176](https://arxiv.org/abs/2305.05176)
- **RouteLLM** (ICLR 2025) trains a router on human preference data plus augmentation to choose between a strong and a weak LLM per query. It gets **>2x cost reduction** without quality loss on MT-Bench/MMLU, and the routers transfer when the strong/weak models are swapped at test time. — [RouteLLM, arXiv 2406.18665](https://arxiv.org/html/2406.18665v2); [ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/5503a7c69d48a2f86fc00b3dc09de686-Abstract-Conference.html)
- **Confidence-gated display**: Smart Compose shows a suggestion only when length-normalized log-prob exceeds a threshold. — [Chen et al. 2019](https://ar5iv.arxiv.org/html/1906.00080) **[older]**
- **Routing by request type**: Cody sends single-line requests to a fast model and multi-line requests to a slower, higher-quality one. — [Sourcegraph 2023](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion) **[older]**
- **Completion cache / prefix reuse**:
  - Continue reuses the completion when the cursor returns to a position it has already seen. — [Continue docs](https://docs.continue.dev/ide-extensions/autocomplete/how-it-works)
  - Cody recycles a previous completion for ~10 % of requests. — [Sourcegraph 2023](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
  - Smart Compose caches prefix encoder states. — [Chen et al. 2019](https://ar5iv.arxiv.org/html/1906.00080)
- **Debounce**: Continue's documented example is `debounceDelay: 250` ms. — [Continue docs (search snippet of config reference)](https://docs.continue.dev/ide-extensions/autocomplete/how-it-works)
- **Cancellation of stale requests**: general web practice uses an AbortController-style cancel to avoid race conditions where an older response overwrites a newer one. — [macmyths.com (secondary, general practice)](https://macmyths.com/autocomplete-search-debouncing-caching-and-request-limits-explained/). I found no primary vendor doc that details cancellation (Continue's doc page does not describe it).
- **Streaming + early stop**: Cody streams and cuts the response as soon as a logical unit is complete. — [Sourcegraph 2023](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
- **Speculative decoding / speculative edits**: Cursor uses the original text as the draft and gets ~13x speedup for edits. — [Cursor: Instant apply](https://cursor.com/blog/instant-apply). Classic speculative decoding (small draft model + large verifier, identical output distribution) is Leviathan et al. 2022, [arXiv 2211.17192](https://arxiv.org/abs/2211.17192) **[older; cited from prior knowledge, not re-fetched this session]**.

### Inferences
- In a single-user app there is too little traffic to train a RouteLLM-style router. A **rule-based cascade** is realistic:
  1. The local n-gram/frequency layer always answers instantly.
  2. Haiku is called only after debounce, and only when the local confidence is low or the user pauses.
  3. Sonnet runs only for explicit "edit/rewrite" actions.
  
  Logged accept/reject data could later feed a small logistic-regression gate (FrugalGPT-style scorer). This last step is an inference, not tested.
- The "speculative edits" idea applies to Sonnet edit requests: since much of the output repeats the input, a **diff-style output format** cuts output tokens and therefore latency. With the Anthropic API you cannot supply draft tokens. This is an inference. Anthropic docs were not checked for any predicted-output feature, so treat it as unknown.
- Recommended client loop (synthesis of the Continue, Cody, and Gmail patterns):
  1. Keystroke → instant local suggestion.
  2. Debounce of ~200-300 ms.
  3. Look up the completion cache keyed on a normalized prefix. If the new prefix extends a cached completion and matches its start, show the remainder for free.
  4. Otherwise cancel the in-flight request and issue a new streaming request.
  5. Render the first useful chunk and stop at the sentence or clause boundary.
  6. Discard any response whose prefix no longer matches the current text.

### Gaps
- No published single-user cascade case study found.
- No primary source for Copilot or Cursor debounce values.
- Speculative prefetch (requesting the next completion before the user accepts) is not documented by any vendor I fetched. Copilot/Cursor behavior here is undocumented publicly.

## Q3. Anthropic API specifics for latency/cost (state as of Oct 2026)

### Takeaway
The biggest finding: **Claude Haiku 4.5 is now a legacy model and needs ≥ 4,096 tokens to cache at all.** That means Prompt Buddy's short completion prompts almost certainly get no caching today. **Claude Haiku 5.5** (released 2026-10-07) has a **512-token minimum**, costs $0.10/$0.50 per MTok (≤ 100 k-token prompts), and Anthropic positions it as the fastest model for latency-sensitive work. It does have adaptive thinking on by default (effort `medium`), which has to be turned down for completion use.

### Cited Findings
- Minimum cacheable prompt length (current docs):
  - **512 tokens**: Haiku 5.5, Sonnet 5.5, Opus 5.5, Opus 5, Fable 5/5.1, Mythos 5/5.1
  - **1,024**: Sonnet 5, Sonnet 4.6, Sonnet 4.5, Opus 4.8, Opus 4.1, Opus 4, Sonnet 4
  - **2,048**: Opus 4.7, Haiku 3.5, Mythos Preview
  - **4,096**: **Haiku 4.5**, Opus 4.6, Opus 4.5
  
  Shorter prompts silently don't cache. Verify with `usage.cache_creation_input_tokens` / `cache_read_input_tokens`. — [Anthropic docs: Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Cache economics:
  - The 5-min TTL is the default, and each cache hit refreshes it for free. A 1-hour TTL costs 2x base input on write.
  - A 5-min write costs 1.25x base input. Reads cost 0.1x base (0.05x on Opus 5.5/Sonnet 5.5).
  - Max **4 breakpoints** per request, and automatic caching uses one of them. The cache looks back 20 blocks.
  - Changing tools, thinking params, **effort**, or speed mode invalidates the whole cache.
  - **Pre-warming** with `max_tokens: 0` removes the first-request cache miss.
  - Place `cache_control` on the last block that is stable across requests, never on the changing user text.
  
  — [Anthropic docs: Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- Haiku 5.5:
  - ID `claude-haiku-5-5`, released Oct 7 2026, "for high-volume, latency-sensitive tasks such as classification, extraction, and routing", comparative latency "Fastest".
  - Pricing for prompts ≤ 100 k tokens: input $0.10, output $0.50, 5-min cache write $0.125, cache read $0.01 per MTok. Prompts > 100 k cost 5x.
  - Adaptive thinking is on by default. Default effort is `medium`.
  - **`temperature`/`top_p`/`top_k` must be omitted**, because some values return 400.
  - Its new tokenizer counts the same text as **~30 % more tokens than Haiku 4.5**.
  - Minimum cacheable length is 512.
  
  — [Anthropic docs: Claude Haiku 5.5](https://platform.claude.com/docs/en/models/haiku-5-5/overview)
- Sonnet 5.5: $2/$10 per MTok, latency "Fast", adaptive thinking, default effort `high`. Haiku 4.5 is listed among legacy models that are still available. — [Anthropic docs: Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- Whether thinking can be disabled: the Models API exposes `capabilities.thinking.types.disabled.supported` per model, and some effort levels are not allowed with thinking off. — [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)
- Anthropic has a "Reduce latency" guide covering model/effort choice, prompt shaping, and streaming. Linked from the Haiku 5.5 page, not fetched. — [Reduce latency](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency)
- Batch API is 50 % off. That is irrelevant for real-time use but could apply to offline vocabulary building or nightly re-scoring. — [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview)

### Inferences
- Moving completion/scoring from Haiku 4.5 to Haiku 5.5 would likely give lower latency (vendor claim "Fastest", no ms figure) and make caching reachable: pad a stable system prompt + few-shot block + user-vocabulary/style block to ≥ 512 tokens. The tradeoff is ~30 % more tokens per text and the need to tune `effort` low or disable thinking. **Measure TTFT before switching**, since no absolute latency numbers are published.
- Because effort/thinking changes invalidate the cache, use **one fixed effort setting per task type**. Don't vary it per request.
- With a 5-minute TTL and an interactive user, each cache hit refreshes the cache. Prompt Buddy can pre-warm on overlay focus with `max_tokens: 0`.
- Alternative fast-inference providers (Groq, Cerebras, etc.) were **not researched with sources** in this session, so no claims are made.

### Gaps
- No official TTFT or tokens/s numbers for Haiku 5.5 or Sonnet 5.5.
- I did not verify whether Haiku 5.5 accepts `thinking: {type: "disabled"}` (check via the Models API `capabilities`).
- No "fast mode/priority tier" details fetched. The caching doc mentions that a "speed mode" change invalidates the cache, but I did not research what speed mode is.

## Q4. Telemetry: which metrics should be logged to improve the engine? Plus privacy and offline fallback

### Takeaway
Raw acceptance rate is the classic metric and it correlates with perceived productivity, but optimizing it alone favors short, trivial suggestions. GitHub moved to **accepted-and-retained characters**. Log shown/accepted/partial-accepted/rejected events with latency, source tier, and a retention check after N seconds. For privacy, the production precedents are on-device processing (Gboard, Apple, Grammarly), tenant-boundary guarantees (Microsoft), and the warning that federated learning alone is not private.

### Cited Findings
- Ziegler et al. (MAPS 2022) **[older]**: among Copilot telemetry metrics, **acceptance rate of shown suggestions** predicted perceived productivity best, better than persistence metrics. — [Productivity assessment of neural code completion, arXiv 2205.06537](https://arxiv.org/abs/2205.06537)
- GitHub (Oct 2025): optimizing only acceptance rate "could lead to incorrectly favoring a high volume of simple and short suggestions". The team now tracks **accepted-and-retained characters** (+20 %), acceptance rate (+12 %), latency, and **time-to-first-token**. Its eval stack runs in three layers: offline (execution + LLM-judge), dogfooding, then A/B in production. — [GitHub blog 2025](https://github.blog/ai-and-ml/github-copilot/the-road-to-better-completions-building-a-faster-smarter-github-copilot-with-a-new-custom-model/)
- Cody **[older]** logs suggestion events with latency and execution-plan metadata, acceptances, **partial acceptances (word/line)**, and **retention through document change tracking**. Acceptance rate was ~30 % after the StarCoder rollout. — [Sourcegraph 2023](https://sourcegraph.com/blog/the-lifecycle-of-a-code-ai-completion)
- Copilot acceptance in one study **[older]**: 30.0 % ± 14.5 for experienced programmers vs 37.6 % ± 14.6 for less experienced ones. — [Mozannar et al., Reading Between the Lines, arXiv 2210.14306](https://arxiv.org/pdf/2210.14306) (figure from search snippet. Not re-verified in the full text.)
- Smart Compose **[older]** offline metrics: log-perplexity and **ExactMatch@N** (predicted phrase equals the text actually typed, by length). Online metric: CTR. — [Chen et al. 2019](https://ar5iv.arxiv.org/html/1906.00080)
- Gboard **[older]** measures **top-1/top-3 recall** of next-word predictions on device. — [Hard et al. 2018](https://ar5iv.labs.arxiv.org/abs/1811.03604)
- Privacy precedents:
  - Gboard trains with federated learning plus DP. — [arXiv 2305.18465](https://arxiv.org/pdf/2305.18465)
  - FL updates of the Gboard model are attackable. — [arXiv 2210.16947](https://arxiv.org/pdf/2210.16947)
  - Grammarly runs on device for offline use and privacy. — [Grammarly 2025](https://www.grammarly.com/blog/engineering/efficient-on-device-writing-assistance/)
  - Word predictions keep data inside the tenant boundary. — [Microsoft Support](https://support.microsoft.com/en-us/Word/editor-text-predictions-in-word)
  - Smart Compose tested that only phrases common across users get memorized. — [Chen et al. 2019](https://ar5iv.arxiv.org/html/1906.00080)

### Inferences
- Proposed Prompt Buddy event schema (inference, synthesized from the sources above):
  - **Per suggestion:** `suggestion_id`, `source_tier` (local / haiku / sonnet / cache), `model`, `trigger` (debounce / pause / explicit), `latency_ms` (request → first visible chunk, and → final), `ttft_ms`, `prefix_len`, `suggestion_len_chars`, `confidence`, `cache_hit` (completion cache), `prompt_cache_read_tokens` / `creation_tokens` (from API usage), `cancelled` (superseded before shown).
  - **Per outcome:** `shown_ms` (time visible), `outcome` (accepted / partial / rejected-esc / ignored-typed-over), `accepted_chars`, `time_to_accept_ms`, `retained_chars_after_30s` / `_after_close`, `edit_distance_after_accept` (Levenshtein between accepted text and the final text), `keystrokes_saved` = accepted_chars − keystrokes used to accept.
  - **Derived KPIs:**
    - acceptance rate per tier
    - accepted-and-retained chars per hour (GitHub's north-star analogue)
    - share of suggestions arriving under 100 ms / under 1 s
    - cost per accepted char (USD from usage tokens)
    - stale-response discard rate
- Telemetry must stay **local** (SQLite/JSONL) and should hold no raw text in sensitive mode: hashes plus lengths and edit distances only. This is an inference consistent with the local-only requirement.
- Local-only/offline mode: the n-gram/frequency tier is the always-available fallback (the Gboard, Gmail, and Grammarly precedents). Cloud tiers turn off when the user selects "sensitive", when a classifier or regex flags confidential content, or on network failure or timeout (Continue exposes `modelTimeout` as the equivalent knob). The specific trigger rules are an inference.

### Gaps
- No public numbers on edit-distance-after-accept from any vendor. GitHub's "retained" window length (seconds/minutes) is not stated in the 2025 post.
- No sourced benchmark for a CPU-only, Windows-hosted small LLM (e.g., llama.cpp 0.5-1B) as a middle tier. Grammarly's 210 tok/s figure is Apple-silicon/MLX, not Windows CPU. This would need a separate investigation.
- No sourced data on what latency makes desktop prose (non-code) users stop accepting suggestions. The 0.1 s perception threshold cited by Smart Compose is the best anchor found.
