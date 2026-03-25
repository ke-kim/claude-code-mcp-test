"""
API 라우터
"""

import re
import json
from pathlib import Path
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException, Form

from src.v1.chatbot import main
from src.v1.schemas import ChatAIDTResponse


router_v1 = APIRouter(prefix="/v1/sw-chat", tags=["sw-chat"])


POSSIBLE_PATHS = [
    Path("src/v1/model/intent"),
    Path("/data/edutem/ELA/ai-chatbot_SW/src/v1/model/intent"),
    Path(__file__).parent / "model" / "intent",
]


def natural_sort_key(text):
    """자연스러운 정렬 키"""
    parts = re.split(r"(\d+)", text)
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def get_intent_path() -> Optional[Path]:
    """존재하는 intent 경로 반환"""
    return next((p for p in POSSIBLE_PATHS if p.exists()), None)


def find_model_file(model_name: str) -> Path:
    """모델 파일 찾기"""
    for base_path in POSSIBLE_PATHS:
        if not base_path.exists():
            continue

        temp_dir = base_path / model_name
        if temp_dir.is_dir():
            json_files = list(temp_dir.glob("*.json"))
            if json_files:
                return json_files[0]

        temp_file = base_path / f"{model_name}.json"
        if temp_file.exists():
            return temp_file

    raise HTTPException(status_code=404, detail=f"Model '{model_name}' not found")


def load_model_json(model_name: str) -> dict:
    """모델 JSON 로드"""
    model_file = find_model_file(model_name)
    try:
        with open(model_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail=f"Invalid JSON: '{model_name}'")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router_v1.post("/rule", response_model=ChatAIDTResponse, summary="챗봇 대화")
async def chat(
    model: str = Form(..., description="모델 이름"),
    question: str = Form(..., description="현재 질문"),
    question_index: str = Form(..., description="질문 인덱스"),
    student_answer: str = Form(..., description="학생 답변"),
    attempt_count: int = Form(0, description="시도 횟수"),
):
    """학생 답변 처리"""
    result = await main(model, question, student_answer, question_index, attempt_count)

    model_short = model.split("_")[0] if "_" in model else model
    answer_short = (
        (student_answer[:50] + "...") if len(student_answer) > 50 else student_answer
    )
    correct = result.get("correct_answer") or ""

    print(
        f"[CHAT] model={model_short} | "
        f"is_good={result.get('is_good_answer')} | "
        f'answer="{answer_short}" | '
        f"q_idx={result.get('question_index')} | "
        f"next={result.get('next_question_index')} | "
        f"mission={result.get('is_mission')} | "
        f"attempt={result.get('attempt_count')} | "
        f'correct="{correct}"'
    )

    return result


@router_v1.get("/models", summary="모델 리스트")
async def get_model_list():
    """사용 가능한 모델 리스트"""
    try:
        intent_path = get_intent_path()
        if not intent_path:
            return {"error": "Intent directory not found", "models": []}

        models = []
        for item in intent_path.iterdir():
            if item.is_dir() and list(item.glob("*.json")):
                models.append(item.name)
            elif item.is_file() and item.suffix in [".json", ""]:
                models.append(item.stem if item.suffix else item.name)

        models.sort(key=natural_sort_key)
        return {"models": models}
    except Exception as e:
        return {"error": str(e), "models": []}


@router_v1.get("/models/{model_name}", summary="시작 질문")
async def get_model_content(model_name: str):
    """intent_num[0] 반환"""
    content = load_model_json(model_name)

    if "intent_num" not in content or "0" not in content["intent_num"]:
        raise HTTPException(status_code=500, detail="Missing intent_num[0]")

    return {"model_name": model_name, "start_question": content["intent_num"]["0"]}


@router_v1.get("/models/{model_name}/title", summary="타이틀")
async def get_model_title(model_name: str) -> str:
    """타이틀 반환"""
    content = load_model_json(model_name)

    if "question_info" not in content or "-1" not in content["question_info"]:
        raise HTTPException(status_code=500, detail="Missing question_info[-1]")

    return content["question_info"]["-1"].get("title", "")


@router_v1.get("/models/{model_name}/situation", summary="상황 설명")
async def get_model_situation(model_name: str) -> str:
    """상황 설명 반환"""
    content = load_model_json(model_name)

    if "question_info" not in content or "-1" not in content["question_info"]:
        raise HTTPException(status_code=500, detail="Missing question_info[-1]")

    return content["question_info"]["-1"].get("situation", "")


@router_v1.get("/models/{model_name}/missions", summary="미션 리스트")
async def get_model_missions(model_name: str) -> Dict[str, str]:
    """미션 내용 중복 제거하여 반환"""
    content = load_model_json(model_name)

    if "question_info" not in content:
        raise HTTPException(status_code=500, detail="Missing question_info")

    missions = []
    for idx, data in sorted(
        content["question_info"].items(), key=lambda x: natural_sort_key(x[0])
    ):
        if data.get("is_mission") and data.get("mission"):
            mission_text = data["mission"]
            if mission_text not in missions:
                missions.append(mission_text)

    return {str(i): mission for i, mission in enumerate(missions)}


@router_v1.get("/models/{model_name}/guide/{question_index}", summary="질문 가이드")
async def get_question_guide(
    model_name: str, question_index: str
) -> Dict[str, Optional[str]]:
    """특정 질문의 가이드 정보"""
    content = load_model_json(model_name)

    if "question_info" not in content:
        raise HTTPException(status_code=500, detail="Missing question_info")

    if question_index not in content["question_info"]:
        raise HTTPException(
            status_code=404, detail=f"Question '{question_index}' not found"
        )

    guide = content["question_info"][question_index].get("guide", None)
    return {"guide": guide}
