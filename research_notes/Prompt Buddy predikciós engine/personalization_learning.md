# Personalizing a single-user LLM prompt/writing assistant from feedback and history (Prompt Buddy, Hungarian, Windows CPU, Python 3.14, Claude API)

Research date: 2026-10-14. Package versions were checked live on PyPI on that date unless marked otherwise. Items marked **[older]** come from sources published before 2025, and items marked **[unverified]** could not be confirmed from a primary source during this session.

## 1. Retrieval-augmented personalization: local Hungarian embeddings, vector stores, and retrieving past successful prompts as few-shot examples

### Takeaway
The best first step is retrieval-augmented personalization. Embed past prompts and accepted edits locally, then pass the k most similar successful examples into the Claude prompt. In research benchmarks, this approach gives double-digit relative gains without any training. It works on CPU through fastembed and ONNX Runtime, which need no torch and have Python 3.14 wheels. sqlite-vec is a good fit for the vector store: it is small, has a Windows wheel, and is MIT/Apache licensed. For Hungarian, BGE-M3 has the best published evidence. multilingual-e5 and paraphrase-multilingual-MiniLM are lighter alternatives.

### Cited Findings
**Evidence that retrieval personalization works**
- LaMP (Salemi et al., ACL 2024) is a benchmark with 7 personalization tasks: 3 classification and 4 generation. Its main idea is to retrieve items from the user's own profile and put them in the prompt, because full profiles exceed the context window and are expensive to process — [LaMP arXiv 2304.11406](https://arxiv.org/html/2304.11406v4)
- In LaMP, BM25 retrieval worked best on the generation tasks (LaMP-5/6). Contriever (dense retrieval) worked best on most classification tasks. Recency-based selection won in the time-based settings. Retrieving more items generally helped, although some tasks showed diminishing returns or a drop at higher k — [LaMP](https://arxiv.org/html/2304.11406v4)
- Reported gains in LaMP: fine-tuned FlanT5-base improved by +23.5% relative on average with retrieval augmentation. Zero-shot LLMs improved by +12.2% relative. One example: citation identification went from 0.520 to 0.699 zero-shot with FlanT5-XXL — [LaMP](https://arxiv.org/html/2304.11406v4) **[older: 2023/2024; models are now outdated, but the method still applies]**
- CIPHER (Gao et al., "Aligning LLM Agents by Learning Latent Preference from User Edits", arXiv 2404.15269) is the closest match to Prompt Buddy. It learns from the user's own edits of LLM output. The LLM infers a short natural-language preference description from each edit. At inference time, CIPHER retrieves the k nearest past contexts and combines their preference descriptions into the prompt. It achieved the lowest edit-distance cost compared with baselines, with only a small LLM query overhead, on summarization and email-writing tasks. The learned preferences were also similar to the ground-truth latent preferences — [arXiv 2404.15269](https://arxiv.org/abs/2404.15269) **[older: 2024]**

**Hungarian embedding quality (sparse evidence)**
- Margit Antal (2025), "Evaluation of Embedding Models for Hungarian Question-Answer Retrieval on Domain-Specific and Public Benchmarks", Infocommunications Journal 17(4). It evaluates 8 systems, including BGE-M3, XLM-RoBERTa, Gemini and a keyword baseline. On a Hungarian company-documentation dataset (Clearservice), BGE-M3 and XLM-RoBERTa both reached MRR 0.90. On HuRTE, Gemini scored best (MRR 0.99). Code and data are at github.com/margitantal68/hungarian-embeddings — [REAL MTAK 232825](https://real.mtak.hu/232825)
- A search summary of the same paper said the ranking was "BGE-M3 highest, followed by paraphrase-multilingual-MiniLM and OpenAI-3 Small". This comes from a search snippet only and was not verified in the full text — [search snippet via real.mtak.hu](https://real.mtak.hu/232825) **[unverified ordering]**
- A Sapientia (Romania, Hungarian-language) conference abstract also deals with Hungarian embeddings. I did not read it — [Csiszér 2025 abstract](https://mathinfo.ms.sapientia.ro/2025/abstracts/130-Csiszér_Rolland-Zsombor.pdf) **[unread]**

**Models**
- BAAI/bge-m3: MIT license, 1024-dimensional embeddings, up to 8192 tokens, "more than 100 working languages". It supports dense, sparse (lexical) and multi-vector (ColBERT) retrieval. The model card has an ONNX tag but does not list Hungarian explicitly — [HF bge-m3](https://huggingface.co/BAAI/bge-m3). The parameter count (about 568M, XLM-R-large based) is from training knowledge and was not on the fetched page **[unverified]**.
- multilingual-e5 (small, base and large, plus large-instruct): continually pretrained on 1B multilingual text pairs, then fine-tuned on labelled data. The instruct variant is reported to be on par with English-only state-of-the-art models of similar size — [mE5 tech report arXiv 2402.05672](https://arxiv.org/abs/2402.05672) **[older: Feb 2024]**. The model card did not render. mE5 needs "query: " and "passage: " prefixes, and that requirement is from training knowledge **[unverified]**.
- fastembed has these multilingual models built in: paraphrase-multilingual-MiniLM-L12-v2 (384 dims, 0.22 GB, Apache-2.0), paraphrase-multilingual-mpnet-base-v2 (768 dims, 1.0 GB, Apache-2.0) and multilingual-e5-large (1024 dims, 2.24 GB, MIT). bge-m3 and LaBSE were not in the fetched list — [fastembed supported models](https://qdrant.github.io/fastembed/examples/Supported_Models/)

**Runtime and installation on Windows with Python 3.14**
- fastembed 0.9.0 (released 2026-10-07) requires Python >=3.10 and is Apache-2.0. It depends on onnxruntime and tokenizers, with no PyTorch — [PyPI fastembed](https://pypi.org/project/fastembed/)
- onnxruntime 1.31.0 (2026-10-09) ships `cp314-cp314-win_amd64` wheels (15.3 MB) and supports Python 3.11 to 3.14 — [PyPI onnxruntime](https://pypi.org/project/onnxruntime/)
- torch 2.14.1 (2026-09-30) also ships cp314 win_amd64 wheels (about 124 MB). This means sentence-transformers with torch is now possible on Python 3.14, but it is a much heavier install — [PyPI torch](https://pypi.org/project/torch/)
- sqlite-vec 0.1.9 (2026-03-31) is dual-licensed MIT/Apache-2.0 and has a Windows x86-64 wheel (293 kB). It is a loadable SQLite extension. Pre-releases up to 0.1.10a4 also exist. The PyPI readme is still "TODO" — [PyPI sqlite-vec](https://pypi.org/project/sqlite-vec/). There are reported problems loading the extension on Windows 11 — [sqlite-vec issue #45](https://github.com/asg017/sqlite-vec/issues/45)
- LanceDB is Apache-2.0 and ships a `cp310-abi3-win_amd64` wheel, so it should be forward-compatible with Python 3.14 through the stable ABI. The reported version and date (0.40.0, "Jan 14 2025") looked inconsistent in the fetch result — [PyPI lancedb JSON](https://pypi.org/pypi/lancedb/json) **[version/date uncertain]**

### Inferences
- **Recommended pipeline:** fastembed (ONNX) with paraphrase-multilingual-MiniLM-L12-v2 as the default (0.22 GB, fast on CPU), with an option to upgrade to multilingual-e5-large or bge-m3. Store vectors in sqlite-vec, or as a plain numpy matrix while the corpus is under about 10k items. A brute-force cosine search over a few thousand 384- to 1024-dimensional vectors takes milliseconds, so no ANN index is needed at the scale of a single user.
- **Hybrid retrieval:** combine BM25 (pure Python, such as `rank_bm25` or SQLite FTS5) with dense retrieval. LaMP found that BM25 wins on generation tasks, and Hungarian is agglutinative, which hurts plain BM25 unless you stem. That makes the dense model the safety net.
- **What to retrieve:** take the top 3 to 5 past prompts weighted by success, meaning accepted edits, thumbs-up and answered questions, plus recency. Following CIPHER, have Claude distil each accepted or rejected edit into a one-line Hungarian preference rule (for example "a felhasználó mindig kér forráshivatkozást"). Retrieve those rules alongside the raw examples. Use Claude prompt caching for a stable "user profile" block.
- **When it starts to help:** retrieval is useful almost from the first few dozen logged items. Neither LaMP nor CIPHER gives a minimum count for a single user, so no reliable threshold exists.
- bge-m3 is not in the fastembed built-in list, but an ONNX export exists on HF. Loading it as a custom model in fastembed or calling onnxruntime directly should work **[not tested]**.

### Gaps
- No MTEB-style Hungarian leaderboard numbers were found. MTEB covers many languages, but I found no per-task Hungarian scores for mE5, bge-m3, LaBSE or MiniLM. Hungarian quality evidence comes mainly from the single Antal 2025 study.
- No measured CPU latency numbers for these models on a typical laptop were found.
- Not checked: Chroma and FAISS (`faiss-cpu`) cp314 Windows wheel status; LaBSE quality for Hungarian retrieval (LaBSE is designed for bitext mining, so it is likely weaker for semantic search, but that is unsourced); whether the python.org Windows build of Python 3.14 allows `sqlite3.enable_load_extension`. On Windows python.org builds this usually works, but it is unverified here.

## 2. Learning which suggestions to show: bandits, Bayesian acceptance thresholds, and how autocomplete products use accept/reject

### Takeaway
At the scale of one user, with tens to low hundreds of events per category, a per-category Beta-Bernoulli model (Thompson sampling) is the right tool. It is simple, needs no library and stays robust with little data. Contextual bandits such as LinUCB or LinTS only become worthwhile with hundreds or more events and a small feature vector. mabwiser is pure Python and installable. Vowpal Wabbit has no Python 3.14 wheel.

### Cited Findings
- mabwiser 2.7.4 (Apache-2.0, Fidelity) supports Python 3.8+ and provides Epsilon-Greedy, LinGreedy, LinTS, LinUCB, Popularity, Random, Softmax, Thompson Sampling and UCB1, plus neighbourhood policies (Clusters, K-Nearest, LSH, Radius, TreeBandit) and a simulation utility. Its last release was 2024-08-30, so maintenance is slow — [PyPI mabwiser](https://pypi.org/project/mabwiser/) **[older release]**
- vowpalwabbit 9.11.9 is BSD-3 licensed. It provides Windows wheels only for cp310 to cp313, and no Python 3.14 wheel exists — [PyPI vowpalwabbit JSON](https://pypi.org/pypi/vowpalwabbit/json). In practice it cannot be installed on Python 3.14 without building from source.
- GitHub Copilot study (Ziegler et al., MAPS 2022): the acceptance rate of shown suggestions predicted developers' perceived productivity better than whether completions persisted in the code. This supports using accept/reject as the primary reward signal — [arXiv 2205.06537](https://arxiv.org/abs/2205.06537) **[older: 2022]**

### Inferences
- **Recommended design:**
  - Keep a Beta(α, β) per category (and optionally per category and context bucket, such as prompt type or language). Start with a prior like Beta(1, 1), or Beta(2, 2) for more caution.
  - Add 1 to α for each accept and 1 to β for each reject. A skipped clarifying question counts as a weak negative, for example β += 0.5.
  - Show a category if its Thompson sample, or its posterior mean, is above a threshold. Always keep a small exploration rate so a category cannot be permanently starved.
  - Apply time decay (multiply α and β by about 0.98 per day or per session) so the model follows changes in the user's habits.
  - This is about 30 lines of code with no dependencies. mabwiser `ThompsonSampling` or `LinTS` can replace it later for contextual features.
- Context features for LinUCB or LinTS, if used later: prompt length, detected task type, time of day, and the embedding cluster ID from section 1. With d ≈ 5 to 20 features, a linear bandit needs roughly 10×d to 20×d events per arm before it beats context-free Thompson sampling. This is a rule of thumb, not a sourced figure.
- **Hybrid option:** let Claude produce the candidate suggestions, then use the bandit only to decide which categories to show and in what order. This keeps learning local and cheap.

### Gaps
- No published data was found on how many accept/reject events per category a single user needs before a bandit beats a fixed policy.
- No public, detailed documentation was found for how Copilot or Gboard use accept/reject signals to rank suggestions in production, beyond the Ziegler paper. The `contextualbandits` library (David Cortes) was not checked for Python 3.14 compatibility.

## 3. Fine-tuning a small local model on the user's data (LoRA/QLoRA, DPO/ORPO): data needs, CPU feasibility, cloud alternatives

### Takeaway
Claude cannot be fine-tuned. Fine-tuning a small local model for one Hungarian user is technically possible with TRL and PEFT, but it is a poor fit right now:
- Training needs an NVIDIA GPU for any reasonable speed. Unsloth requires one, and it does not support Python 3.14.
- Small open models are much weaker than Claude in Hungarian generation.
- Research methods like OPPU build a per-user LoRA on top of a global adapter trained on many users, which Prompt Buddy does not have.

Instead, log the data in DPO format (prompt, chosen, rejected) now, so it can be used later through cloud GPU training if needed.

### Cited Findings
- **TRL DPOTrainer** takes `{"prompt", "chosen", "rejected"}` records in standard or conversational format. It integrates with PEFT through `peft_config=LoraConfig()` and supports QLoRA through `quantization_config` plus `peft_config`. Its quickstart example trains Qwen3-0.6B. The suggested learning rate for adapters is about 1e-5, while the DPOConfig default is 1e-6 with beta 0.1. There is a `use_cpu` flag. Loss variants include IPO, robust DPO for noisy labels, SimPO-style `sigmoid_norm`, and `aot_unpaired` for unpaired data. The docs give no dataset-size guidance — [TRL DPO docs](https://huggingface.co/docs/trl/main/en/dpo_trainer)
- **Unsloth:**
  - Training requires an NVIDIA GPU. Without a GPU, only Chat and Data Recipes work.
  - Windows is supported without WSL, but only on Python 3.11 to 3.13.
  - Minimum VRAM for QLoRA (4-bit): 5 GB for 7B models, 6 GB for 8B and 7.5 GB for 13B. LoRA in 16-bit needs 19 GB for 7B.
  - Its docs give no dataset-size guidance.
  — [Unsloth requirements](https://unsloth.ai/docs/get-started/fine-tuning-for-beginners/unsloth-requirements)
- **OPPU (One PEFT Per User**, Tan et al., EMNLP 2024) gives each user a LoRA trained on their history, on top of a shared LoRA trained on all users (W_u = W_0 + s1·AB + s2·A_uB_u). It combines this with retrieval and profiles, and significantly outperforms prompt-based methods on all 7 LaMP tasks. It is robust to changes in user behaviour and to different activity levels — [arXiv 2402.04401](https://arxiv.org/abs/2402.04401); [search summary of OPPU mechanics](https://arxiv.org/pdf/2402.04401). Follow-up work (PLUME, MTA, Aplaud, hypernetwork-based "instant" adaptation at ACL 2026) aims to cut OPPU's per-user training cost — [PLUME arXiv 2609.04715](https://arxiv.org/pdf/2609.04715), [MTA arXiv 2511.20072](https://arxiv.org/pdf/2511.20072), [ACL 2026 long.1081](https://aclanthology.org/2026.acl-long.1081/) **[read only as search titles and snippets]**

### Inferences
- **Data amounts:** for one user, LoRA SFT or DPO usually needs at least a few hundred clean pairs to change behaviour reliably, and 1k or more pairs is safer. Below about 100 pairs, the risk of overfitting and noise is high. This is common practitioner guidance; I found no authoritative source for it in this session, and no Hungarian-specific figure exists.
- **CPU-only training:** a model of about 0.5B to 1.5B parameters with LoRA on torch CPU (Python 3.14 wheels now exist) is possible for a few hundred short examples, but it would take hours and the result would still be a weak Hungarian generator. Use such a model for scoring or reranking, or not at all.
- **Better use of the preference data:** keep the (prompt, chosen, rejected) logs and use them for:
  - retrieval as positive and negative few-shot examples ("the user rejected this kind of edit");
  - a tiny local classifier, such as logistic regression over embeddings, that predicts the probability of acceptance for a candidate suggestion. This needs about 100 or more labelled events, runs on CPU in milliseconds, and works with scikit-learn;
  - possible later cloud LoRA/DPO training on a rented GPU (for example a Colab or RunPod-type service) if a local model is ever needed.
- KTO-style training on unpaired thumbs up/down data matches the thumbs feedback better than DPO. TRL has a KTO trainer, but that is from training knowledge **[unverified in this session]**. ORPO was not researched in detail.

### Gaps
- No measured CPU-only LoRA/DPO training times were found.
- No benchmark of small open models' Hungarian generation quality versus Claude was found.
- I found no reliable source for the minimum number of examples per user for LoRA personalization.

## 4. Research on personalized LLMs, user modeling and memory systems (LaMP, surveys, MemGPT/Letta, mem0), and what transfers to Prompt Buddy

### Takeaway
The literature groups personalization into three families: training-time methods (per-user PEFT), inference-time methods (retrieval and prompting), and user-modelling methods (profiles and preference summaries). For a single user who cannot fine-tune Claude, the inference-time and user-modelling families transfer directly:
- retrieval of the user's own history (LaMP);
- natural-language preference rules distilled from edits (CIPHER);
- a curated memory store with add, update and delete operations (mem0), which could map naturally onto Obsidian notes.

### Cited Findings
- **Survey** ("A Survey on Personalized and Pluralistic Preference Alignment in LLMs", UCSD/UCLA/Adobe/OSU/AI2, April 2025):
  - Taxonomy of training-time, inference-time and user-modelling methods. User-specific parameters include user embeddings, per-user PEFT and soft prompts.
  - Evaluation uses multi-dimensional scoring, pairwise comparisons and LLM-as-judge with personas.
  - Open problems: online and continual personalization, long or complex user value statements, and unified metrics.
  — [arXiv 2504.07070](https://arxiv.org/abs/2504.07070)
- **mem0** (arXiv 2504.19413, ECAI 2025):
  - Extracts salient facts from conversations and consolidates them with ADD, UPDATE, DELETE and NOOP operations. A graph-memory variant scores about 2% higher overall.
  - Reports a 26% relative improvement in LLM-as-a-Judge score over OpenAI memory on LoCoMo.
  - Compared with sending full context, it reports 91% lower p95 latency and more than 90% token savings.
  — [arXiv 2504.19413](https://arxiv.org/abs/2504.19413)
- mem0's own marketing site claims newer scores of 92.5 on LoCoMo and 94.4 on LongMemEval at under 7k tokens per retrieval. These are vendor claims — [mem0.ai/research](https://mem0.ai/research). **Conflict:** the fetch summary said mem0 "consistently outperforms full-context". From training knowledge, the paper's own table shows full context with a higher J score than mem0, and mem0's advantage is cost and latency rather than accuracy **[verify in the paper's table before citing]**.
- **LoCoMo benchmark:** 10 long conversations averaging about 16k tokens, with 1,986 questions covering single-hop, multi-hop, temporal and open-domain recall — [AIM arXiv 2609.12320](https://arxiv.org/pdf/2609.12320). Other 2026 memory work includes "User as Code: Executable Memory for Personalized Agents" — [arXiv 2606.16707](https://arxiv.org/pdf/2606.16707)
- LaMP and CIPHER results are summarized in section 1 — [LaMP](https://arxiv.org/html/2304.11406v4), [CIPHER](https://arxiv.org/abs/2404.15269)

### Inferences (what transfers to Prompt Buddy)
1. **Profile memory as Obsidian notes:**
   - Keep a `Prompt Buddy profil.md` note of short Hungarian preference rules.
   - Claude updates it periodically in mem0 style (ADD, UPDATE, DELETE, NOOP), for example after every N feedback events. The rules come from patterns in accepted and rejected edits and skipped questions, following CIPHER.
   - Put the note in a cached system-prompt block. The user can read and edit it, which gives transparency and correction ability that bandits or LoRA cannot.
2. **Episodic retrieval:**
   - Use section 1's embedding index over past prompts, accepted edits and vault notes.
   - Use the top-k as few-shot examples, as in LaMP. Add recency weighting, since LaMP found recency effective in time-based settings.
3. **Category gating:** section 2's Beta/Thompson model decides which suggestion categories and clarifying questions to show.
4. **Fine-tuning:** postpone it. If done at all, run it in the cloud on logged DPO pairs, once there are about 1k or more pairs (unsourced heuristic).
- MemGPT/Letta (OS-style hierarchical memory with an agent that edits its own memory) is heavier than needed for a single-purpose desktop tool. The mem0-style extract-and-consolidate loop gives most of the benefit. Letta and MemGPT were not researched in detail, so this is an inference only.

### Gaps
- No Hungarian-language personalization benchmark or study was found.
- MemGPT/Letta current status and licensing were not fetched.
- The mem0 versus full-context accuracy comparison needs checking against the paper's table.
- No study was found that quantifies how many interactions a single user needs before retrieval-based personalization measurably helps.
