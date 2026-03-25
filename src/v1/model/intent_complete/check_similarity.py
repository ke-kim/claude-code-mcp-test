"""
Check similarity between answers.txt chunks and intent_old inform.json answer sets.
Prints warnings for any matched pair whose average similarity is below 0.95.

No files are modified by this script.

Usage:
    python check_similarity.py
    python check_similarity.py --dirs 60_missing_ice_cream 61_meeting_other_department
    python check_similarity.py --threshold 0.90
"""

import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from tqdm import tqdm

from replace_answers import is_special_answers, parse_answers_txt

BASE_DIR = Path(__file__).parent
INTENT_OLD_DIR = BASE_DIR.parents[3] / "intent_old"

YELLOW = "\033[93m"
RED = "\033[91m"
CYAN = "\033[96m"
GREEN = "\033[92m"
BOLD = "\033[1m"
RESET = "\033[0m"


def contains_korean(s: str) -> bool:
    return bool(re.search(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]", s))


def strip_korean(s: str) -> str:
    s = re.sub(r"\s*\([^)]*[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f][^)]*\)", "", s)
    s = re.sub(r"\s*[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]+[\w\s.,!?]*", "", s)
    return s.strip()


def clean_sentence(s: str) -> str | None:
    if not contains_korean(s):
        return s
    cleaned = strip_korean(s)
    if not cleaned or not re.search(r"[a-zA-Z]", cleaned):
        return None
    return cleaned


def normalize(s: str) -> str:
    s = re.sub(r"[^\x00-\x7F]", "", s)  # strip all non-ASCII (hidden unicode, etc.)
    return re.sub(r"[^\w\s']", "", s.lower()).strip()


def compute_match_score(chunk_sentences: list[str], answer_set: list[str]) -> float:
    if not chunk_sentences or not answer_set:
        return 0.0
    norm_answers = [normalize(a) for a in answer_set]
    total = 0.0
    for sent in chunk_sentences:
        norm_sent = normalize(sent)
        best = max(SequenceMatcher(None, norm_sent, na).ratio() for na in norm_answers)
        total += best
    return total / len(chunk_sentences)


def compute_per_sentence_scores(
    chunk_sentences: list[str], answer_set: list[str]
) -> list[tuple[str, str, float]]:
    """Return per-sentence detail: (chunk_sent, best_matching_answer, score)."""
    if not chunk_sentences or not answer_set:
        return []
    norm_answers = [normalize(a) for a in answer_set]
    details = []
    for sent in chunk_sentences:
        norm_sent = normalize(sent)
        best_idx = max(range(len(norm_answers)), key=lambda i: SequenceMatcher(None, norm_sent, norm_answers[i]).ratio())
        best_score = SequenceMatcher(None, norm_sent, norm_answers[best_idx]).ratio()
        details.append((sent, answer_set[best_idx], best_score))
    return details


def check_directory(dir_path: Path, threshold: float) -> int:
    """Check a single intent directory. Returns the number of warnings emitted."""
    warn_count = 0
    answers_path = dir_path / "answers.txt"
    inform_path = dir_path / "inform.json"
    old_dir = INTENT_OLD_DIR / dir_path.name
    old_inform_path = old_dir / "inform.json"

    if not answers_path.exists() or not inform_path.exists():
        return 0
    if not old_inform_path.exists():
        return 0

    chunks = parse_answers_txt(str(answers_path))
    if not chunks:
        return 0

    chunk_sentences_list = []
    for chunk in chunks:
        raw_sentences = [chunk["representative"]] + chunk["similar"]
        cleaned = []
        for s in raw_sentences:
            result = clean_sentence(s)
            if result is not None:
                result = result.replace("{", "[").replace("}", "]")
                cleaned.append(result)
        chunk_sentences_list.append(cleaned)

    with open(old_inform_path, "r", encoding="utf-8") as f:
        old_data = json.load(f)
    old_intent_num = old_data.get("intent_num", {})
    old_answer_sets = {}
    for key, value in old_intent_num.items():
        answers = value.get("answers", [])
        if not is_special_answers(answers):
            old_answer_sets[key] = answers

    if not old_answer_sets:
        return 0

    scores = {}
    for akey, answer_set in old_answer_sets.items():
        for cidx, chunk_sents in enumerate(chunk_sentences_list):
            scores[(akey, cidx)] = compute_match_score(chunk_sents, answer_set)

    assignments = {}
    for akey in old_answer_sets:
        best_cidx = max(range(len(chunk_sentences_list)), key=lambda c: scores[(akey, c)])
        best_score = scores[(akey, best_cidx)]
        if best_score >= 0.3:
            assignments[akey] = (best_cidx, best_score)

    for akey, (cidx, avg_score) in sorted(
        assignments.items(),
        key=lambda x: (0, int(x[0])) if x[0].lstrip("-").isdigit() else (1, x[0]),
    ):
        if avg_score >= threshold:
            continue

        warn_count += 1
        chunk_sents = chunk_sentences_list[cidx]
        answer_set = old_answer_sets[akey]
        details = compute_per_sentence_scores(chunk_sents, answer_set)

        print(f"\n{RED}{BOLD}⚠ WARNING [{dir_path.name}] key={akey} -> chunk[{cidx}]  avg_score={avg_score:.4f}{RESET}")
        print(f"{CYAN}  ── Chunk sentences (answers.txt) vs Best-match old answers ──{RESET}")
        for sent, matched_ans, sc in details:
            color = GREEN if sc >= threshold else YELLOW if sc >= 0.8 else RED
            print(f"    {color}[{sc:.4f}]{RESET}  chunk: {sent}")
            print(f"            old  : {matched_ans}")
            if sc < 1.0:
                print(f"            norm_chunk: {repr(normalize(sent))}")
                print(f"            norm_old  : {repr(normalize(matched_ans))}")

    return warn_count


def main():
    parser = argparse.ArgumentParser(
        description="Check similarity between answers.txt and intent_old — no files modified"
    )
    parser.add_argument("--dirs", nargs="*", help="Specific directory names to process")
    parser.add_argument(
        "--threshold", type=float, default=0.95,
        help="Similarity threshold below which to warn (default: 0.95)",
    )
    args = parser.parse_args()

    if args.dirs:
        dirs = [BASE_DIR / d for d in args.dirs]
    else:
        dirs = sorted(
            [d for d in BASE_DIR.iterdir() if d.is_dir() and re.match(r"^\d+_", d.name)],
            key=lambda d: d.name,
        )

    total_warnings = 0
    for dir_path in tqdm(dirs, desc="Checking directories", unit="dir"):
        total_warnings += check_directory(dir_path, args.threshold)

    print(f"\n{'='*60}")
    if total_warnings:
        print(f"{RED}{BOLD}Total warnings: {total_warnings} pairs below threshold {args.threshold}{RESET}")
    else:
        print(f"{GREEN}{BOLD}All matched pairs have avg similarity >= {args.threshold}{RESET}")


if __name__ == "__main__":
    main()
