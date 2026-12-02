# cBioPortal Lung Cancer Chatbot

My MSc thesis project (Genomic Data Science, University of Galway): a chatbot that lets researchers ask plain-English questions about **lung adenocarcinoma (LUAD)** mutation and clinical data from cBioPortal.

It runs fully offline: a local LLM (originally **Phi** via Ollama, now **Qwen** via **LM Studio**) reads the question and picks the right SQL query to run against a **SQLite** database.

## How it works

```
question ──► regex fallback ──match──► SQL query (SQLite) ──► answer
                 │ no match
                 ▼
          local LLM (Qwen) picks a tool, replies in JSON
          {"tool": "get_top_mutated_genes", "args": {"n": 5}}
```

- **Data:** the TCGA LUAD study downloaded from [cBioPortal](https://www.cbioportal.org/study/summary?id=luad_tcga), loaded into SQLite (originally MySQL; moved to SQLite so the project runs with zero setup).
- **LLM as a router:** the model doesn't answer from memory. It chooses one of 9 query functions, so every answer comes from the real data.
- **Regex fallback:** common questions are matched before calling the LLM. The local model was slow on my hardware and sometimes returned invalid JSON, so this made the bot faster and more reliable.

## Example questions

| Question | What it runs |
|---|---|
| Top 10 mutated genes | `get_top_mutated_genes(10)` |
| Top 5 least mutated genes | `get_least_mutated_genes(5)` |
| Mutation count for EGFR | `get_mutation_count_for_gene("EGFR")` |
| Mutation types for TP53 | `get_mutation_types_for_gene("TP53")` |
| Genes with more than 50 mutations | `get_genes_with_mutation_count_greater_than(50)` |
| How many patients | `get_total_patients()` |
| mRNA expression of TP53 | `get_mrna_expression("TP53")` |
| Average age at diagnosis | `get_average_age_at_diagnosis()` |
| Patient count by tumor stage | `get_patient_count_by_stage()` |

## Project files

| File | Purpose |
|---|---|
| `chatbot.py` | Start here: the chat loop |
| `llm_handler.py` | Regex fallback + LLM tool selection (LM Studio API) |
| `load_data.py` | Loads the cBioPortal study files into the database |
| `data_queries.py` | The SQL query functions |
| `db_config.py` | Database file location |

## Database tables expected

| Table | Columns used |
|---|---|
| `mutations` | `gene`, `patient_id`, `mutation_type` |
| `mrna_expression` | `gene`, `expression_value` |
| `clinical_patient` | `age_at_diagnosis`, `tumor_stage` |

## Run it

1. **Install:** Python and [LM Studio](https://lmstudio.ai) with a Qwen model. No database server needed.
2. **Get the data:** download [luad_tcga.tar.gz](https://cbioportal-datahub.s3.amazonaws.com/luad_tcga.tar.gz) and extract it into `Data/`:
   ```bash
   tar -xzf luad_tcga.tar.gz -C Data
   ```
3. **Load it:**
   ```bash
   python load_data.py      # standard library only, nothing to pip install
   ```
4. **Start LM Studio's local server** (Developer tab → Start Server) with your Qwen model loaded.
5. **Chat:**
   ```bash
   python chatbot.py --model qwen3-14b
   ```

## Next steps
- Version 2: query the live cBioPortal REST API instead of a static download
- Support more than one cancer study

**Author:** Pauras Raut · [LinkedIn](https://www.linkedin.com/in/pauras-raut-369a511aa/)

## Accuracy test

I tested how often the local LLM (Qwen3-14B) picks the right query, using 72 labelled questions (`eval.py`).

| Question set | Before prompt fix | After |
|---|---|---|
| 50 standard questions | 50/50 (100%) | 50/50 (100%) |
| 22 hard questions (out of scope, typos, two-in-one, tricky wording) | 11/22 (50%) | 21/22 (95%) |

**What fixed it:** the model originally had no way to say "I can't answer that", so it forced a query for questions like survival rate. I added a `none` option and clear rules to the prompt, and made the parser read only the first JSON answer when the model returned two.

**Caveat:** the prompt was improved while looking at these questions, so the next step is testing on fresh, unseen ones.

Average answer time: about 3 seconds per question, running locally.

## Accuracy test

I tested how often the local LLM (Qwen3-14B) picks the right query, using 72 labelled questions (`eval.py`).

| Question set | Before prompt fix | After |
|---|---|---|
| 50 standard questions | 50/50 (100%) | 50/50 (100%) |
| 22 hard questions (out of scope, typos, two-in-one, tricky wording) | 11/22 (50%) | 21/22 (95%) |

**What fixed it:** the model originally had no way to say "I can't answer that", so it forced a query for questions like survival rate. I added a `none` option and clear rules to the prompt, and made the parser read only the first JSON answer when the model returned two.

**Caveat:** the prompt was improved while looking at these questions, so the next step is testing on fresh, unseen ones.

Average answer time: about 3 seconds per question, running locally.

### Fresh unseen questions
To check the prompt fix wasn't just fitted to the test, I wrote 13 new questions after the fix and didn't change anything afterwards: **12/13 (92%)**.

The only miss: "40 **or more** mutations" became "more than **40**". That's an off-by-one, the same kind of error as the one miss in the hard set. **Lesson:** don't ask the LLM to do arithmetic on boundaries. The next fix is in code (an inclusive "at least" option on the tool), not in the prompt.
