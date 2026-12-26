# Evaluation

Everything here was executed on an Apple M2 with 8 GB of memory. Tables are written by `python -m evaluation.report` from the raw files in `evaluation/results/`.

**What these numbers are not.** The campus notices are synthetic, written by the author of the system. They show how the parts compare and where they break. They do not predict accuracy on real Columbia notices, which we could not collect. There are no users or usage figures.

## Data

- 42 notice families (55 notices), each one situation with its revisions. 211 scenarios pair a family with a person's plan. 12 more cover missing places, unsupported places, vague requests, typing errors and planted instructions.
- Real data: an MTA outage feed captured on 26 December 2026. It serves as distractors in every agent scenario and as the source of 18 retrieval queries.
- Families are split in file order, alternately, into development (104 scenarios) and test (107). The split was fixed before any score was seen.

### Labelling rules

| Label | Meaning |
|---|---|
| Directly relevant | In effect at the destination, or on its only step-free route, at the time of the visit, and the person needs step-free access. A closed building is relevant to everyone. |
| Potentially relevant | Old with no update, undated or contradicted; or in effect but the person can use stairs. |
| Irrelevant | Another place, already over, restored, not started yet, or not a disruption. |
| Insufficient information | The notice names no place. |

Labels come from the truth recorded with each family, through a function that shares no code with the engine. The same person wrote both, so shared blind spots are possible.

## Agent, held-out test split

<!-- agent -->
| System | Accuracy | Macro-F1 | Missed disruptions | Irrelevant alerts |
| --- | ---: | ---: | ---: | ---: |
| LLM alone | 20.6% | 0.12 | 42.6% | 0.0% |
| LLM + standard RAG (top 5) | 39.3% | 0.23 | 53.2% | 50.0% |
| LLM given the right notices | 49.5% | 0.28 | 51.1% | 41.1% |
| Agent, no temporal reasoning, no verifier (first run) | 57.9% | 0.56 | 4.3% | 50.0% |
| Agent with verifier, no temporal reasoning (first run) | 57.9% | 0.56 | 4.3% | 50.0% |
| Full agent (first run) | 88.8% | 0.84 | 4.3% | 1.8% |
| Agent, no temporal reasoning, no verifier (final) | 68.2% | 0.75 | 4.3% | 50.0% |
| Agent with verifier, no temporal reasoning (final) | 68.2% | 0.75 | 4.3% | 50.0% |
| Full agent (final) | 97.2% | 0.98 | 4.3% | 1.8% |
<!-- end -->

- **Time matters most.** Without temporal reasoning, half of the irrelevant cases raise an alert.
- **First run against final.** Development errors exposed three parser faults ("stairs are fine", a date after "on College Walk", "St." read as the end of a sentence). Fixing them lifted the test score too. Test errors were read only after the last change.
- **The verifier did not change these scores.** The built-in composer only writes sentences from facts it holds, so there was nothing to remove. It is measured separately below.
- **No answer claimed documented access where a disruption applied** (0 of 211).
- The two missed disruptions are Philosophy Hall when the Dodge elevator is out. Our map has no step-free path to that building at all, so the agent answers that it cannot confirm a way in, without giving the reason.
- All 12 special cases passed in the final run, 10 of 12 in the first.

<!-- per_class -->
| Gold \ predicted | directly relevant | potentially relevant | irrelevant | insufficient information | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| directly relevant | 30 | 0 | 2 | 0 | 0.968 | 0.938 |
| potentially relevant | 0 | 15 | 0 | 0 | 1.0 | 1.0 |
| irrelevant | 1 | 0 | 55 | 0 | 0.965 | 0.982 |
| insufficient information | 0 | 0 | 0 | 4 | 1.0 | 1.0 |
<!-- end -->

## Local language model baselines

Qwen2.5-1.5B-Instruct, 4-bit, llama.cpp, temperature 0, output constrained to a JSON schema. All 211 scenarios. "Standard RAG" is given five notices from hybrid search; the last row is given exactly the right ones.

<!-- llm -->
| System | Requests | Accuracy | Citations correct | Failed calls | Tokens in | Tokens out | P50 ms | P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM alone | 211 | 20.4% | n/a | 0 | 195 | 21 | 769 | 832 |
| LLM + standard RAG (top 5) | 211 | 38.9% | 22.0% | 0 | 440 | 47 | 2586 | 6618 |
| LLM given the right notices | 211 | 47.4% | 90.0% | 2 | 247 | 23 | 1249 | 2388 |
<!-- end -->

- None of the three beats always answering "irrelevant", which scores 51%.
- With search results the model usually cited three notices whether or not they mattered, so 22% of its citations were right.
- Given exactly the right notices it still got most cases wrong. It often called a finished or later outage relevant.
- The comparison favours the agent. The agent knows from its map which buildings depend on the Dodge elevator, and the prompt does not say so. The prompt also leaves out that a closed building affects everyone.

This is a small model chosen because it runs offline at no cost. The result says nothing about larger hosted models, which were not tested because no key was available. An earlier run is not reported: its prompt never explained what a citation was. No API was called, so cost per request is zero.

As a request parser, the model matched the rules on 27 of 27 sampled requests and improved none.

## Retrieval

595 documents, 113 queries (95 synthetic, 18 from real MTA outages). 22 queries have an older notice that no longer applies.

<!-- retrieval -->
| System | Hit@1 | Recall@5 | Precision@5 | MRR | nDCG@5 | Stale notice ranked above current | P50 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | 0.20 | 0.66 | 0.15 | 0.39 | 0.43 | 81.8% | 0.4 |
| Dense, static (potion-base-2M) | 0.16 | 0.47 | 0.10 | 0.29 | 0.32 | 72.7% | 0.36 |
| Dense, transformer (MiniLM-L6) | 0.41 | 0.60 | 0.14 | 0.50 | 0.51 | 50.0% | 7.41 |
| Hybrid (BM25 + static) | 0.21 | 0.79 | 0.18 | 0.45 | 0.52 | 77.3% | 0.64 |
| Hybrid (BM25 + MiniLM) | 0.52 | 0.69 | 0.16 | 0.62 | 0.61 | 77.3% | 7.81 |
| Hybrid + cross-encoder rerank (GPU) | 0.56 | 0.86 | 0.20 | 0.68 | 0.72 | 63.6% | 31.33 |
| Hybrid + structured rerank | 0.64 | 0.89 | 0.20 | 0.75 | 0.78 | 77.3% | 1.07 |
| Hybrid + structured + temporal | 0.67 | 0.90 | 0.20 | 0.78 | 0.81 | 36.4% | 1.12 |
<!-- end -->

- Structured reranking beat a cross-encoder and costs about 1 ms on a CPU. The cross-encoder's time is on a GPU.
- **On the 18 real queries the cross-encoder was better at rank 1** (0.56 against 0.22), while ours had higher recall at 5 (0.90 against 0.81). At real stations the elevator's reference page often outranks its outage notice. This is why the agent looks up named places directly instead of searching.
- The transformer embeddings beat the 4 MB static table, 0.51 to 0.32 nDCG. The static table is used because it runs in a browser without a second model runtime.
- The first cross-encoder run was invalid: the library returned NaN for every pair on this CPU, which left the hybrid order unchanged. The benchmark now rejects non-finite scores.

## Relevance classification

Five-fold cross-validation grouped by family, so revisions of a notice never cross folds. 211 examples.

<!-- relevance -->
| Classifier | Accuracy | Macro-F1 | Missed disruptions | Irrelevant alerts |
| --- | ---: | ---: | ---: | ---: |
| Majority class | 51.2% | 0.17 | 100.0% | 0.0% |
| Keyword match | 46.0% | 0.25 | 26.3% | 50.0% |
| TF-IDF + logistic regression | 49.3% | 0.38 | 42.1% | 50.9% |
| Embedding similarity + logistic regression | 15.6% | 0.15 | 7.4% | 41.7% |
| Embedding interaction + logistic regression | 46.4% | 0.37 | 31.6% | 58.3% |
| Extracted features + logistic regression | 75.8% | 0.81 | 10.5% | 32.4% |
| Extracted features + gradient boosting | 85.8% | 0.88 | 15.8% | 11.1% |
<!-- end -->

Text models learn little from this much data, because the answer depends on comparing dates and places. Features recovered by the extraction step carry most of the signal. The rules remain in production: they score higher, need no training data and can state a reason. The trained models are baselines, not part of the product.

## Verifier

190 correct claims from real answers, each corrupted in known ways. The verifier withheld none of the correct claims.

<!-- verifier -->
| Corruption | Claims | Caught |
| --- | ---: | ---: |
| citation removed | 190 | 100.0% |
| citation invented | 190 | 100.0% |
| building swapped | 95 | 100.0% |
| overclaim added | 190 | 100.0% |
| wrong source cited | 190 | 82.1% |
| distance changed | 33 | 100.0% |
| date changed | 27 | 96.3% |
<!-- end -->

Citing the wrong source is the weak spot: a claim with no place, number or code gives the check little to compare.

## Latency

62 requests on identical data. "Simulated I/O" adds 20 ms to each tool, because tools read memory and parallelism would otherwise show nothing.

<!-- latency -->
| Configuration | Mean ms | P50 ms | P95 ms | Tool calls | Same answer as production |
| --- | ---: | ---: | ---: | ---: | ---: |
| No caching: index, embeddings and graph rebuilt per request | 50.06 | 48.79 | 57.3 | 7.79 | 100.0% |
| Cached per snapshot (production) | 5.46 | 4.73 | 12.95 | 7.79 | 100.0% |
| 20 ms simulated I/O per tool, sequential | 166.71 | 169.73 | 206.45 | 7.79 | 100.0% |
| 20 ms simulated I/O per tool, parallel | 124.89 | 125.77 | 142.06 | 7.79 | 100.0% |
| Every tool called | 170.98 | 128.76 | 283.86 | 12.6 | 3.2% |
<!-- end -->

- Caching the index and graph per snapshot removes about 90% of the time. A new snapshot builds a new index, so nothing outdated is served from cache.
- Profiling found that 464 station patterns were compiled for every sentence checked. A substring test first took the median from 55 ms (measured while other benchmarks were running) to 5 ms.
- "Every tool called" produces different answers because unrequested tools add drafts and contacts.
- In a browser, the first answer took about 6 seconds and later ones about 50 ms on the same machine.

## Not measured

Real users, real Columbia notices, hosted language models, prompt optimisation, model routing and context compression. The last three apply only once a language model is in the main path.

## Reproduce

```
pip install -e ".[server,dev,eval]"
export PYTHONPATH=engine:.
python -m evaluation.build_datasets
python -m evaluation.bench_agent test
python -m evaluation.bench_relevance
python -m evaluation.bench_retrieval      # needs an Apple GPU for the cross-encoder
python -m evaluation.bench_verifier
python -m evaluation.bench_latency
python -m evaluation.bench_llm            # start llama-server first, see the file
python -m evaluation.report
```
