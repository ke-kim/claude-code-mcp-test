import os
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

results = []

for dir_name in sorted(os.listdir(BASE_DIR)):
    dir_path = os.path.join(BASE_DIR, dir_name)
    if not os.path.isdir(dir_path):
        continue

    has_mission_1 = False
    has_mission_2 = False

    for file_name in os.listdir(dir_path):
        if not file_name.endswith(".json"):
            continue
        file_path = os.path.join(dir_path, file_name)
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            if "  →" in content:
                has_mission_1 = True
        except Exception:
            continue

    if has_mission_1:
        results.append(dir_name)

print(f"'미션 1'만 있고 '미션 2'는 없는 디렉토리 ({len(results)}개):")
for name in results:
    print(f"  {name}")
