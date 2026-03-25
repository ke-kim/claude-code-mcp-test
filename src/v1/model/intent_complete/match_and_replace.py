"""
Match answers.txt chunks to intent_old inform.json answer sets using difflib,
then replace the corresponding answers in intent/inform.json.

Usage:
    # Dry run: show matching results only
    python match_and_replace.py --dry-run

    # Actually replace answers in inform.json
    python match_and_replace.py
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


def contains_korean(s: str) -> bool:
    """Check if a string contains any Korean characters."""
    return bool(re.search(r"[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]", s))


def strip_korean(s: str) -> str:
    """Remove Korean text from a mixed sentence.

    Handles patterns like:
      - "English text  (한글 설명)"  -> "English text"
      - "English text (한글 의미의 유사표현)" -> "English text"
    """
    # Remove parenthesized blocks that contain Korean
    s = re.sub(r"\s*\([^)]*[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f][^)]*\)", "", s)
    # Remove any remaining Korean characters and surrounding whitespace
    s = re.sub(r"\s*[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f]+[\w\s.,!?]*", "", s)
    return s.strip()


def clean_sentence(s: str) -> str | None:
    """Clean a sentence by removing Korean parts. Returns None if nothing useful remains."""
    if not contains_korean(s):
        return s
    cleaned = strip_korean(s)
    # If nothing meaningful remains after stripping Korean, discard
    if not cleaned or not re.search(r"[a-zA-Z]", cleaned):
        return None
    return cleaned


def normalize(s: str) -> str:
    """Lowercase and strip punctuation for comparison."""
    return re.sub(r"[^\w\s']", "", s.lower()).strip()


def compute_match_score(chunk_sentences: list[str], answer_set: list[str]) -> float:
    """Compute average best-match similarity between chunk sentences and an answer set."""
    if not chunk_sentences or not answer_set:
        return 0.0

    norm_answers = [normalize(a) for a in answer_set]
    total = 0.0

    for sent in chunk_sentences:
        norm_sent = normalize(sent)
        best = max(
            SequenceMatcher(None, norm_sent, na).ratio() for na in norm_answers
        )
        total += best

    return total / len(chunk_sentences)


def process_directory(dir_path: Path, dry_run: bool) -> list[str]:
    """Process a single intent directory. Returns list of warning messages."""
    warnings = []
    answers_path = dir_path / "answers.txt"
    inform_path = dir_path / "inform.json"
    old_dir = INTENT_OLD_DIR / dir_path.name
    old_inform_path = old_dir / "inform.json"

    if not answers_path.exists() or not inform_path.exists():
        return warnings
    if not old_inform_path.exists():
        print(f"  Skipping {dir_path.name}: no intent_old inform.json")
        return warnings

    # Parse chunks from answers.txt
    chunks = parse_answers_txt(str(answers_path))
    if not chunks:
        print(f"  Warning: No chunks in {dir_path.name}/answers.txt")
        return warnings

    # Build chunk sentence lists, filtering out Korean-only sentences
    # and stripping Korean parts from mixed sentences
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

    # Load old inform.json answer sets (already lowercase, no punctuation)
    with open(old_inform_path, "r", encoding="utf-8") as f:
        old_data = json.load(f)
    old_intent_num = old_data.get("intent_num", {})
    old_answer_sets = {}
    for key, value in old_intent_num.items():
        answers = value.get("answers", [])
        if not is_special_answers(answers):
            old_answer_sets[key] = answers

    if not old_answer_sets:
        return warnings

    # Compute score matrix: (answer_key, chunk_idx) -> score
    scores = {}
    total_pairs = len(old_answer_sets) * len(chunk_sentences_list)
    with tqdm(total=total_pairs, desc=f"  {dir_path.name}", unit="pair", leave=False) as pbar:
        for akey, answer_set in old_answer_sets.items():
            for cidx, chunk_sents in enumerate(chunk_sentences_list):
                score = compute_match_score(chunk_sents, answer_set)
                scores[(akey, cidx)] = score
                pbar.set_postfix(key=akey, chunk=cidx, score=f"{score:.3f}")
                pbar.update(1)

    # For each answer set, find best matching chunk (highest score)
    # A single chunk can be matched to multiple answer keys
    assignments = {}  # answer_key -> chunk_idx

    for akey in old_answer_sets:
        best_cidx = max(range(len(chunk_sentences_list)), key=lambda c: scores[(akey, c)])
        best_score = scores[(akey, best_cidx)]
        if best_score >= 0.3:
            assignments[akey] = best_cidx

    # Report unmatched
    for akey in old_answer_sets:
        if akey not in assignments:
            msg = f"{dir_path.name}: key '{akey}' unmatched"
            warnings.append(msg)
            print(f"  WARNING: {msg}")

    for akey, cidx in sorted(assignments.items(), key=lambda x: (0, int(x[0])) if x[0].lstrip("-").isdigit() else (1, x[0])):
        matched_score = scores[(akey, cidx)]
        # Find max score across all chunks for this key
        max_score = max(scores[(akey, c)] for c in range(len(chunk_sentences_list)))
        rep = chunks[cidx]["representative"][:60]
        print(f"  key={akey} -> chunk[{cidx}] (score={matched_score:.3f}, max={max_score:.3f}) \"{rep}\"")

    # Load current inform.json and replace answers
    with open(inform_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    intent_num = data.get("intent_num", {})
    replaced = 0

    for akey, cidx in assignments.items():
        if akey not in intent_num:
            # The key exists in old but not in new — find matching keys
            # Keys in new inform.json might differ; skip if not found
            warnings.append(f"{dir_path.name}: key '{akey}' not in new inform.json")
            continue

        new_answers = list(chunk_sentences_list[cidx])
        intent_num[akey]["answers"] = new_answers
        replaced += 1

    # Write back
    with open(inform_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    print(f"  Replaced {replaced}/{len(old_answer_sets)} answer sets")
    return warnings


def main():
    parser = argparse.ArgumentParser(description="Match and replace answers using difflib similarity")
    parser.add_argument("--dry-run", action="store_true", help="Show matching results without modifying files")
    parser.add_argument("--dirs", nargs="*", help="Specific directory names to process")
    args = parser.parse_args()

    # Collect intent directories
    if args.dirs:
        dirs = [BASE_DIR / d for d in args.dirs]
    else:
        dirs = sorted(
            [d for d in BASE_DIR.iterdir() if d.is_dir() and re.match(r"^\d+_", d.name)],
            key=lambda d: d.name,
        )

    all_warnings = []
    for dir_path in tqdm(dirs[61:], desc="Directories", unit="dir"):

        tqdm.write(f"Processing {dir_path.name}...")
        warnings = process_directory(dir_path, args.dry_run)
        all_warnings.extend(warnings)

    # Write warnings
    if all_warnings:
        warning_path = BASE_DIR / "warning.txt"
        with open(warning_path, "w", encoding="utf-8") as f:
            f.write("\n".join(all_warnings) + "\n")
        print(f"\n{len(all_warnings)} warnings written to {warning_path}")
    else:
        print("\nNo warnings — all answer sets matched.")


if __name__ == "__main__":
    main()
