"""
Step 1-3: Parse answers.txt, load inform.json, generate batch JSONL, submit batch.

Usage:
    # Generate JSONL only (dry-run)
    python replace_answers.py --dry-run

    # Generate JSONL and submit batch
    python replace_answers.py
"""

import json
import os
import re
import sys
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).parent


def parse_answers_txt(filepath: str) -> list[dict]:
    """Parse answers.txt into chunks.

    Each chunk = {
        "representative": "English representative answer from 🟡 line",
        "similar": ["similar1", "similar2", ...]
    }
    """
    with open(filepath, "r", encoding="utf-8") as f:
        lines = f.readlines()

    chunks = []
    current_chunk = None
    # Track if we just saw the 🟡 line (next blank line is a separator, not end of chunk)
    after_yellow = False

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("🟡"):
            # Save previous chunk if exists
            if current_chunk is not None:
                chunks.append(current_chunk)

            # Extract English representative answer
            # Format: "🟡 User: <English answer>. (<Korean>) 유사 답변"
            # or multi-line where Korean part is on next line
            match = re.search(r"🟡\s*User:\s*(.+)", stripped)
            if match:
                raw = match.group(1).strip()
                # Remove trailing Korean description: (한국어...) 유사 답변
                # Find the last occurrence of parenthesized Korean text
                raw = re.sub(r"\s*\(.*?\)\s*유사\s*답변\s*$", "", raw)
                # Also handle case where 유사 답변 appears without parentheses
                raw = re.sub(r"\s*유사\s*답변\s*$", "", raw)
                representative = raw.strip()
            else:
                representative = stripped

            current_chunk = {
                "representative": representative,
                "similar": [],
            }
            after_yellow = True
            continue

        # Skip blank line right after 🟡 line
        if after_yellow and stripped == "":
            after_yellow = False
            continue

        after_yellow = False

        if current_chunk is None:
            # Before first 🟡 — skip turn headers like "첫 번째 턴 유사 답변" and placeholder lines
            continue

        # If we hit a turn header (Korean text without 🟡), end current chunk
        if stripped == "":
            # Blank line might signal end of chunk before a turn header
            continue

        # Check if this is a turn header or placeholder (non-English line without 🟡)
        # Turn headers are Korean-only lines like "두 번째 턴 유사 답변"
        # Placeholder lines are like "ans1-1", "ans2-2"
        if re.match(r"^ans\d+-\d+$", stripped):
            # Placeholder line — save current chunk and reset
            if current_chunk is not None and (current_chunk["representative"] or current_chunk["similar"]):
                chunks.append(current_chunk)
                current_chunk = None
            continue

        # Check if it's a Korean turn header (contains Korean chars and no English sentence structure)
        if re.match(r"^[가-힣\s]+$", stripped):
            # Korean-only line — turn header, save current chunk and reset
            if current_chunk is not None and (current_chunk["representative"] or current_chunk["similar"]):
                chunks.append(current_chunk)
                current_chunk = None
            continue

        # It's a similar answer line
        current_chunk["similar"].append(stripped)

    # Don't forget the last chunk
    if current_chunk is not None and (current_chunk["representative"] or current_chunk["similar"]):
        chunks.append(current_chunk)

    return chunks


def is_special_answers(answers: list) -> bool:
    """Check if answers is a special case that should be skipped."""
    if not answers:
        return True
    if answers == ["start"]:
        return True
    if answers == ["END"]:
        return True
    if all(a == "END" for a in answers):
        return True
    return False


def load_intent_answers(filepath: str) -> dict:
    """Load inform.json and extract intent_num answers, filtering special cases."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)

    intent_num = data.get("intent_num", {})
    result = {}
    for key, value in intent_num.items():
        answers = value.get("answers", [])
        if not is_special_answers(answers):
            result[key] = answers

    return result


def build_prompt(answers_list: list[str], chunk: dict) -> str:
    """Build the comparison prompt."""
    chunk_list = [chunk["representative"]] + chunk["similar"]

    group_a = "\n".join(f"- {a}" for a in answers_list)
    group_b = "\n".join(f"- {b}" for b in chunk_list)

    return (
        "You are comparing two groups of English sentences to determine if they are the same set of similar answers.\n\n"
        f"Group A (from inform.json):\n{group_a}\n\n"
        f"Group B (from answers.txt):\n{group_b}\n\n"
        "Are these two groups expressing the same set of similar responses? Answer only YES or NO."
    )


def generate_batch_jsonl(output_path: str, dirs: list[Path] | None = None) -> int:
    """Generate batch_input.jsonl for all directories. Returns number of comparisons."""
    if dirs is None:
        dirs = sorted(
            [d for d in BASE_DIR.iterdir() if d.is_dir() and re.match(r"^\d+_", d.name)],
            key=lambda d: d.name,
        )

    count = 0
    with open(output_path, "w", encoding="utf-8") as f:
        for dir_path in dirs:
            inform_path = dir_path / "inform.json"
            answers_path = dir_path / "answers.txt"

            if not inform_path.exists() or not answers_path.exists():
                print(f"Skipping {dir_path.name}: missing files")
                continue

            intent_answers = load_intent_answers(str(inform_path))
            chunks = parse_answers_txt(str(answers_path))

            if not chunks:
                print(f"Warning: No chunks found in {dir_path.name}/answers.txt")
                continue

            for intent_key, answers in intent_answers.items():
                for chunk_idx, chunk in enumerate(chunks):
                    custom_id = f"{dir_path.name}__{intent_key}__{chunk_idx}"
                    prompt = build_prompt(answers, chunk)

                    request = {
                        "custom_id": custom_id,
                        "method": "POST",
                        "url": "/v1/chat/completions",
                        "body": {
                            "model": "gpt-4.1-nano",
                            "messages": [
                                {"role": "user", "content": prompt}
                            ],
                            "max_tokens": 5,
                        },
                    }
                    f.write(json.dumps(request, ensure_ascii=False) + "\n")
                    count += 1

    return count


def submit_batch(jsonl_path: str) -> str:
    """Upload JSONL and submit batch job. Returns batch_id."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    # Upload file
    with open(jsonl_path, "rb") as f:
        file_obj = client.files.create(file=f, purpose="batch")

    print(f"Uploaded file: {file_obj.id}")

    # Create batch
    batch = client.batches.create(
        input_file_id=file_obj.id,
        endpoint="/v1/chat/completions",
        completion_window="24h",
    )

    print(f"Batch created: {batch.id}")
    print(f"Status: {batch.status}")

    return batch.id


def main():
    parser = argparse.ArgumentParser(description="Generate and submit OpenAI batch for answer matching")
    parser.add_argument("--dry-run", action="store_true", help="Only generate JSONL, do not submit batch")
    parser.add_argument("--dirs", nargs="*", help="Specific directory names to process (e.g., 01_cafe_phone_call)")
    args = parser.parse_args()

    jsonl_path = str(BASE_DIR / "batch_input.jsonl")

    # Filter directories if specified
    dirs = None
    if args.dirs:
        dirs = [BASE_DIR / d for d in args.dirs]
        for d in dirs:
            if not d.exists():
                print(f"Error: Directory {d} does not exist")
                sys.exit(1)

    count = generate_batch_jsonl(jsonl_path, dirs)
    print(f"Generated {count} comparisons in {jsonl_path}")

    if args.dry_run:
        print("Dry run complete. Review batch_input.jsonl before submitting.")
        return

    batch_id = submit_batch(jsonl_path)
    print(f"\nBatch ID: {batch_id}")
    print("Use this ID with apply_batch_results.py once the batch completes.")


if __name__ == "__main__":
    main()
