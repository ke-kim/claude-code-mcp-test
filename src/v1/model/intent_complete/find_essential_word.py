import json
import os
from pathlib import Path


def find_answers_missing_essential_word(base_dir: str):
    """
    essential_word가 비어있지 않은데,
    answers 문자열 중 해당 essential_word를 포함하지 않는 항목을 찾는다.
    """
    base_path = Path(base_dir)
    results = []

    for inform_path in sorted(base_path.glob("*/inform.json")):
        parent_dir = inform_path.parent.name

        with open(inform_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        intent_num = data.get("intent_num", {})
        found_entries = []

        for q_idx, entry in intent_num.items():
            essential_words = [w for w in entry.get("essential_word", []) if w != ""]
            if not essential_words:
                continue

            answers = entry.get("answers", [])
            for ew in essential_words:
                missing = [ans for ans in answers if ew not in ans]
                if missing:
                    found_entries.append({
                        "question_index": q_idx,
                        "essential_word": ew,
                        "missing_answers": missing,
                    })

        if found_entries:
            results.append({
                "parent_dir": parent_dir,
                "entries": found_entries,
            })

    return results


if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    results = find_answers_missing_essential_word(base_dir)

    if not results:
        print("essential_word가 포함되지 않은 answer가 없습니다.")
    else:
        total_cases = sum(len(r["entries"]) for r in results)
        print(f"총 {len(results)}개 디렉토리, {total_cases}개 항목에서 누락 발견\n")
        for r in results:
            print(f"[디렉토리] {r['parent_dir']}")
            for entry in r["entries"]:
                print(f"  intent_num index : {entry['question_index']}")
                print(f"  essential_word   : {entry['essential_word']}")
                print(f"  누락된 answers ({len(entry['missing_answers'])}개):")
                for ans in entry["missing_answers"]:
                    print(f"    - {ans}")
            print()
