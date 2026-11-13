# Prompt optimization frameworks and research methods, judged for Prompt Buddy (live, single-user, Hungarian, Claude API)

Research date: 2026-10-14. Sources fetched in this session are marked as such. Items labelled **[not re-verified]** come from well-known arXiv abstracts that I cite by URL but did not re-fetch in this session; check the numbers before quoting them. Nothing found here measures any of these methods on **Hungarian**. Every effectiveness claim below comes from English benchmarks unless a note says otherwise.

Context for the judgements: Prompt Buddy (1) scores a draft prompt, (2) proposes find/replace edits, (3) asks clarifying questions, and (4) rewrites the prompt on demand. It has a 1–5 s latency budget, one user, and only a small JSONL log of accepted/rejected edits and thumbs up/down.

The key split is between two uses of a framework:
- **(A) Runtime engine.** The framework runs in the live loop.
- **(B) Offline optimizer.** The framework tunes Prompt Buddy's *own* internal prompts (scorer, edit-proposer, question-asker, rewriter) in a batch job, with the user's log as the eval set.

Almost everything below fits (B), not (A).

---

## Q1. Optimization frameworks (DSPy/MIPROv2/BootstrapFewShot/GEPA, TextGrad, OPRO, APE, PromptWizard, PromptBreeder, EvoPrompt, Promptomatix, LLMLingua): what they optimize and whether they can tune Prompt Buddy's own prompts offline from the log

### Takeaway
None of these is a live, few-second engine. They are offline search loops that need tens to hundreds of LLM calls per run, plus a metric. GEPA (inside DSPy or as the standalone MIT `gepa` package) fits best for offline tuning of Prompt Buddy's internal prompts on a small log, for three reasons:
- it claims to work from very few examples;
- it consumes textual feedback (for example, why an edit was rejected);
- it is model-agnostic Python.

LLMLingua is a different kind of tool (compression, not quality). It has little value for short, hand-written Hungarian prompts.

### Cited Findings

**DSPy (stanfordnlp/dspy), general**
- Data-size guidance from the DSPy docs (fetched):
  - ~10 examples: start with `BootstrapFewShot`.
  - 50+ examples: `BootstrapFewShotWithRandomSearch`.
  - 200+ examples: `MIPROv2` for longer runs.
  - Source: [DSPy optimizers doc (raw GitHub)](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md)
- Cost from the same doc: "A typical simple optimization run costs on the order of $2 USD and takes around ten minutes," ranging from "a few cents or up to tens of dollars". — [DSPy optimizers doc](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md)
- MIPROv2 can be "configured for 0-shot optimization" (instructions only, no demos). This matters because Prompt Buddy's internal prompts may not want few-shot demos in a 1–5 s budget. — [DSPy optimizers doc](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md)
- BootstrapFewShot "generates demonstrations using a teacher module and labeled examples, employing the metric to validate which demonstrations to include". — [DSPy optimizers doc](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md)
- MIPROv2 paper: Opsahl-Ong et al., "Optimizing Instructions and Demonstrations for Multi-Stage Language Model Programs" (2024). It reports gains of up to ~13% accuracy over baselines. **[not re-verified]** — [arXiv 2406.11695](https://arxiv.org/abs/2406.11695)
- License and Python support: DSPy is MIT-licensed Python, and LiteLLM-backed models include Anthropic. **[not re-verified in this session; widely documented]** — [GitHub stanfordnlp/dspy](https://github.com/stanfordnlp/dspy)

**GEPA (Genetic-Pareto, reflective prompt evolution)**
- Paper: "GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning" by Agrawal, …, Khattab. Submitted 2025-07-25, revised 2026-02-14, ICLR 2026 Oral. Claims:
  - beats GRPO by 6% on average and by up to 20%;
  - beats MIPROv2 by over 10% (+12% on AIME-2025);
  - uses "up to 35x fewer rollouts".
  - Source: [arXiv 2507.19457](https://arxiv.org/abs/2507.19457)
- A secondary source puts it at "+13% over MIPROv2, +20% over GRPO". This conflicts slightly with the paper's own revised abstract (6% average over GRPO, >10% over MIPROv2), so prefer the abstract. — [morphllm blog](https://www.morphllm.com/gepa-prompt-optimization) vs [arXiv 2507.19457](https://arxiv.org/abs/2507.19457)
- Mechanism: GEPA reads full execution traces and textual feedback ("Actionable Side Information") instead of only scalar rewards. It proposes fixes through LLM reflection and keeps a Pareto frontier of candidates. — [GitHub gepa-ai/gepa](https://github.com/gepa-ai/gepa)
- Standalone package facts (README):
  - MIT license; `pip install gepa`.
  - Budget is typically "100–500 evaluations", set via `max_metric_calls`.
  - Claims it works with "as few as 3 examples".
  - Has a `DefaultAdapter` for single-turn system-prompt optimization and an `optimize_anything` API.
  - DSPy integration: `dspy.GEPA(metric=..., max_metric_calls=150)`.
  - Source: [GitHub gepa-ai/gepa](https://github.com/gepa-ai/gepa)
- Production claims from the README: "50+ uses" (Shopify, Databricks, Dropbox, OpenAI, and others) and "90x cheaper than Claude Opus 4.1 (Databricks)". These are vendor/self-reported. — [GitHub gepa-ai/gepa](https://github.com/gepa-ai/gepa)
- Secondary sources call GEPA "the default recommendation for complex DSPy workloads in 2026". This is a blog opinion. — [morphllm](https://www.morphllm.com/gepa-prompt-optimization)

**TextGrad (zou-group/textgrad)**
- What it is: "automatic differentiation via text", backpropagating LLM-written textual feedback to optimize prompts, code, or solutions. Its API mirrors PyTorch.
- License and engines: MIT. Supports Anthropic models and has an experimental LiteLLM engine.
- Status: published in Nature (2025-03-19), ~3.8k stars, 140 commits.
- Source: [GitHub zou-group/textgrad](https://github.com/zou-group/textgrad)
- The README gives no per-step LLM-call count. By construction, each step needs at least a forward call, a loss/critique call, and an update call. **[inference, not stated in source]** — [GitHub zou-group/textgrad](https://github.com/zou-group/textgrad)

**PromptWizard (microsoft/PromptWizard)**
- What it is: a "self-evolving" discrete optimizer in which the LLM generates, critiques, and refines prompts and examples. It has three modes: no examples, synthetic examples, or training data. — [GitHub microsoft/PromptWizard](https://github.com/microsoft/PromptWizard)
- Requirements: about 20–50 training samples (25 recommended); a run takes "around 20 - 30 minutes on average". It supports **only Azure OpenAI / OpenAI keys**, so a Claude-only setup would need code changes. License is MIT. — [GitHub microsoft/PromptWizard](https://github.com/microsoft/PromptWizard)

**Promptomatix (Salesforce AI Research)**
- Zero-configuration framework that turns a natural-language task description into an optimized prompt. It analyzes intent, **generates synthetic training data**, selects a strategy, and refines with cost-aware objectives. It has a lightweight meta-prompt optimizer and a DSPy-backed compiler. — [arXiv 2507.14241](https://arxiv.org/abs/2507.14241)
- Code: [github.com/SalesforceAIResearch/promptomatix](https://github.com/SalesforceAIResearch/promptomatix). License not checked in this session.
- Claims "competitive or superior performance" across 5 task categories with shorter prompts. — [arXiv 2507.14241 HTML](https://arxiv.org/html/2507.14241v3)

**OPRO, APE, PromptBreeder, EvoPrompt (older, 2022–2024)** **[not re-verified]**
- **APE** (Zhou et al., ICLR 2023): an LLM proposes candidate instructions, which are scored on held-out I/O pairs and the best is kept. Reported human-level or better instructions on most Instruction-Induction tasks. — [arXiv 2211.01910](https://arxiv.org/abs/2211.01910)
- **OPRO** (Yang et al., Google DeepMind, 2023, "Large Language Models as Optimizers"): a meta-prompt contains past prompts with their scores, and the LLM proposes better ones. Reported up to 8% gains on GSM8K and up to 50% on Big-Bench Hard over human-written prompts. Needs a scored training set and many iterations. — [arXiv 2309.03409](https://arxiv.org/abs/2309.03409)
- **PromptBreeder** (Fernando et al., DeepMind, 2023): self-referential evolution that also mutates the mutation prompts. It uses population-based search, so it is expensive. — [arXiv 2309.16797](https://arxiv.org/abs/2309.16797)
- **EvoPrompt** (Guo et al., ICLR 2024): combines LLMs with genetic algorithms or differential evolution over prompt populations. Reported up to ~25% gains on BBH. — [arXiv 2309.08532](https://arxiv.org/abs/2309.08532)

**LLMLingua family (microsoft/LLMLingua)**
- LLMLingua (EMNLP'23), LongLLMLingua (ACL'24), and LLMLingua-2 (ACL'24 Findings) remove tokens using a small LM. Claims: "up to 20x compression with minimal performance loss"; LLMLingua-2 is "3x-6x" faster. — [GitHub microsoft/LLMLingua](https://github.com/microsoft/LLMLingua)
- LLMLingua-2 uses multilingual encoders (xlm-roberta-large, mBERT). MIT license. The latest release noted is from December 2024 (older info). — [GitHub microsoft/LLMLingua](https://github.com/microsoft/LLMLingua)

### Inferences
- **Fit for live use (A):** none of the search-based optimizers (DSPy/MIPROv2/GEPA/TextGrad/OPRO/APE/PromptBreeder/EvoPrompt/PromptWizard/Promptomatix) fits a 1–5 s per-keystroke or per-request loop. Each needs many calls per step. Their outputs (an optimized system prompt or demo set) can be **frozen and shipped** into the live assistant.
- **Fit for offline use (B):** strong. Prompt Buddy's components map naturally onto DSPy Signatures, for example `ScorePrompt(prompt) -> score, rationale` and `ProposeEdits(prompt) -> list[find, replace, reason]`. A metric can be built from the log:
  - accepted edit = positive, rejected = negative;
  - thumbs up/down = a reward on the rewrite.
  - GEPA additionally accepts textual feedback, such as a rejected edit's context or a user comment. That is closer to what a single-user log contains than a clean labelled dataset.
- **Recommended order:**
  1. Hand-written baseline with a small held-out eval.
  2. `BootstrapFewShot` or 0-shot `MIPROv2` once ~10–50 labelled cases exist.
  3. GEPA with `max_metric_calls` around 100–150 as the main offline optimizer.
  4. Re-run occasionally (for example weekly), not continuously.
- **Main risk: overfitting.** With a few dozen log rows from one user, an optimizer can overfit to idiosyncrasies or to judge bias. Always keep a held-out split and compare against the baseline.
- **PromptWizard** is less convenient because it supports only OpenAI/Azure. **PromptBreeder and EvoPrompt** are population-based and costly; they bring no clear advantage over GEPA for this use.
- **LLMLingua** is likely irrelevant. User prompts are short, and compression would cut exactly the detail Prompt Buddy is trying to add. Its compression quality on Hungarian is unknown, and it would add a local model dependency (PyTorch/transformers), which is heavy for the no-admin Python/PySide6 setup.
- **Promptomatix** builds synthetic data from a task description. That could bootstrap an eval set before the log is large, but synthetic Hungarian data quality is unverified.

### Gaps
- No source evaluates any of these optimizers on Hungarian or other morphologically rich, low-resource languages for prompt-editing tasks.
- No exact LLM-call counts for TextGrad, PromptWizard, or MIPROv2 per run in the sources fetched. Real cost with Claude models is unknown and must be measured.
- The Promptomatix license and current maintenance status were not checked.
- The DSPy/GEPA docs pages on dspy.ai could not be fetched (they render via JS). DSPy details come from the raw GitHub doc and the gepa README.
- Whether GEPA's "3 examples" claim holds for subjective, preference-labelled tasks (like edit acceptance) rather than verifiable tasks is not established.

---

## Q2. Evaluation tooling: promptfoo, DeepEval, Anthropic/OpenAI eval guidance, LLM-as-judge with pairwise comparison and position-bias mitigation, and building a small eval set from user logs

### Takeaway
Build a small Python eval harness, or promptfoo if a JS CLI is acceptable. It should mix:
- **code checks**: edit applies cleanly, JSON valid, latency;
- **log-derived labels**: acceptance rate of proposed edits on replayed prompts;
- **pairwise LLM-as-judge**: run both orderings and treat inconsistent verdicts as ties.

Anthropic's own guidance favours volume of automated cases over a few hand-graded ones, and recommends a different model as grader than the generator.

### Cited Findings

**Anthropic eval guidance**
- Success criteria should be specific and measurable.
- "More questions with slightly lower signal automated grading is better than fewer questions with high-quality human hand-graded evals."
- Grading methods: exact match, cosine similarity, ROUGE-L, and LLM grading (Likert and binary examples).
- "Generally best practice to use a different model to evaluate than the model used to generate the evaluated output."
- Test edge cases: ambiguous inputs, poor user input, overly long input.
- Source: [Claude docs: Develop tests](https://platform.claude.com/docs/en/docs/test-and-evaluate/develop-tests)
- Anthropic's Console has an Evaluation tool for running prompts over test cases. — [Using the Evaluation Tool](https://docs.anthropic.com/en/docs/test-and-evaluate/eval-tool)

**promptfoo**
- Open-source eval and red-teaming CLI with Anthropic support.
- Assertion types: `llm-rubric` (LLM-graded against criteria) and `select-best` (compare multiple outputs per test case).
- The grader defaults to an OpenAI model and can be overridden with `--grader`.
- Source: [promptfoo model-graded docs](https://www.promptfoo.dev/docs/configuration/expected-outputs/model-graded)
- **OpenAI announced its acquisition of Promptfoo on 2026-03-09**, reportedly at an $86M valuation, with integration into OpenAI Frontier. OpenAI stated "promptfoo will remain open source under the current license" (MIT). The deal value comes from a secondary source. — [Yahoo Finance](https://finance.yahoo.com/news/openai-acquires-promptfoo-secure-ai-174904138.html); [emelia.io](https://emelia.io/hub/promptfoo-test-securite-ia)

**DeepEval**
- Python-first, pytest-native framework with metrics such as G-Eval, faithfulness, and hallucination. The source is a comparison blog, not primary docs. — [qaskills promptfoo vs deepeval 2026](https://qaskills.sh/blog/promptfoo-vs-deepeval-2026)

**LLM-as-judge position bias**
- Shi et al., "Judging the Judges: A Systematic Study of Position Bias in LLM-as-a-Judge", defines three metrics: repetition stability, position consistency, and preference fairness. — [arXiv 2406.07791](https://arxiv.org/html/2406.07791v7)
- Swap mitigation: call the judge twice with the candidates' order swapped, and label inconsistent results a tie. — [arXiv 2411.16594 survey](https://arxiv.org/pdf/2411.16594)
- A blog claims "10 to 15 points of winrate swing on close calls" from position bias. This is non-academic and the number is unverified. — [dev.to](https://dev.to/maya_andersson_dev/your-llm-as-judge-has-a-position-bias-you-are-not-measuring-k5l)
- BPO randomly shuffled response order for its GPT-4/Claude pairwise judges. — [arXiv 2311.04155](https://arxiv.org/html/2311.04155v3)
- LLM judges are mostly optimized for English, and multilingual judge quality is "largely unexplored". This is directly relevant to Hungarian. — [search summary of arXiv 2502.19756 / related](https://arxiv.org/pdf/2502.19756v1) (only the search snippet was seen; the exact source attribution is uncertain)
- Agreement between GPT-4o as judge and human annotators in a rewriting study was Krippendorff's α = 0.61 (moderate). — [arXiv 2503.16789](https://arxiv.org/html/2503.16789v1)

### Inferences
**How to build a small eval set from the JSONL log:**
1. **Per-edit items.** Each logged suggestion is a case: `(original prompt, proposed find/replace, accepted?)`. Metric: does the new internal prompt reproduce accepted edits and avoid rejected ones? Fuzzy match on the find span, or have an LLM judge whether two edits are equivalent.
2. **Per-rewrite items.** `(prompt, rewrite, thumb)` gives a pairwise preference set (thumbs-up rewrite > thumbs-down rewrite) for judging new rewriter variants.
3. **Score calibration.** If the user rated or kept prompts, check whether the scorer's score correlates with acceptance or thumbs. Spearman correlation needs ~30+ items to mean anything.
4. **Held-out split.** Freeze ~20–30% of items as a test set that is never shown to the optimizer.
5. **Synthetic augmentation.** Add synthetic Hungarian prompts with deliberately injected flaws (missing context, vague output format, no audience). This gives the scorer and editor checkable ground truth ("did it detect the injected flaw?"). It follows Anthropic's "volume over quality" advice.

**Judge setup:**
- Use pairwise comparison with both orderings.
- Use a different Claude model as judge than as generator, per Anthropic guidance.
- Write the rubric in Hungarian or English, and validate it against the user's actual thumbs on ~20 items before trusting it.

**Tooling choice:** promptfoo is Node-based. The user has portable Node, so it is usable, but a ~200-line Python harness integrates more easily with a PySide6 app and DSPy/GEPA. DeepEval is Python but heavier than needed.

### Gaps
- No quantitative study of LLM-judge reliability or position bias on Hungarian text was found.
- No published guidance on minimum eval-set size for single-user personalization was found. The 30+ figure above is a statistical rule of thumb (inference), not a sourced number.
- DeepEval's primary docs, license, and current status were not fetched.

---

## Q3. Interactive prompt-improvement products and research (Anthropic prompt improver, OpenAI prompt optimizer, PromptPerfect, BPO, query rewriting), and whether rewritten prompts improve answers

### Takeaway
There is moderate evidence that LLM rewriting of user prompts improves answers on average, mostly in English:
- BPO: +8–22% pairwise win rate;
- WildChat rewriting study: majority wins;
- Anthropic: +30% accuracy on one classification task.

The same sources document intent drift and over-assumption, and recommend **asking clarifying questions instead of guessing** when context is thin. Vendors themselves warn that optimized prompts can be worse on specific inputs. That supports Prompt Buddy's design: suggest edits, ask questions, keep the user in control.

### Cited Findings

**Anthropic prompt improver (Console)**
- With the improver, Claude 3 Haiku's accuracy on a 500-article multilabel Wikipedia classification test rose **30%** versus the original prompt, and word-count adherence on a 10-article summarization task reached **100%**. These are vendor-reported, tiny-scale tests from 2024 (older info). — [Anthropic: prompt improver](https://www.anthropic.com/news/prompt-improver); [claude.com article](https://claude.com/resources/articles/prompt-improver)
- The improver applies "advanced prompt engineering techniques" (chain-of-thought, XML structuring, example management). — [SD Times](https://sdtimes.com/ai/anthropic-adds-new-feature-to-help-developers-improve-prompts/)

**OpenAI prompt optimizer**
- Dashboard chat tool that rewrites a prompt "according to current best practices".
- With datasets it needs **at least 3 rows with responses**, each with at least one grader result or human annotation. It works best with Good/Bad ratings plus "detailed, specific critiques" in `output_feedback`.
- OpenAI warns: "It's possible for the optimized prompt to perform worse than your original on specific inputs" and "Always evaluate and manually review".
- **The dataset-backed optimizer is being deprecated with Evals: read-only on 2026-10-31, shutdown on 2026-11-30.**
- Source: [OpenAI prompt optimizer guide](https://developers.openai.com/api/docs/guides/prompt-optimizer.md)

**BPO, Black-Box Prompt Optimization** (Cheng et al., ACL 2024; older info)
- Trains a Llama-2-7b-chat rewriter on **14k instruction→optimized-instruction pairs**. ChatGPT produced the pairs from preference datasets (OASST1, HH-RLHF, Chatbot Arena, Alpaca-GPT4).
- Win-rate gains from rewriting the user prompt with no change to the target model: GPT-3.5-turbo +22%, GPT-4 +10.1%, Claude-2 +8.8%, text-bison +20.5%.
- Judged pairwise by GPT-4 and Claude with shuffled order.
- Limitations: weak on long-context and math prompts; English only.
- Code and data: [thu-coai/BPO](https://github.com/thu-coai/BPO).
- Source: [arXiv 2311.04155](https://arxiv.org/html/2311.04155v3)

**Conversational prompt rewriting study** (Sarkar et al., 2025)
- Method: WildChat conversations with user dissatisfaction. An LLM rewriter reformulates the prompt and a chatbot answers it; GPT-4o judges plus a 100-conversation human check.
- Results:
  - Rewrites won in most domains (e.g. 80.1% wins for GPT-4o on Software/Web info-seeking).
  - They worked better deeper in conversations, where there is more context.
  - ~5% of rewrites had low intent preservation.
  - Assumption plausibility did not correlate with success.
  - Small models (Llama-3-8B, Ministral-3B) were effective as *rewriters*.
- Key recommendation: early in a conversation, "an LLM should ask a followup question to ground the conversation rather than guessing about the user's intent."
- Source: [arXiv 2503.16789](https://arxiv.org/html/2503.16789v1)

**Query rewriting in conversational search**
- Instructed-LLM rewriting improved retrieval by up to 25.2% MRR. This is a different task (retrieval), so the evidence is only indirect. — [arXiv 2410.07797 (via search summary)](https://arxiv.org/abs/2410.07797)

**Multilingual prompting**
- Translating to a high-resource language helps for low-resource and non-Latin-script languages in RAG classification. — [arXiv 2507.22923](https://arxiv.org/html/2507.22923v1)
- Optimized prompts improved multilingual metrics by 5–10% across five languages; CoT, emotion, and scenario components correlated with robust multilingual behaviour. — [arXiv 2512.02841](https://arxiv.org/html/2512.02841v1) (search-snippet level; Hungarian was not confirmed among the languages)

### Inferences
- **Evidence supports suggestions over silent rewriting.** It supports: targeted edits plus clarifying questions when information is missing, with full rewrite only on demand. Auto-rewriting short or ambiguous first prompts risks intent drift and guessed assumptions.
- **The baseline already has some support.** Anthropic-style best-practice rewriting (structure, explicit output format, context, examples) is roughly what all products do. A good Claude system prompt encoding these practices is probably most of the value. Optimizers add incremental gains on top.
- **The BPO approach** (train a small rewriter from preference data) needs ~14k pairs and GPU fine-tuning. That is infeasible for a single user and a no-admin machine. Its idea, learning edits from preference pairs, can instead be approximated by putting few-shot accepted/rejected edits from the log into the prompt.
- **Hungarian:** all quantitative evidence above is English or Chinese. Some benefit probably transfers, since the improvements are mostly structural (format, context, constraints). Language-specific edits (register, tegezés vs magázás, Hungarian agglutinative phrasing) are untested. A design option: reason internally in English but keep the user-visible edits in Hungarian. Effect unverified.
- **OpenAI's prompt optimizer** is being shut down in Nov 2026, so it is not a viable dependency. It also doesn't fit a Claude-based tool.

### Gaps
- **PromptPerfect:** no reliable, current information gathered (status, method, evidence). Treat it as unknown.
- **Anthropic prompt generator / "improve prompt" API:** current 2026 availability and any newer evaluation were not verified. The only numbers found are the 2024 launch claims.
- No independent (non-vendor) controlled study of Anthropic's or OpenAI's prompt improvers was found.
- No study of prompt rewriting for Hungarian users was found.
- No evidence was found on whether *edit-list* style suggestions (versus full rewrites) improve outcomes or user acceptance. Prompt Buddy's own log will have to answer this.

---

## Q4. Minimum data each approach needs to be useful

### Takeaway
The useful threshold is small for instruction-only offline optimization:
- **3–50 scored examples:** GEPA, the OpenAI optimizer's minimum, PromptWizard.
- **~200+:** MIPROv2-scale runs.
- **~14k pairs:** a fine-tuned BPO-style rewriter.

A metric matters more than raw volume. Without a trustworthy metric (log-derived or a validated judge), no optimizer helps.

### Cited Findings

| Approach | Stated minimum / typical data | Calls / cost | Source |
|---|---|---|---|
| GEPA | "as few as 3 examples"; 100–500 metric evaluations typical | `max_metric_calls` (e.g. 150) | [gepa README](https://github.com/gepa-ai/gepa) |
| DSPy BootstrapFewShot | ~10 examples | typical run ~$2 and ~10 min | [DSPy optimizers doc](https://raw.githubusercontent.com/stanfordnlp/dspy/main/docs/docs/learn/optimization/optimizers.md) |
| DSPy BootstrapFewShotWithRandomSearch | 50+ | same order | same |
| DSPy MIPROv2 | 200+ for long runs; 0-shot mode available | more | same |
| PromptWizard | 20–50 (25 recommended) | 20–30 min per run; OpenAI/Azure only | [PromptWizard README](https://github.com/microsoft/PromptWizard) |
| OpenAI prompt optimizer | ≥3 rows with responses and ≥1 annotation/grade each | n/a; deprecated Nov 2026 | [OpenAI guide](https://developers.openai.com/api/docs/guides/prompt-optimizer.md) |
| Promptomatix | Task description only (generates synthetic data) | not stated | [arXiv 2507.14241](https://arxiv.org/abs/2507.14241) |
| BPO (trained rewriter) | 14k optimization pairs + 7B-model fine-tune | GPU training | [arXiv 2311.04155](https://arxiv.org/html/2311.04155v3) |
| LLMLingua-2 | No user data; pretrained compressor | local small-model inference | [LLMLingua README](https://github.com/microsoft/LLMLingua) |
| OPRO / APE / EvoPrompt / PromptBreeder | Scored train set; many iterations, populations of candidates **[not re-verified]** | high | [OPRO](https://arxiv.org/abs/2309.03409), [APE](https://arxiv.org/abs/2211.01910), [EvoPrompt](https://arxiv.org/abs/2309.08532), [PromptBreeder](https://arxiv.org/abs/2309.16797) |

### Inferences
**Suggested staging for Prompt Buddy** (the thresholds are inference, not sourced):
- **0–30 log items:** manual prompt engineering, plus synthetic flaw-injected Hungarian test prompts for regression checks. Optionally put the user's last N accepted/rejected edits into the prompt as dynamic few-shot examples. This is the cheapest kind of personalization and works live.
- **30–100 items:** first offline GEPA or 0-shot MIPROv2 run on the edit-proposer and scorer prompts, with a held-out split and a pairwise-judge sanity check.
- **100–300+ items:** periodic re-optimization, per-component metrics, and possibly BootstrapFewShot demo selection drawn from the user's own accepted edits.

**Cost:** each offline run at DSPy's quoted ~$2 typical cost is affordable for one user. With larger Claude models as reflection/judge LMs, the cost could be several times higher. This is unmeasured.

### Gaps
- None of the frameworks give minimum data for *preference/acceptance-style* labels from one user. All the thresholds above assume task-accuracy metrics.
- No data was found on how fast single-user preference drift would invalidate an optimized prompt.
