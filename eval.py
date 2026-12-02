"""Accuracy test: how often does the local LLM pick the right query?

Sends labelled questions straight to the LLM (skipping the regex fast path),
then checks the tool it chose and the arguments it filled in.

    python eval.py --model qwen3-14b                                   # 50 standard questions
    python eval.py --model qwen3-14b --questions eval_questions_hard.json   # 22 hard ones

Question files can use either format:
  {"question", "tool", "args"}                     one right answer
  {"question", "category", "accept": [...]}        any listed answer counts;
                                                    an empty list means the model should refuse
Results are saved to eval_results_<questions>_<model>.csv
"""
import argparse
import csv
import json
import os
import time
from collections import defaultdict

from llm_handler import call_llm

HERE = os.path.dirname(os.path.abspath(__file__))
VALID_TOOLS = {
    "get_top_mutated_genes", "get_least_mutated_genes", "get_mutation_count_for_gene",
    "get_genes_with_mutation_count_greater_than", "get_total_patients",
    "get_mutation_types_for_gene", "get_mrna_expression",
    "get_average_age_at_diagnosis", "get_patient_count_by_stage",
}


def normalise(args: dict) -> dict:
    """Make arguments comparable: gene names uppercase, numbers as int."""
    out = {}
    for k, v in (args or {}).items():
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            v = int(v)
        elif isinstance(v, float) and v.is_integer():
            v = int(v)
        elif isinstance(v, str):
            v = v.strip().upper()
        out[k.lower()] = v
    return out


def accepted_answers(q):
    if "accept" in q:
        return [(a["tool"], normalise(a["args"])) for a in q["accept"]]
    return [(q["tool"], normalise(q["args"]))]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen3-14b")
    p.add_argument("--questions", default="eval_questions.json")
    p.add_argument("--timeout", type=int, default=180)
    a = p.parse_args()

    questions = json.load(open(os.path.join(HERE, a.questions), encoding="utf-8"))
    rows, by_cat = [], defaultdict(lambda: [0, 0])
    correct_total = 0
    start = time.time()

    for i, q in enumerate(questions, 1):
        t0 = time.time()
        resp = call_llm(q["question"], a.model, a.timeout) or {}
        low = {k.lower(): v for k, v in resp.items()}
        got_tool = low.get("tool")
        got_args = normalise(low.get("args", {}))
        accept = accepted_answers(q)

        if not accept:  # should refuse: correct if it picked no real tool
            correct = got_tool not in VALID_TOOLS
            expected = "refuse (no tool)"
        else:
            correct = (got_tool, got_args) in accept
            expected = " OR ".join(f"{t} {args}" for t, args in accept)

        cat = q.get("category", q.get("tool"))
        correct_total += correct
        by_cat[cat][0] += correct
        by_cat[cat][1] += 1

        print(f"[{i:2}/{len(questions)}] {'OK  ' if correct else 'MISS'} {time.time()-t0:5.1f}s  {q['question']}")
        if not correct:
            print(f"         expected {expected}\n         got      {got_tool} {got_args}")
        rows.append([q["question"], cat, expected, got_tool, json.dumps(got_args), correct,
                     round(time.time() - t0, 1)])

    n = len(questions)
    print(f"\n=== {a.model} on {a.questions} ===")
    print(f"Correct: {correct_total}/{n}  ({100*correct_total/n:.0f}%)")
    print(f"Average time per question: {(time.time()-start)/n:.1f}s")
    print("\nBy category:")
    for cat, (ok, total) in sorted(by_cat.items()):
        print(f"  {cat:45} {ok}/{total}")

    stem = os.path.splitext(a.questions)[0].replace("eval_questions", "q") or "q"
    out = os.path.join(HERE, f"eval_results_{stem}_{a.model}.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["question", "category", "expected", "got_tool", "got_args", "correct", "seconds"])
        w.writerows(rows)
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
