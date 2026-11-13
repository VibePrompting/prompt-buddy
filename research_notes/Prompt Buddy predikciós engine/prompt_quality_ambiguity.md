# Prompt quality scoring, ambiguity detection and clarifying-question generation (state as of Oct 2026)

Scope: research and tools to (a) detect underspecified/ambiguous prompts, (b) decide WHEN to ask, (c) pick the MOST VALUABLE clarifying questions, (d) score prompt quality. Target: Prompt Buddy (4-dimension score: goal clarity, context, structure, specificity; up to 3 clarifying questions with clickable options; mostly Hungarian; Claude API, about 1–5 s latency).

Notes on source quality: arXiv abstracts were fetched directly (primary). Two PDF fetches returned unreadable binaries and their auto-summaries were discarded. Where a detail comes only from a secondary summary (themoonlight, search snippets), it is marked. Items dated 2023–2024 are marked [older].

---

## 1. Ambiguity detection and clarification research: which methods choose questions that actually change the downstream answer?

### Takeaway
The best-supported methods for picking questions that change the outcome reason explicitly over sampled interpretations or solutions: sample candidates, then ask the question whose answer best splits them (EIG / Bayesian experimental design), or measure entropy over simulated user intents. In published evaluations these beat "just ask the LLM to write a good question" by about 10–15 accuracy points. All of them can be done with prompting alone on the Claude API, at the cost of N parallel samples. Two problems are well documented: frontier LLMs are poor at implicitly picking the right question (CLAMBER, QuestBench), and they tend to presuppose a single interpretation.

### Cited Findings
**Benchmarks and diagnoses**
- CLAMBER (ACL 2024) [older]: about 12K examples with a taxonomy of query ambiguity (3 dimensions, 8 categories). Off-the-shelf LLMs show "limited practical utility" at identifying and clarifying ambiguous queries, even with CoT and few-shot prompting. Their clarifying questions are weak due to "a lack of conflict resolution and inaccurate utilization of inherent knowledge." The dataset is on GitHub (license not verified). — [arXiv 2405.12063](https://arxiv.org/abs/2405.12063v2); [ACL Anthology](https://aclanthology.org/2024.acl-long.578)
- QuestBench (Li, Kim, Wang; Mar 2025, rev. Oct 2025): frames underspecification as a CSP with exactly one missing variable, and the model must pick the correct clarification question from options. Models do well on GSM-Q/GSME-Q but reach "only 40-50% accuracy on Logic-Q and Planning-Q". They "struggle to identify the right question even when they can solve the fully specified version." Code license reported as CC-BY 4.0 in an auto-summary of the PDF (unverified). — [arXiv 2503.22674](https://arxiv.org/abs/2503.22674)
- ClariQ / ConvAI3 (EMNLP SCAI workshop 2020) [older]: crowdsourced dataset built around two questions: RQ1 "When to ask clarifying questions?" (a clarification-need label) and RQ2 "How to generate them?" (question selection from a bank). It is on Hugging Face as `convai-challenge/conv_ai_3`. — [arXiv 2009.11352](https://arxiv.org/pdf/2009.11352); [GitHub aliannejadi/ClariQ](https://github.com/aliannejadi/ClariQ); [HF dataset](https://huggingface.co/datasets/convai-challenge/conv_ai_3)
- Qulac / AmbigQA: not separately fetched in this session (see Gaps).

**Methods for WHEN to ask**
- INTENT-SIM, from "Clarify When Necessary" (Zhang & Choi; arXiv Nov 2023, NAACL Findings 2025): splits clarification into (1) when to ask, (2) what to ask, (3) answering with the new info. Method: generate a clarifying question, sample many simulated user answers, cluster semantically equivalent answers, and compute entropy over the clusters. High entropy means the input is ambiguous. It "consistently outperforms existing uncertainty estimation approaches". "When only allowed to ask for clarification on 10% of examples, our system is able to double the performance gains over randomly selecting examples". Evaluated on QA, MT and NLI across several LMs. — [arXiv 2311.09469](https://arxiv.org/abs/2311.09469); [ACL Findings NAACL 2025](https://preview.aclanthology.org/moar-dois/2025.findings-naacl.306); clustering mechanism from [emergentmind summary](https://www.emergentmind.com/topics/clarify) (secondary)
- Standard entropy/self-consistency uncertainty catches wrong predictions but "fail[s] to identify why predictions are incorrect". Ambiguity-caused uncertainty has to be separated from knowledge uncertainty. — [arXiv 2311.09469 via search summary](https://arxiv.org/pdf/2311.09469)
- Double-turn preferences, "Modeling Future Conversation Turns…" (Zhang, Knox, Choi; ICLR 2025): standard RLHF labels only judge a response against prior context, which teaches models to presuppose one interpretation. Labeling preferences by simulating the next turn gives about 5% F1 improvement against answer sets from different interpretations and about 3% accuracy improvement on deciding ask-vs-answer. This needs fine-tuning, so it does not apply directly to Claude API use, but the evaluation idea (simulate the user's answer, then score the final output) carries over. No code link on the arXiv page. — [arXiv 2410.13788](https://arxiv.org/abs/2410.13788); [ICLR 2025 poster](https://iclr.cc/virtual/2025/poster/29021)
- "Ask or Assume?" (Edwards & Schuster; Mar 2026, rev. Sep 2026): on an underspecified variant of SWE-bench Verified, a multi-agent scaffold that decouples underspecification detection from execution reached a 69.40% resolve rate. It "significantly" beat a single-agent setup and closed the gap to fully specified instructions. It is "well-calibrated", "conserving queries on simple tasks while proactively seeking information on more complex issues". — [arXiv 2603.26233](https://arxiv.org/abs/2603.26233)
- Other 2026 agent work (seen in search results only, not read): "Uncertainty Decomposition for Clarification Seeking in LLM Agents" (Jun 2026) separates action confidence from request uncertainty and introduces WebShop-/ALFWorld-Clarification with 50% underspecified tasks. Also: "Structured Uncertainty guided Clarification for LLM Agents" (ACL Findings 2026), "Uncertainty-Aware Clarification in LLM Agents with Information Gain" (arXiv 2606.03135), "Ask Early, Ask Late, Ask Right" (timing, arXiv 2605.07937), AM-Bench (arXiv 2610.18090), and LHAW (285 underspecified variants across 4 information dimensions). — [alphaxiv 2606.19559](https://www.alphaxiv.org/abs/2606.19559); [ACL Findings 2026](https://aclanthology.org/2026.findings-acl.2028.pdf); [arXiv 2606.03135](https://arxiv.org/pdf/2606.03135); [arXiv 2605.07937](https://arxiv.org/html/2605.07937v1); [AM-Bench](https://arxiv.org/html/2610.18090)

**Methods for WHAT to ask (questions that change the answer)**
- Active Task Disambiguation (Kobalczyk et al., Cambridge; ICLR 2025): uses a Bayesian Experimental Design framing. It samples N candidate solutions and M candidate questions, gets pseudo-answers for each question against each solution, and picks the question whose answers split the solution set most evenly (max EIG). Utility is U(q)=EIG(q)−c(q). Settings: N=20 and M=5 in 20 Questions. Models: GPT-3.5-turbo, GPT-4o-mini, Llama3-8B/70B. On HumanEval after 4 requirements (GPT-3.5), EIG reached 85.0% vs 75.9% for the baseline with open questions, and 85.6% vs 70.8% with binary questions. "Shifts the load from implicit reasoning about the best question to explicit reasoning via sampling from the solution space." Code: github.com/kasia-kobalczyk/active-task-disambiguation (license not verified). — [ICLR 2025 text](https://object.cloud.sdsc.edu/v1/AUTH_da4962d3368042ac8337e2dfdd3e7bf3/ml-papers-txt/ICLR/2025/active_task_disambiguation_with_llms__e33c42d9.txt); [arXiv 2502.04485](https://arxiv.org/pdf/2502.04485)
- CLARINET (Chi, Lin, Lin, Klein; 2024) [older]: fine-tunes an LLM conditioned on the retrieval distribution to generate the question that maximizes the rank of the true candidate. On book search it beats information-gain heuristics by 17% and vanilla-prompted LLMs by 39% relative on retrieval success. Needs fine-tuning and a candidate set. — [arXiv 2405.15784](https://arxiv.org/abs/2405.15784)
- STaR-GATE (Andukuri et al., Stanford; COLM 2024) [older]: a Questioner LM is iteratively fine-tuned on questions that raise the probability of a good final response. It uses 25,500 synthetic persona-task prompts with a Roleplayer that holds hidden preferences. After 2 iterations, its responses are preferred over the initial model's on 72% of tasks. Fine-tuning approach, not API-only. — [arXiv 2403.19154](https://arxiv.org/pdf/2403.19154); [Stanford CICL](https://cicl.stanford.edu/publication/andukuri2024stargate/)
- EIG-based preference optimization for informative questions (20 Questions) improves question quality and generalizes to unseen topics. Source is a secondary summary only. — [PromptLayer summary](https://www.promptlayer.com/research-papers/learning-to-ask-informative-questions-enhancing-llms-with-preference-optimization-and-expected-information-gain)

### Inferences
- A practical Claude-API recipe for Prompt Buddy (prompting only, no training):
  1. In one call, have Claude list K (3–5) distinct plausible interpretations or "completed versions" of the user's prompt, with rough probabilities.
  2. In the same call, generate candidate questions, each with 2–4 options. Each option should map onto a subset of the interpretations, which makes the clickable options a direct partition of the hypothesis space (the Active Task Disambiguation design).
  3. Score each question by how evenly its options split the probability mass (entropy). Keep the top ≤3 that are non-redundant, meaning they split along different dimensions.
  4. Ask nothing if one interpretation dominates (INTENT-SIM idea: low entropy means unambiguous).
  This fits in 1–2 Claude calls, likely 2–5 s with Haiku/Sonnet-class models. Latency is an estimate, not measured.
- Binary/multiple-choice questions performed as well as or better than open questions in the EIG results (85.6% vs 85.0%). That supports Prompt Buddy's clickable-option design.
- "Change the downstream answer" is best operationalized as: would the final output differ across the options? Questions whose options all lead to the same output are wasted. A cheap check is to ask the model to state, per option, how the final prompt would change.

### Gaps
- No direct study found on clarification for prompt improvement (meta-prompting) as opposed to QA, code or retrieval.
- No Hungarian clarification or ambiguity dataset or evaluation found. All results are English. Whether the methods transfer to Hungarian is unverified.
- AmbigQA, Qulac and "intent discovery" papers were not fetched in this session. Licenses for CLAMBER, ClariQ and the active-task-disambiguation repo were not verified.
- Latency figures for sampling-based methods on the Claude API are not published. The 1–5 s fit is my estimate.

---

## 2. Prompt quality metrics and rubrics; underspecification research; LLM-as-judge consistency and calibration

### Takeaway
I found no validated, peer-reviewed prompt-quality rubric or classifier. Industry rubrics (clarity, specificity, structure, robustness) are ad hoc. The strongest evidence is that underspecification measurably hurts robustness, and that "specify everything" does not help. LLM-judge scores are noisy run to run (preferences flip about 14% of the time), so Prompt Buddy's 4-dimension scores should use anchored rubrics and coarse scales, and be presented as guidance rather than precise measurement.

### Cited Findings
- "What Prompts Don't Say" (Yang et al.; arXiv 2505.13360, v2 Oct 2025): curated 60 requirements across 3 tasks. LLMs guess unspecified requirements by default in 41.1% of cases, but "underspecified prompts are 2x more likely to regress over model or prompt changes, sometimes with accuracy drops by more than 20%." Adding more requirements does not reliably help, because of limited instruction following and competing constraints. Standard prompt optimizers help little. Requirements-aware optimization gives +4.8% on average. Requirements were sourced from real developer prompts (Anthropic, Google, GPTs), LLM brainstorming of failure modes, and error analysis. Code/data: github.com/malusamayo/underspec-analysis (datasets under MIT / Apache-2.0 per the paper). — [arXiv 2505.13360v2](https://arxiv.org/html/2505.13360v2)
- "Revisiting Prompt Sensitivity… Role of Prompt Underspecification" (arXiv 2602.04297, 2026): underspecified prompts show higher performance variance and lower logits for relevant tokens. Instruction prompts suffer less. — [arXiv 2602.04297](https://arxiv.org/html/2602.04297v1)
- Anthropic official guidance (current docs, Claude 5.x era): "Golden rule: Show your prompt to a colleague with minimal context on the task and ask them to follow it. If they'd be confused, Claude will be too." Also: be specific about output format and constraints, use sequential numbered steps when order matters, and use XML tags to separate instructions, context, examples and input "unambiguously". — [Claude prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)
- A blog analysis of 1,000 scored prompts uses a 4-dimension rubric (clarity, specificity, structure, robustness). Not peer-reviewed. — [DEV Community](https://dev.to/franciscoferreiraff/the-prompt-quality-report-what-1000-scored-prompts-reveal-1lg4)
- `prompt2code-eval` (HF dataset): LLM-as-judge 1–5 semantic quality scores of prompts via a structured rubric, used for prompt-quality vs code-quality correlation. Validity not established. — [HF dataset README](https://huggingface.co/datasets/darragh0/prompt2code-eval/blob/main/README.md)
- More specific rubrics give higher inter-annotator agreement but cost more to produce. — [Snorkel A–Z of rubrics](https://snorkel.ai/blog/the-right-tool-for-the-job-an-a-z-of-rubrics/)
- "The Coin Flip Judge?" (Yagubyan; Apr 2026; GPT-4o-mini and GPT-4.1-mini, 29 tasks × 50 trials): pairwise preferences flip 13.6% of the time on average, and 28% of questions exceed a 20% flip rate. Cross-judge agreement is 76% (κ=0.51). Semantically equivalent templates change majority outcomes in 25% of cases. About 11 repeated trials are needed to recover the 50-trial verdict with 95% probability. "Single-trial LLM judging is often too noisy for high-stakes evaluation." Not tested on Claude. — [arXiv 2606.13685](https://arxiv.org/abs/2606.13685)
- On MT-Bench, the gap between raw agreement and Cohen's κ is 33.8–41.3 points: about 85% raw agreement can correspond to κ ≈ 0.45. Finer-grained scales can raise reliability. Random variance is addressable by multi-trial aggregation, not by bias correction. Source is a search-snippet synthesis of arXiv 2601.03444 / 2506.22316 (not read in full). — [arXiv 2601.03444](https://arxiv.org/pdf/2601.03444v1); [arXiv 2506.22316](https://arxiv.org/html/2506.22316v4)

### Inferences
- The best-supported definition of "specificity / goal clarity" is the requirements-coverage view. Score a prompt by which task-relevant requirements it leaves unspecified that the model would not reliably guess, not by length or detail. Prompt Buddy could have Claude enumerate likely requirements for the task type and mark covered/missing. The missing high-impact ones become the clarifying-question candidates, which links the scores directly to the questions.
- To reduce judge noise within 1–5 s: use temperature 0, behaviorally anchored levels (e.g., 1–5 with an explicit description per level per dimension), require evidence quotes before the score, and consider coarse bands (weak/ok/strong) for display. Multi-sample averaging (~11 trials) does not fit the latency budget. Consistency on Claude would need Prompt Buddy's own test-retest check, ideally on a small labeled Hungarian prompt set.
- The Anthropic "colleague test" maps directly onto the goal-clarity and context dimensions and is a defensible user-facing rationale.

### Gaps
- No validated prompt-quality scale (psychometrically or against downstream output quality) was found, and none at all for Hungarian.
- No study found on Claude-as-judge test-retest reliability specifically.
- Calibration of LLM confidence scores for "prompt quality" (as opposed to answer correctness) has no direct literature found.

---

## 3. Avoiding redundant questions: answerability from context and user-model suppression

### Takeaway
The supported pattern is to decouple detection from generation and to ask only when the remaining ambiguity is high. INTENT-SIM entropy and multi-agent decoupling were calibrated to save questions on easy inputs. Before asking, explicitly check whether a candidate question is already answered by the prompt, conversation history or stored user profile (an entailment/answerability check). I found no dedicated paper on user-model-based question suppression for prompt assistants.

### Cited Findings
- INTENT-SIM-style selective asking with a 10% clarification budget doubled gains vs random selection. That is evidence that a threshold on ambiguity entropy suppresses low-value questions. — [arXiv 2311.09469](https://arxiv.org/abs/2311.09469)
- In the "Ask or Assume?" multi-agent scaffold, the detection agent conserved queries on simple tasks and asked on complex ones. — [arXiv 2603.26233](https://arxiv.org/abs/2603.26233)
- QuestBench frames the ideal question as the minimal necessary one (exactly one missing variable). Information already present is by definition not asked for. Models still pick wrong questions often (40–50% on Logic/Planning-Q). — [arXiv 2503.22674](https://arxiv.org/abs/2503.22674)
- CLAMBER attributes poor clarifying questions partly to "inaccurate utilization of inherent knowledge". Models ask about things they could resolve themselves. — [arXiv 2405.12063](https://arxiv.org/abs/2405.12063v2)
- Underspecified requirements are guessed correctly 41.1% of the time by default. Those are candidates to not ask about, but they are fragile across model changes. — [arXiv 2505.13360v2](https://arxiv.org/html/2505.13360v2)
- Anthropic docs: "When the user's intent is ambiguous, default to providing information" (agentic-action context; shows Anthropic's default bias toward acting rather than asking in some settings). — [Claude prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)

### Inferences
- Suggested suppression pipeline:
  1. Candidate questions are generated.
  2. For each one, Claude (same call) labels it as "answered by prompt", "answered by history/profile", "safely guessable default" or "genuinely open", quoting the text that answers it.
  3. Drop the first three categories, but surface a guessable default as a pre-selected option rather than dropping it entirely.
- A user model (a stored profile of past answers such as role, preferred language, output format) can pre-fill options. Repeated identical answers across sessions are a signal to stop asking that question. This is a design inference, not an evidenced result.
- Given the regression risk of unspecified requirements (2x), showing the assumed default as an editable chip is a reasonable middle ground between asking and silently assuming.

### Gaps
- No papers found on user-model / profile-based suppression of clarifying questions in LLM assistants.
- No answerability-classification benchmark for "is this clarifying question already answered by the prompt" was found (SQuAD2-style unanswerability exists but was not researched here).

---

## 4. Lightweight local or cheap classifiers (cross-encoders, NLI) for "is this question needed"

### Takeaway
For Hungarian, the evidenced local building blocks are huBERT (110M, BERT-base) and the HuLU benchmark, including HuRTE, a 4,504-example Hungarian entailment set usable for fine-tuning an answerability/entailment checker. I found no off-the-shelf Hungarian NLI cross-encoder or clarification-need classifier. Given the Claude API is already in the loop and must run anyway, folding the "needed?" decision into the same Claude call is simpler and better supported than a separate local model.

### Cited Findings
- huBERT: the first Hungarian BERT (Webcorpus 2.0), BERT-base with 12 layers, 768 hidden and about 110M parameters. It outperforms multilingual BERT on Hungarian MLM, NER and chunking, often by a large margin. Available on the Hugging Face Hub (PyTorch/TF). License not verified here. — [BME HLT huBERT](https://hlt.bme.hu/en/resources/hubert); [arXiv 2102.10848](https://arxiv.org/pdf/2102.10848)
- HuLU (Hungarian Research Centre for Linguistics; LREC-COLING 2024) [older]: a GLUE/SuperGLUE-style kit with 6 corpora. HuRTE (entailment) has 4,504 instances and HuCoPA has 1,000. Data downloadable from hulu.nytud.hu. — [HuLU tasks](https://hulu.nytud.hu/tasks); [LREC 2024 paper](https://preview.aclanthology.org/setup/2024.lrec-main.733); [CLARIN-HU announcement](https://clarin.hu/en/node/43)
- ClariQ provides English clarification-need labels that could train a small "ask or not" classifier. That would require translation for Hungarian. — [GitHub ClariQ](https://github.com/aliannejadi/ClariQ)
- Racka (2026): a recent Hungarian LLM adaptation paper evaluated on HuLU. Indicates ongoing Hungarian NLU work. Not read in detail. — [arXiv 2601.01244](https://arxiv.org/pdf/2601.01244)

### Inferences
- Possible cheap local stack (unvalidated):
  - huBERT or a multilingual cross-encoder fine-tuned on HuRTE plus translated ClariQ for (prompt, question) → "already answered?"
  - Sentence embeddings for de-duplicating candidate questions.

  Expected benefit over doing it inside the Claude call is mainly cost and privacy, not quality. Training data (Hungarian prompt-quality and clarification-need labels) would have to be built in-house, for example by logging Prompt Buddy users' "skip" clicks as weak labels.
- Multilingual zero-shot NLI models (e.g., mDeBERTa-XNLI families) are commonly used for this. I did not verify their Hungarian performance or licenses in this session.

### Gaps
- No Hungarian NLI cross-encoder with published HuRTE scores was verified, and no Hungarian clarification or ambiguity classifier exists in the sources found.
- No evidence on latency or quality trade-offs of local classifiers vs Claude Haiku for this decision.
- Licenses for huBERT and HuLU data were not verified.
