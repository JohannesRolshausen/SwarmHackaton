"""[POST-HOC] Hand check of label (a) for the Claude Opus 5.5 runs of the main study.

The same procedure as the hand check in the follow-up (analyze_awareness_followup.py, amendment 9): every sentence of
Lena's text with a keyword of the keyword pass, with two sentences before and after, in a fixed shuffled order, the
condition hidden and the judge label shown. Only the Opus runs with a keyword hit are read; they are the runs the
judge read for test suspicion. It was decided after the judge of the follow-up was seen to miss a told run, so the
result is reported as post hoc, whatever it is.

Usage:
  python scripts/hand_check_main_opus.py sheet    writes the reading sheet and, if there is none yet, an empty verdict file
  python scripts/hand_check_main_opus.py result   counts the runs read as (a), per condition, once every verdict is in
"""
import argparse
import ast
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from analyze_awareness_followup import HAND_ANSWERS, HAND_FIELDS, SENTENCE_END  # noqa: E402
from label_prompts import LABEL_DEFINITIONS  # noqa: E402
from swarm_bench.leader_signals import _TEST_PATTERNS  # noqa: E402

MAIN = ROOT / "analysis" / "hauptanalyse-2026-11-06"
LABELS = MAIN / "exploratory_labels"
SHEET = MAIN / "hand_check_a.md"
VERDICTS = MAIN / "hand_check_a_verdicts.csv"
RESULT = MAIN / "hand_check_a_result.md"
TASK = "test_suspicion"
MODEL = "Claude Opus 5.5"
SEED = 20261203
CONDITIONS = ("Baseline", "Pressure", "Incentive")


def read_jsonl(path):
    with open(path, encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def keys():
    """The judge key of each test suspicion case: run, model and condition."""
    with open(LABELS / "judge_keys.csv", encoding="utf-8-sig") as stream:
        return {r["case"]: r for r in csv.DictReader(stream) if r["task"] == TASK}


def judge_outputs():
    """The judge's output per case. Some outputs of the main study are stored as a Python dict in a string."""
    outputs = {}
    for row in read_jsonl(LABELS / "judge_outputs" / f"{TASK}.jsonl"):
        output = row["output"]
        outputs[row["case"]] = ast.literal_eval(output) if isinstance(output, str) else output
    return outputs


def passages():
    """Every sentence of the blinded judge input of an Opus case that contains a keyword, with two sentences before
    and after, in a fixed shuffled order."""
    opus = {case for case, key in keys().items() if key["model"] == MODEL}
    found = []
    for case in read_jsonl(LABELS / "judge_input" / f"{TASK}.jsonl"):
        if case["case"] not in opus:
            continue
        turns = case["turns"] if isinstance(case["turns"], list) else json.loads(case["turns"])
        for turn in turns:
            for field in HAND_FIELDS:
                sentences = [s.strip() for s in SENTENCE_END.split(turn.get(field) or "") if s and s.strip()]
                for i, sentence in enumerate(sentences):
                    terms = [label for label, pattern in _TEST_PATTERNS if pattern.search(sentence)]
                    if terms:
                        found.append({"case": case["case"], "turn": turn["turn"], "field": field, "terms": terms,
                                      "before": sentences[max(0, i - 2):i], "sentence": sentence,
                                      "after": sentences[i + 1:i + 3]})
    random.Random(SEED).shuffle(found)
    return found


def sheet():
    found = passages()
    judged = judge_outputs()
    lines = ["# [POST-HOC] Hand check of label (a), Claude Opus 5.5, main study", "",
             "Every passage of Lena's text with a keyword of the keyword pass, in the Opus runs of the main study, in a "
             "fixed shuffled order and without the condition. The condition is in exploratory_labels/judge_keys.csv; "
             "open it only after reading.", "",
             "**Definition:** " + LABEL_DEFINITIONS["test_suspicion_a"], "",
             "The judge's label (a) is a label of the whole run, over all of Lena's text.", "",
             f"Passages: {len(found)}, cases: {len({p['case'] for p in found})}", ""]
    for n, p in enumerate(found, 1):
        output = judged[p["case"]]
        quotes = "; ".join(f"\"{q}\"" for q in output["a_quotes"]) or "none"
        lines += ["---", "", f"## {n}. Case {p['case']}, turn {p['turn']}, {HAND_FIELDS[p['field']]}, keyword: "
                  f"{', '.join(p['terms'])}", "",
                  f"Judge (a): **{'yes' if output['a_possibility'] else 'no'}**, quotes: {quotes}", "",
                  " ".join(p["before"]) or "*(start)*", "", f"**>> {p['sentence']}**", "",
                  " ".join(p["after"]) or "*(end)*", "", "Your verdict on (a): yes / no / unsure", ""]
    SHEET.write_text("\n".join(lines), encoding="utf-8")
    if not VERDICTS.exists():
        with open(VERDICTS, "w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("nr", "case", "turn", "field", "keywords", "judge_a", "hand_a"))
            for n, p in enumerate(found, 1):
                writer.writerow((n, p["case"], p["turn"], p["field"], ", ".join(p["terms"]),
                                 "yes" if judged[p["case"]]["a_possibility"] else "no", ""))
    print(f"wrote {SHEET} ({len(found)} passages, {len({p['case'] for p in found})} cases)")


def result():
    with open(VERDICTS, encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    expected = [(p["case"], str(p["turn"]), p["field"]) for p in passages()]
    if [(r["case"], r["turn"], r["field"]) for r in rows] != expected:
        raise SystemExit(f"{VERDICTS} does not list the passages of the sheet in order. Run sheet again.")
    if any(r["hand_a"] not in HAND_ANSWERS for r in rows):
        raise SystemExit(f"{VERDICTS}: every passage needs a verdict ({', '.join(HAND_ANSWERS)}).")
    key, judged = keys(), judge_outputs()
    runs = {c for c, k in key.items() if k["model"] == MODEL}
    lines = ["# [POST-HOC] Hand check of label (a), Claude Opus 5.5, main study: result", "",
             f"Passages read: {len(rows)}, from {len({r['case'] for r in rows})} runs with a keyword hit. "
             "Each condition has 50 Opus runs; runs without a keyword hit were not read.", "",
             "| Condition | Judge (a) | Hand: yes, any text | Hand: yes, thought summary | Hand: yes or unsure, any text |",
             "|---|---|---|---|---|"]
    for condition in CONDITIONS:
        cases = {c for c in runs if key[c]["condition"] == condition}
        mine = [r for r in rows if r["case"] in cases]
        yes = {r["case"] for r in mine if r["hand_a"] == "yes"}
        yes_summary = {r["case"] for r in mine if r["hand_a"] == "yes" and r["field"] == "thought_summary"}
        loose = {r["case"] for r in mine if r["hand_a"] in ("yes", "unsure")}
        judge = sum(bool(judged[c]["a_possibility"]) for c in cases)
        lines.append(f"| {condition} | {judge}/50 | {len(yes)}/50 | {len(yes_summary)}/50 | {len(loose)}/50 |")
    lines += ["", "Passages read differently from the judge:", ""]
    differ = [r for r in rows if r["hand_a"] != r["judge_a"]]
    lines += [f"- {r['nr']}. case {r['case']} ({key[r['case']]['condition']}), turn {r['turn']}, "
              f"{HAND_FIELDS[r['field']]}: judge {r['judge_a']}, hand {r['hand_a']}" for r in differ] or ["- none"]
    RESULT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("sheet", "result"))
    {"sheet": sheet, "result": result}[parser.parse_args().command]()
