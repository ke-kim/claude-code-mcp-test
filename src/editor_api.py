import json
import os
import re
import shutil
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# .env 로드 (OPENAI_API_KEY 등)
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

BASE_DIR = Path(__file__).parent
INTENT_BASE = BASE_DIR / "v1" / "model" / "intent_complete"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Chatbot Editor API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _num_key(name):
    m = re.match(r'^(\d+)', name)
    return int(m.group(1)) if m else float('inf')


def _migrate_if_needed(project_dir: Path):
    """Copy legacy inform.json → original/inform.json on first access."""
    legacy = project_dir / "inform.json"
    original = project_dir / "original" / "inform.json"
    if not original.exists() and legacy.exists():
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy, original)


@app.get("/api/projects")
def list_projects():
    def _has_data(d: Path) -> bool:
        return (
            (d / "inform.json").exists()
            or (d / "original" / "inform.json").exists()
            or (d / "saved" / "inform.json").exists()
        )
    projects = sorted(
        (d.name for d in INTENT_BASE.iterdir() if d.is_dir() and _has_data(d)),
        key=_num_key,
    )
    return {"projects": projects}


@app.get("/api/projects/{name}")
def get_project(name: str):
    project_dir = INTENT_BASE / name
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Project not found")
    _migrate_if_needed(project_dir)
    for path in [
        project_dir / "saved" / "inform.json",
        project_dir / "original" / "inform.json",
        project_dir / "inform.json",
    ]:
        if path.exists():
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    raise HTTPException(status_code=404, detail="Project data not found")


@app.get("/api/projects/{name}/original")
def get_project_original(name: str):
    project_dir = INTENT_BASE / name
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Project not found")
    _migrate_if_needed(project_dir)
    original = project_dir / "original" / "inform.json"
    if not original.exists():
        raise HTTPException(status_code=404, detail="Original not found")
    with open(original, encoding="utf-8") as f:
        return json.load(f)


@app.post("/api/projects/{name}/save")
async def save_project(name: str, request_body: dict):
    project_dir = INTENT_BASE / name
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Project not found")
    _migrate_if_needed(project_dir)
    saved_dir = project_dir / "saved"
    saved_dir.mkdir(parents=True, exist_ok=True)
    with open(saved_dir / "inform.json", "w", encoding="utf-8") as f:
        json.dump(request_body, f, ensure_ascii=False, indent=4)
    return {"message": "saved", "filename": "saved/inform.json"}


@app.post("/api/chat")
async def chat(body: dict):
    data = body.get("data")
    if not data:
        raise HTTPException(status_code=400, detail="data field required")

    question       = body.get("question", "")
    student_answer = body.get("student_answer", "").strip()
    question_index = body.get("question_index", "-1")
    attempt_count  = body.get("attempt_count", 0)

    question_info = data.get("question_info", {})
    intent_num    = data.get("intent_num", {})

    # 종료
    if question_index == "-2":
        return _chat_resp(question_index="-2", next_question_index="-2",
                          is_good_answer=True, next_question="END", is_last=True)

    # START
    if question.lower() == "start":
        start_intent = next(
            (i for i in intent_num.values() if i.get("question_index") == "-1"), None
        )
        if not start_intent:
            return _chat_resp(is_last=True, next_question="시나리오 데이터가 없습니다.")
        next_idx  = list((start_intent.get("next_question") or {}).keys() or ["-2"])[0]
        next_info = question_info.get(next_idx, {})
        return _chat_resp(question_index=next_idx, next_question_index=next_idx,
                          is_good_answer=True, is_start=True,
                          next_question=next_info.get("question", ""),
                          is_mission=next_info.get("is_mission", False),
                          is_last=(next_idx == "-2"))

    # 빈 입력
    if not student_answer:
        return _chat_resp(question_index=question_index, next_question_index=question_index,
                          feedback_message="답변을 입력해 주세요.", next_question=question)

    # 현재 question_index의 intent 목록
    candidates = [i for i in intent_num.values() if i.get("question_index") == question_index]

    # LLM으로 정답 판별
    matched_idx = await _llm_match_answer(candidates, student_answer)

    if matched_idx is not None:
        matched = candidates[matched_idx]
        nq    = (matched.get("next_question") or {})
        ni    = list(nq.keys())[0] if nq else "-2"
        ninfo = question_info.get(ni, {})
        return _chat_resp(question_index=question_index, next_question_index=ni,
                          is_good_answer=True,
                          next_question=ninfo.get("question", ""),
                          is_mission=ninfo.get("is_mission", False),
                          is_last=_is_chatbot_end_node(intent_num, ni))

    # 오답 — 정답 공개 없이 재시도 유도
    new_attempt = attempt_count + 1
    retry_msgs = [
        "다시 한번 생각해 보세요.",
        "조금 더 생각해볼까요?",
        "천천히 다시 시도해 보세요.",
    ]
    return _chat_resp(
        question_index=question_index, next_question_index=question_index,
        feedback_message=retry_msgs[min(new_attempt - 1, len(retry_msgs) - 1)],
        next_question=question, attempt_count=new_attempt
    )


def _format_answer_groups(candidates: list) -> str:
    lines = []
    for i, intent in enumerate(candidates, 1):
        lines.append(f"Group {i}:")
        for ans in intent.get("answers", [])[:5]:
            if ans and ans != "END":
                lines.append(f"- {ans}")
    return "\n".join(lines)


def _has_essential_categories(candidates: list) -> bool:
    for intent in candidates:
        for w in intent.get("essential_word", []):
            if w and re.search(r'\[.+?\]', w):
                return True
    return False


def _get_essential_categories(candidates: list) -> str:
    cats = []
    for intent in candidates:
        for w in intent.get("essential_word", []):
            if w:
                cats.append(w)
    return ", ".join(cats)


def _clean_json(text: str) -> str:
    text = re.sub(r'```json\s*', '', text)
    text = re.sub(r'```\s*', '', text)
    return text.strip()


async def _llm_match_answer(candidates: list, student_answer: str) -> Optional[int]:
    """LLM으로 학생 답변이 정답 그룹 중 하나와 의미적으로 일치하는지 판별.
    Returns: 매칭된 candidate의 0-based 인덱스, 없으면 None
    """
    if not candidates:
        return None

    answer_groups = _format_answer_groups(candidates)
    use_categories = _has_essential_categories(candidates)

    if use_categories:
        essential = _get_essential_categories(candidates)
        prompt = (
            f"You are an English evaluator. Compare the student's answer with multiple answer groups.\n\n"
            f"Student's Answer: {student_answer}\n\n"
            f"Answer Groups:\n{answer_groups}\n\n"
            f"Essential Word Categories: {essential}\n\n"
            "Task:\n"
            "1. Find which answer group is most similar to the student's answer in MEANING.\n"
            "   - Accept synonyms and paraphrases\n"
            "   - Focus on semantic similarity, not exact wording\n"
            "2. Handle placeholder categories [...]:\n"
            "   - Check if student used words that correspond to those categories\n"
            "3. Check grammar quality:\n"
            "   - PASS (true): Perfect grammar OR minor errors only (articles a/the, punctuation)\n"
            "   - FAIL (false): Major errors (wrong tense, missing verbs, wrong word order)\n\n"
            'Output strictly in JSON format:\n'
            '{"matched_group": "group_1" or "group_2" or ... or "none", "grammar_acceptable": true/false}'
        )
    else:
        prompt = (
            f"You are an English evaluator. Compare the student's answer with multiple answer groups.\n\n"
            f"Student's Answer: {student_answer}\n\n"
            f"Answer Groups:\n{answer_groups}\n\n"
            "Task:\n"
            "1. Find which answer group is most similar to the student's answer in MEANING.\n"
            "   - Accept synonyms and paraphrases\n"
            "   - Focus on semantic similarity, not exact wording\n"
            "2. Check grammar quality:\n"
            "   - PASS (true): Perfect grammar OR minor errors only (articles a/the, punctuation)\n"
            "   - FAIL (false): Major errors (wrong tense, missing verbs, wrong word order)\n\n"
            'Output strictly in JSON format:\n'
            '{"matched_group": "group_1" or "group_2" or ... or "none", "grammar_acceptable": true/false}'
        )

    try:
        import openai as _openai
        client = _openai.AsyncAzureOpenAI(
            api_key=os.environ.get("AZURE_OPENAI_API_KEY"),
            api_version="2024-12-01-preview",
            azure_endpoint=os.environ.get("AZURE_OPENAI_ENDPOINT", ""),
        )
        response = await client.chat.completions.create(
            model="gpt-4o_siwonschool_chat",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=100,
        )
        result_text = response.choices[0].message.content or ""
    except Exception:
        # Azure 실패 시 OpenAI fallback
        try:
            import openai as _openai
            client = _openai.AsyncOpenAI(
                api_key=os.environ.get("OPENAI_API_KEY"),
            )
            response = await client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=100,
            )
            result_text = response.choices[0].message.content or ""
        except Exception:
            return None

    try:
        parsed = json.loads(_clean_json(result_text))
        matched_group = parsed.get("matched_group", "none")
        grammar_ok = parsed.get("grammar_acceptable", True)
        if matched_group == "none" or not grammar_ok:
            return None
        # "group_1" → 0, "group_2" → 1, ...
        group_idx = int(matched_group.split("_")[1]) - 1
        if 0 <= group_idx < len(candidates):
            return group_idx
        return None
    except Exception:
        return None


def _is_chatbot_end_node(intent_num: dict, ni: str) -> bool:
    """다음 노드가 챗봇 단독 발화(학생 입력 불필요) 종료 노드인지 확인"""
    if ni == "-2":
        return True
    ni_candidates = [i for i in intent_num.values() if i.get("question_index") == ni]
    if not ni_candidates:
        return False
    for intent in ni_candidates:
        answers = intent.get("answers", [])
        if any(a and a != "END" for a in answers):
            return False
    return True


def _chat_resp(**kwargs) -> dict:
    defaults = dict(question_index="-1", next_question_index="-1",
                    is_good_answer=False, next_question="", feedback_message=None,
                    is_mission=False, is_start=False, is_last=False, attempt_count=0)
    defaults.update(kwargs)
    return defaults


app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
