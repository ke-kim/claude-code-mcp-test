"""
유틸리티 함수 모음
"""
import json
import os
import re

from src.v1.logger import debug


def _load_json_file(path):
    """JSON 파일을 딕셔너리로 로드"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    try:
        data = {
            int(key) if key not in ["-1", "-2"] else key: value 
            for key, value in data.items()
        }
    except:
        pass
    
    return data


def _load_all_topics():
    """모든 토픽의 inform.json 파일을 로드"""
    intent_dir = "src/v1/model/intent"
    topic_dict = {}
    
    if not os.path.exists(intent_dir):
        return topic_dict
    
    for folder in os.listdir(intent_dir):
        folder_path = os.path.join(intent_dir, folder)
        inform_path = os.path.join(folder_path, "inform.json")
        
        if os.path.isdir(folder_path) and os.path.exists(inform_path):
            topic_dict[folder] = _load_json_file(inform_path)
    
    return topic_dict


MODEL_DICT = _load_all_topics()
MODEL_LIST = list(MODEL_DICT.keys())
RESPONSE_ANSWERS = _load_json_file("src/v1/model/default/response_script.json")
REPEAT_ANSWERS = RESPONSE_ANSWERS.get("repeat_answers", {})
BAD_WORDS = _load_json_file("src/v1/model/default/bad_words.json").get("bad_words", [])


def is_contain_bad_words(student_answer):
    """답변에 욕설이 포함되어 있는지 확인"""
    student_words = set(student_answer.split())
    bad_words_set = set(BAD_WORDS)
    return bool(student_words & bad_words_set)


def parse_mission_info(mission_text):
    """
    mission 필드에서 mission_description과 required_grammar 추출
    
    예시:
    "미션 1\n현재 카페에서 무엇을 하고 있는지 말해보세요.\n• 필수 사용 문법\n  - 현재진행형(be+ing)\n  - 전치사(at+장소), 전치사(with+사람)"
    
    Returns:
        {
            "mission_description": "현재 카페에서 무엇을 하고 있는지 말해보세요.",
            "required_grammar": ["be+ing", "at+장소", "with+사람"]
        }
    """
    if not mission_text:
        return {"mission_description": "", "required_grammar": []}
    
    lines = mission_text.strip().split("\n")
    
    # 미션 설명 추출 (첫 번째 줄에 "미션 N" 제거하고 두 번째 줄이 설명)
    mission_description = ""
    for line in lines:
        if line.strip() and not line.startswith("미션") and not line.startswith("•") and not line.strip().startswith("-"):
            mission_description = line.strip()
            break
    
    # 필수 문법 추출
    required_grammar = []
    in_grammar_section = False
    
    for line in lines:
        if "필수 사용 문법" in line:
            in_grammar_section = True
            continue
        
        if in_grammar_section and line.strip().startswith("-"):
            # "- 현재진행형(be+ing)" 에서 "be+ing" 추출
            match = re.search(r'\(([^)]+)\)', line)
            if match:
                required_grammar.append(match.group(1))
    
    return {
        "mission_description": mission_description,
        "required_grammar": required_grammar
    }
