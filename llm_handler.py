import json
import logging
import os
import re
import urllib.request

# LM Studio runs a local server that speaks the OpenAI chat API
LLM_URL = os.getenv("LLM_URL", "http://localhost:1234/v1/chat/completions")
DEFAULT_MODEL = os.getenv("LLM_MODEL", "qwen")

from data_queries import (
    get_top_mutated_genes,
    get_least_mutated_genes,
    get_mutation_count_for_gene,
    get_genes_with_mutation_count_greater_than,
    get_total_patients,
    get_mutation_types_for_gene,
    get_mrna_expression,
    get_average_age_at_diagnosis,
    get_patient_count_by_stage,
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
h = logging.StreamHandler()
h.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s"))
logger.addHandler(h)


def fallback_parse(q: str):
    q = q.lower().strip()
    # Top N least mutated genes
    m = re.match(r"top\s+(\d+)\s+least mutated genes", q)
    if m:
        return "get_least_mutated_genes", {"n": int(m.group(1))}
    # Top N mutated genes
    m = re.match(r"top\s+(\d+)\s+mutated genes", q)
    if m:
        return "get_top_mutated_genes", {"n": int(m.group(1))}
    # Mutation count for a gene
    m = re.match(r"mutation count for (\w+)", q)
    if m:
        return "get_mutation_count_for_gene", {"gene": m.group(1).upper()}
    # Genes with > X mutations
    m = re.match(r"genes with more than\s+(\d+)\s+mutations", q)
    if m:
        return "get_genes_with_mutation_count_greater_than", {"x": int(m.group(1))}
    # How many patients?
    if "how many patients" in q:
        return "get_total_patients", {}
    # Average age at diagnosis
    if "average age at diagnosis" in q:
        return "get_average_age_at_diagnosis", {}
    # Patient count by tumor stage
    if "patient count by tumor stage" in q or "patients in each tumor stage" in q:
        return "get_patient_count_by_stage", {}
    # Mutation types for a gene
    m = re.match(r"mutation types for (\w+)", q)
    if m:
        return "get_mutation_types_for_gene", {"gene": m.group(1).upper()}
    # mRNA expression for a gene
    m = re.match(r"mrna expression of (\w+)", q)
    if m:
        return "get_mrna_expression", {"gene": m.group(1).upper()}
    return None, None

def call_llm(query: str, model: str, timeout: int) -> dict | None:
    prompt = (
        """
You are a data-driven assistant with these tools:
  • get_top_mutated_genes(n)
  • get_least_mutated_genes(n)
  • get_mutation_count_for_gene(gene)
  • get_genes_with_mutation_count_greater_than(x)
  • get_total_patients()
  • get_mutation_types_for_gene(gene)
  • get_mrna_expression(gene)
  • get_average_age_at_diagnosis()
  • get_patient_count_by_stage()

For any user query, choose exactly one tool + args and respond with JSON ONLY:
{"tool":"<tool_name>","args":{ /* args */ }}

Examples:
Query: "Top 5 mutated genes"
Response: {"tool":"get_top_mutated_genes","args":{"n":5}}

Query: "Top 10 least mutated genes"
Response: {"tool":"get_least_mutated_genes","args":{"n":10}}

Query: "Mutation count for EGFR"
Response: {"tool":"get_mutation_count_for_gene","args":{"gene":"EGFR"}}

Query: "Mutation types for TP53"
Response: {"tool":"get_mutation_types_for_gene","args":{"gene":"TP53"}}

Query: "Average age at diagnosis"
Response: {"tool":"get_average_age_at_diagnosis","args":{}}

Query: "Patient count by tumor stage"
Response: {"tool":"get_patient_count_by_stage","args":{}}

Rules:
- If the question cannot be answered with these tools (e.g. survival, treatment, smoking,
  sex, copy number, or anything unrelated to this dataset), respond:
  {"tool":"none","args":{}}
- If the question asks for two things, pick the ONE tool for the first thing asked.
- "At least N" means more than N-1. "The most/least mutated gene" means n = 1.

Query: "What is the survival rate?"
Response: {"tool":"none","args":{}}

IMPORTANT: Output exactly one JSON object, nothing else.
/no_think
"""
    )
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": query},
        ],
        "temperature": 0,  # same question -> same tool choice
    }).encode("utf-8")
    req = urllib.request.Request(LLM_URL, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.load(resp)["choices"][0]["message"]["content"].strip()
        # Qwen3 may "think" first inside <think>...</think>: drop that, then keep only the {...} part
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.S).strip()
        start = raw.find("{")
        if start == -1:
            logger.warning("LLM returned no JSON: %r", raw[:200])
            return None
        # Read only the FIRST JSON object, so a reply with two objects doesn't break parsing
        payload, _ = json.JSONDecoder().raw_decode(raw[start:])
        logger.info("🔍 LLM payload: %r", payload)
        return payload
    except Exception as e:
        logger.error("LLM call failed: %s", e)
        return None


def handle_query(raw: str, model: str = DEFAULT_MODEL, timeout: int = 180) -> str:
    """Route a plain-English question: regex fallback first, then the local LLM."""
    query = raw.lstrip("> ").strip()

    # Fast path: common questions are matched with regex, no LLM call needed
    tool, tool_args = fallback_parse(query)

    # Slow path: ask the local LLM to pick a tool
    if tool is None:
        resp = call_llm(query, model, timeout) or {}
        low = {k.lower(): v for k, v in resp.items()}
        tool = low.get("tool")
        tool_args = low.get("args", {})

    if not tool or tool == "none":
        return ("🚫 I can't answer that from this dataset. I can tell you about mutation counts, "
                "mutation types, mRNA expression, patient numbers, age at diagnosis and tumour stage.")

    try:
        if tool == "get_top_mutated_genes":
            res = get_top_mutated_genes(**tool_args)
        elif tool == "get_least_mutated_genes":
            res = get_least_mutated_genes(**tool_args)
        elif tool == "get_mutation_count_for_gene":
            res = get_mutation_count_for_gene(**tool_args)
        elif tool == "get_genes_with_mutation_count_greater_than":
            res = get_genes_with_mutation_count_greater_than(tool_args.get("x"))
        elif tool == "get_total_patients":
            res = get_total_patients()
        elif tool == "get_mutation_types_for_gene":
            res = get_mutation_types_for_gene(**tool_args)
        elif tool == "get_mrna_expression":
            res = get_mrna_expression(**tool_args)
        elif tool == "get_average_age_at_diagnosis":
            res = get_average_age_at_diagnosis()
        elif tool == "get_patient_count_by_stage":
            dist = get_patient_count_by_stage()
            return ", ".join(f"{stage}: {count}" for stage, count in dist.items())
        else:
            return f"🚫 I don’t know how to handle `{tool}`."

        # format list vs scalar
        if isinstance(res, list):
            return ", ".join(res) or "(none)"
        return str(res)

    except Exception as e:
        logger.error("Error running %s: %s", tool, e)
        return f"❗️ Error ({tool}): {e}"
