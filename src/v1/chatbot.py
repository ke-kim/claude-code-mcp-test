"""
채팅봇 메인 모듈 - LLM 기반 평가 시스템
"""

import random
from typing import Dict, Optional, List

from src.v1.logger import log_chat, debug
from src.v1.chat_utils.llm_chain import evaluate_answer
from src.v1.chat_utils.utils import (
    MODEL_DICT,
    RESPONSE_ANSWERS,
    is_contain_bad_words,
)


async def main(
    model: str,
    question: str,
    student_answer: str,
    question_index: str,
    attempt_count: int = 0,
) -> Dict:
    """학생 답변 평가 및 다음 질문 결정 (LLM 기반)"""

    # 종료 처리
    if question_index == "-2":
        result = _build_response(
            question_index="-2",
            next_question_index="-2",
            is_last=True,
            is_good_answer=True,
            next_question="END",
        )
        log_chat(model, question_index, True, is_last=True)
        return result

    # 특수 케이스 처리 (무음, START)
    special = _handle_special_cases(model, question, student_answer.lower())
    if special:
        log_chat(
            model,
            question_index,
            special.get("is_good_answer", False),
            is_start=special.get("is_start", False),
        )
        return special

    # LLM 기반 답변 처리
    result = await _process_answer_with_llm(
        model,
        question,
        question_index,
        student_answer,
        attempt_count,
    )

    log_chat(
        model,
        question_index,
        result["is_good_answer"],
        next_q_idx=result["next_question_index"],
        attempt=result["attempt_count"],
        mission_result=result.get("mission_result"),
    )

    return result


def _handle_special_cases(model: str, question: str, answer: str) -> Optional[Dict]:
    """무음, START 처리"""
    if answer.strip() == "":
        return _build_response(
            question_index="-1",
            next_question_index="-1",
            feedback_message=_get_random_message("repeat_answers"),
            next_question="",
        )

    if question.lower() == "start":
        next_questions = MODEL_DICT[model]["intent_num"]["-1"]["next_question"]
        next_idx = (
            random.choice(list(next_questions.keys()))
            if len(next_questions) >= 2
            else list(next_questions.keys())[0]
        )
        next_info = MODEL_DICT[model]["question_info"][next_idx]

        return _build_response(
            question_index=next_idx,
            next_question_index=next_idx,
            is_good_answer=True,
            is_start=True,
            next_question=next_info["question"],
            is_mission=next_info["is_mission"],
        )

    return None


async def _process_answer_with_llm(
    model: str,
    question: str,
    question_index: str,
    student_answer: str,
    attempt_count: int,
) -> Dict:
    """LLM 기반 답변 평가"""
    debug(f"\n{'='*60}")
    debug(f"[평가 시작] model={model}, q_idx={question_index}")
    debug(f"[학생 답변] {student_answer}")
    
    # 현재 질문 정보
    current_info = MODEL_DICT[model]["question_info"].get(question_index, {})
    current_is_mission = current_info.get("is_mission", False)
    mission_text = current_info.get("mission", None)
    
    debug(f"[미션 여부] {current_is_mission}")
    if mission_text:
        debug(f"[미션 텍스트] {mission_text}")

    # 현재 intent 찾기 (END 처리)
    current_intent = _find_intent(model, question, question_index)
    if current_intent:
        answers = current_intent.get("answers", [])
        next_questions = current_intent.get("next_question", {})
        if "-2" in next_questions and (
            not answers or (len(answers) == 1 and answers[0] == "END")
        ):
            debug("[종료 조건] 답변 없이 다음이 -2")
            next_idx, next_text = _get_next_question(model, question_index)
            return _build_correct_response(
                model,
                current_intent["num"],
                question_index,
                current_is_mission,
                next_idx,
                next_text,
                student_answer,
                question,
            )

    # 욕설 체크
    if is_contain_bad_words(student_answer):
        debug("[욕설 감지] 오답 처리")
        next_idx, next_text = _get_next_question(model, question_index)
        return _build_incorrect_response(
            model,
            question_index,
            current_is_mission,
            next_idx,
            next_text,
            student_answer,
            "-1",
            attempt_count,
        )

    # Intent 후보 수집 (question_index 기준)
    intent_candidates = _get_intent_candidates_with_answers(model, question_index)
    
    debug(f"[Intent 후보 수] {len(intent_candidates)}")
    for candidate in intent_candidates:
        debug(f"  - Intent {candidate['num']}: {len(candidate['answers'])}개 답변")
    
    if not intent_candidates:
        debug("[경고] Intent 후보 없음 - 오답 처리")
        next_idx, next_text = _get_next_question(model, question_index)
        return _build_incorrect_response(
            model,
            question_index,
            current_is_mission,
            next_idx,
            next_text,
            student_answer,
            "-1",
            attempt_count,
        )
    
    # Essential words 추출 (첫 번째 intent 기준)
    essential_words = intent_candidates[0].get("essential_word", [])
    debug(f"[Essential Words] {essential_words}")

    # LLM 평가 수행
    debug("[LLM 평가 시작]")
    evaluation = await evaluate_answer(
        student_answer=student_answer,
        guide=current_info.get("guide", ""),  # 호환성 유지
        intent_candidates=intent_candidates,
        is_mission=current_is_mission,
        mission_text=mission_text,
        essential_words=essential_words,
    )
    
    debug(f"[LLM 평가 결과] {evaluation}")

    is_correct = evaluation.get("is_correct", False)
    matched_intent_num = evaluation.get("matched_intent_num", None)
    grammar_feedback = evaluation.get("grammar_feedback", "")
    mission_pass = evaluation.get("mission_pass", None)

    # 다음 질문 결정
    if matched_intent_num and matched_intent_num != "-1":
        next_idx, next_text = _get_next_from_intent(model, matched_intent_num, question_index)
    else:
        next_idx, next_text = _get_next_question(model, question_index)

    # 정답 처리
    if is_correct:
        debug("[최종 판정] 정답")
        return _build_correct_response(
            model,
            matched_intent_num or "-1",
            question_index,
            current_is_mission,
            next_idx,
            next_text,
            student_answer,
            question,
            mission_pass=mission_pass,
        )
    # 오답 처리
    else:
        debug(f"[최종 판정] 오답 (문법 피드백: {grammar_feedback})")
        return _build_incorrect_response(
            model,
            question_index,
            current_is_mission,
            next_idx,
            next_text,
            student_answer,
            matched_intent_num or "-1",
            attempt_count,
            grammar_feedback=grammar_feedback,
        )


def _find_intent(model: str, question: str, question_index: str) -> Optional[Dict]:
    """현재 질문의 intent 찾기"""
    for num, intent in MODEL_DICT[model]["intent_num"].items():
        if (
            intent.get("question") == question
            and intent.get("question_index") == question_index
        ):
            return {**intent, "num": num}
    return None


def _get_intent_candidates_with_answers(model: str, question_index: str) -> List[Dict]:
    """
    현재 question_index와 매칭되는 intent 수집 (answers 배열 포함)
    
    Returns:
        [
            {
                "num": "0",
                "answers": ["I'm reading...", "I'm working..."],
                "essential_word": ["[place]", "[time]"],
                ...
            },
            ...
        ]
    """
    candidates = []
    
    for num, intent in MODEL_DICT[model]["intent_num"].items():
        if intent.get("question_index") == question_index:
            candidates.append({
                "num": num,
                "answers": intent.get("answers", []),
                "essential_word": intent.get("essential_word", []),
                "mission_result": intent.get("mission_result"),
                "next_mission": intent.get("next_mission"),
                "cleared_mission": intent.get("cleared_mission"),
            })
    
    return candidates


def _get_next_from_intent(model: str, highest: str, question_index: str) -> tuple:
    """매칭된 intent의 다음 질문"""
    if highest != "-1" and highest in MODEL_DICT[model]["intent_num"]:
        next_q = MODEL_DICT[model]["intent_num"][highest].get("next_question", {})
        if next_q:
            idx = list(next_q.keys())[0]
            return idx, next_q[idx]
    return _get_next_question(model, question_index)


def _get_next_question(model: str, question_index: str) -> tuple:
    """현재 질문의 다음 질문 (fallback)"""
    for intent in MODEL_DICT[model]["intent_num"].values():
        if intent.get("question_index") == question_index:
            next_q = intent.get("next_question", {})
            if next_q:
                idx = list(next_q.keys())[0]
                return idx, next_q[idx]
    current = (
        MODEL_DICT[model]["question_info"].get(question_index, {}).get("question", "")
    )
    return question_index, current


def _build_correct_response(
    model: str,
    highest: str,
    q_idx: str,
    is_mission: bool,
    next_idx: str,
    next_text: str,
    answer: str,
    question: str = "",
    mission_pass: bool = None,
) -> Dict:
    """정답 응답"""
    intent = MODEL_DICT[model]["intent_num"].get(highest, {})

    return _build_response(
        question_index=q_idx,
        next_question_index=next_idx,
        is_good_answer=True,
        next_question=next_text,
        is_mission=is_mission,
        mission_result=intent.get("mission_result"),
        next_mission=intent.get("next_mission"),
        cleared_mission=intent.get("cleared_mission"),
        is_start=(q_idx == "-1"),
        is_last=_is_last(model, next_idx),
    )


def _build_incorrect_response(
    model: str,
    q_idx: str,
    is_mission: bool,
    next_idx: str,
    next_text: str,
    answer: str,
    highest: str,
    attempt_count: int,
    grammar_feedback: str = "",
) -> Dict:
    """오답 응답"""
    new_attempt = attempt_count + 1
    is_start = q_idx == "-1"
    is_last = _is_last(model, next_idx)

    intent = MODEL_DICT[model]["intent_num"].get(highest, {})

    # 3번 시도 실패 -> 정답 보여주기
    if new_attempt >= 3:
        correct = _find_correct_answer(model, q_idx, highest)
        feedback = f'정답은 "{correct}" 입니다.\n다음으로 진행할게요.'
        
        return _build_response(
            question_index=q_idx,
            next_question_index=next_idx,
            next_question=next_text,
            feedback_message=feedback,
            correct_answer=correct,
            is_mission=is_mission,
            mission_result="fail" if is_mission else None,
            next_mission=intent.get("next_mission"),
            cleared_mission=intent.get("cleared_mission"),
            is_start=is_start,
            is_last=is_last,
            attempt_count=new_attempt,
        )

    # 문법 피드백이 있으면 우선 사용
    if grammar_feedback:
        feedback = grammar_feedback
    # 욕설인 경우
    elif is_contain_bad_words(answer):
        feedback = _get_random_message("bad_answers")
    # 기본 재시도 메시지
    else:
        feedback = _get_random_message("repeat_answers")
    
    return _build_response(
        question_index=q_idx,
        next_question_index=next_idx,
        next_question=next_text,
        feedback_message=feedback,
        is_mission=is_mission,
        mission_result="fail" if is_mission else None,
        cleared_mission=None,
        is_start=is_start,
        is_last=is_last,
        attempt_count=new_attempt,
    )


def _build_response(
    question_index: str = "-1",
    next_question_index: str = "-1",
    is_good_answer: bool = False,
    next_question: str = "",
    feedback_message: str = None,
    is_mission: bool = False,
    mission_result: str = None,
    next_mission: List[str] = None,
    cleared_mission: List[str] = None,
    is_start: bool = False,
    is_last: bool = False,
    attempt_count: int = 0,
    correct_answer: str = None,
) -> Dict:
    """응답 딕셔너리 생성"""
    response = {
        "is_good_answer": is_good_answer,
        "next_question": next_question,
        "feedback_message": feedback_message,
        "question_index": question_index,
        "next_question_index": next_question_index,
        "is_mission": is_mission,
        "mission_result": mission_result,
        "next_mission": next_mission,
        "cleared_mission": cleared_mission,
        "is_start": is_start,
        "is_last": is_last,
        "attempt_count": attempt_count,
        "correct_answer": correct_answer,
    }

    return response


def _is_last(model: str, next_idx: str) -> bool:
    """마지막 질문 여부"""
    if next_idx == "-2":
        return True
    for intent in MODEL_DICT[model]["intent_num"].values():
        if intent.get("question_index") == next_idx:
            answers = intent.get("answers", [])
            return not answers or (len(answers) == 1 and answers[0] == "END")
    return False


def _find_correct_answer(model: str, q_idx: str, highest: str) -> str:
    """정답 찾기"""
    if highest != "-1" and highest in MODEL_DICT[model]["intent_num"]:
        answers = MODEL_DICT[model]["intent_num"][highest].get("answers", [])
        if answers and answers[0] != "END":
            return answers[0]

    for intent in MODEL_DICT[model]["intent_num"].values():
        if intent.get("question_index") == q_idx:
            answers = intent.get("answers", [])
            if answers and answers[0] != "END":
                return answers[0]
    return ""


def _get_random_message(category: str) -> str:
    """랜덤 메시지 선택"""
    messages = RESPONSE_ANSWERS[category]
    key = random.choice(list(messages.keys()))
    return messages[key]
