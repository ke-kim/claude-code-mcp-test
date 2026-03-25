"""
Step 4: Download batch results and update inform.json files.

Usage:
    # Download results and apply
    python apply_batch_results.py <batch_id>

    # Apply from already downloaded file
    python apply_batch_results.py --from-file batch_output.jsonl
"""

import json
import os
import re
import sys
import argparse
from pathlib import Path
from collections import defaultdict

from replace_answers import parse_answers_txt, is_special_answers

BASE_DIR = Path(__file__).parent


def download_batch_results(batch_id: str, output_path: str) -> str:
    """Download batch results to output_path."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    batch = client.batches.retrieve(batch_id)
    print(f"Batch status: {batch.status}")

    if batch.status != "completed":
        print(f"Batch is not completed yet. Status: {batch.status}")
        if batch.status == "failed":
            print(f"Error: {batch.errors}")
        sys.exit(1)

    output_file_id = batch.output_file_id
    if not output_file_id:
        print("No output file available.")
        sys.exit(1)

    content = client.files.content(output_file_id)
    with open(output_path, "wb") as f:
        f.write(content.read())

    print(f"Downloaded results to {output_path}")
    return output_path


def parse_batch_results(jsonl_path: str) -> dict:
    """Parse batch output JSONL.

    Returns: {dir_name: {intent_key: {chunk_index: "YES"/"NO"}}}
    """
    results = defaultdict(lambda: defaultdict(dict))

    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            entry = json.loads(line)
            custom_id = entry["custom_id"]

            # Parse custom_id: dir_name__intent_key__chunk_index
            parts = custom_id.split("__")
            if len(parts) != 3:
                print(f"Warning: Invalid custom_id: {custom_id}")
                continue

            dir_name, intent_key, chunk_idx = parts[0], parts[1], int(parts[2])

            # Extract response
            response = entry.get("response", {})
            if response.get("status_code") != 200:
                print(f"Warning: Non-200 response for {custom_id}: {response.get('status_code')}")
                results[dir_name][intent_key][chunk_idx] = "ERROR"
                continue

            body = response.get("body", {})
            choices = body.get("choices", [])
            if choices:
                answer = choices[0].get("message", {}).get("content", "").strip().upper()
                results[dir_name][intent_key][chunk_idx] = answer
            else:
                results[dir_name][intent_key][chunk_idx] = "ERROR"

    return dict(results)


def apply_results(results: dict):
    """Apply batch results to inform.json files."""
    updated_count = 0
    non_matched_count = 0
    multiple_matched_count = 0

    for dir_name, intent_results in sorted(results.items()):
        dir_path = BASE_DIR / dir_name
        inform_path = dir_path / "inform.json"
        answers_path = dir_path / "answers.txt"

        if not inform_path.exists() or not answers_path.exists():
            print(f"Skipping {dir_name}: missing files")
            continue

        # Load inform.json
        with open(inform_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Parse chunks
        chunks = parse_answers_txt(str(answers_path))

        intent_num = data.get("intent_num", {})
        modified = False

        for intent_key, chunk_results in intent_results.items():
            if intent_key not in intent_num:
                print(f"Warning: intent_key {intent_key} not found in {dir_name}/inform.json")
                continue

            answers = intent_num[intent_key].get("answers", [])
            if is_special_answers(answers):
                continue

            # Collect all YES matches
            yes_indices = [
                chunk_idx
                for chunk_idx, answer in sorted(chunk_results.items())
                if answer == "YES"
            ]

            if len(yes_indices) > 1:
                print(f"Warning: multiple YES for {dir_name} intent {intent_key}: chunks {yes_indices}")
                intent_num[intent_key]["answers"] = ["multiple matched"]
                multiple_matched_count += 1
                modified = True
            elif len(yes_indices) == 1 and yes_indices[0] < len(chunks):
                chunk = chunks[yes_indices[0]]
                new_answers = [chunk["representative"]] + chunk["similar"]
                intent_num[intent_key]["answers"] = new_answers
                updated_count += 1
                modified = True
            else:
                intent_num[intent_key]["answers"] = ["non matched"]
                non_matched_count += 1
                modified = True

        if modified:
            with open(inform_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)

    print(f"\nResults: {updated_count} matched, {non_matched_count} non-matched, {multiple_matched_count} multiple-matched")


def main():
    parser = argparse.ArgumentParser(description="Download and apply batch results")
    parser.add_argument("batch_id", nargs="?", help="Batch ID to download results from")
    parser.add_argument("--from-file", help="Use already downloaded JSONL file")
    args = parser.parse_args()

    output_path = str(BASE_DIR / "batch_output.jsonl")

    if args.from_file:
        output_path = args.from_file
    elif args.batch_id:
        download_batch_results(args.batch_id, output_path)
    else:
        parser.error("Provide either a batch_id or --from-file")

    results = parse_batch_results(output_path)
    print(f"Parsed results for {len(results)} directories")

    apply_results(results)


if __name__ == "__main__":
    main()
