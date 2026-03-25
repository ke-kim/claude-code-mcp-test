"""
LLM 체인 정의 - Answers 기반 Intent 매칭 + Essential Categories (조건부)
"""

import os
import json
import re
import httpx
from typing import List, Dict, Any, Optional

from langchain_openai import ChatOpenAI, AzureChatOpenAI
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough, Runnable
from langchain_core.runnables.config import RunnableConfig

from src.v1.chat_utils.prompts import (
    answer_and_grammar_check_prompt,
    answer_and_grammar_check_with_categories_prompt,
    grammar_feedback_prompt,
    mission_grammar_check_prompt,
)
from src.v1.logger import debug


class FallbackLLM(Runnable):
    """Fallback LLM (Azure → OpenAI)"""

    def __init__(
        self,
        temperature: float = 0.0,
        model_name: str = "gpt-4o",
        max_tokens: int = 300,
        not_use_azure: bool = False,
    ):
        self.temperature = temperature
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.timeout = httpx.Timeout(connect=2.0, read=5.0, write=3.0, pool=5.0)
        self.openai_model = None

        azure_api_key = os.getenv("AZURE_OPENAI_API_KEY")

        if not_use_azure or not azure_api_key:
            self.use_azure = False
            self.azure_model = None
            self._ensure_openai_model()
        else:
            try:
                self.azure_model = AzureChatOpenAI(
                    azure_deployment="gpt-4o_siwonschool_chat",
                    api_version="2024-12-01-preview",
                    temperature=float(temperature),
                    max_tokens=int(max_tokens),
                    timeout=self.timeout,
                )
                self.use_azure = True
                debug("[LLM] Azure OpenAI 초기화 성공")
            except Exception as e:
                debug(f"[LLM] Azure OpenAI 초기화 실패: {str(e)}. OpenAI API로 폴백합니다.")
                self.azure_model = None
                self.use_azure = False

    def _ensure_openai_model(self):
        """OpenAI 모델 초기화"""
        if self.openai_model is None:
            try:
                self.openai_model = ChatOpenAI(
                    model=self.model_name,
                    temperature=float(self.temperature),
                    max_tokens=int(self.max_tokens),
                    timeout=self.timeout,
                )
                debug(f"[LLM] OpenAI API 초기화 성공 (model: {self.model_name})")
            except Exception as e:
                debug(f"[LLM] OpenAI API 초기화 실패: {str(e)}")
                raise

    def invoke(self, input: Any, config: Optional[RunnableConfig] = None) -> Any:
        """동기 호출"""
        if self.use_azure:
            try:
                return self.azure_model.invoke(input, config)
            except Exception as e:
                debug(f"[LLM] Azure 모델 호출 실패: {str(e)}. OpenAI API로 폴백합니다.")

        self._ensure_openai_model()
        return self.openai_model.invoke(input, config)

    async def ainvoke(self, input: Any, config: Optional[RunnableConfig] = None) -> Any:
        """비동기 호출"""
        if self.use_azure:
            try:
                return await self.azure_model.ainvoke(input, config)
            except Exception as e:
                debug(f"[LLM] Azure 모델 비동기 호출 실패: {str(e)}. OpenAI API로 폴백합니다.")

        self._ensure_openai_model()
        return await self.openai_model.ainvoke(input, config)


# 평가용 LLM
llm_for_evaluation = FallbackLLM(
    temperature=0.0, model_name="gpt-4o", max_tokens=300, not_use_azure=False
)

# Answers 기반 매칭 (기본)
answer_and_grammar_check_chain = (
    RunnablePassthrough()
    | answer_and_grammar_check_prompt
    | llm_for_evaluation
    | StrOutputParser()
)

# Answers 기반 매칭 (Essential Categories 포함)
answer_and_grammar_check_with_categories_chain = (
    RunnablePassthrough()
    | answer_and_grammar_check_with_categories_prompt
    | llm_for_evaluation
    | StrOutputParser()
)

# 문법 피드백
llm_for_feedback = FallbackLLM(
    temperature=0.0, model_name="gpt-4o", max_tokens=100, not_use_azure=False
)
grammar_feedback_chain = (
    RunnablePassthrough()
    | grammar_feedback_prompt
    | llm_for_feedback
    | StrOutputParser()
)

# 미션 필수 문법 체크
mission_grammar_chain = (
    RunnablePassthrough()
    | mission_grammar_check_prompt
    | llm_for_evaluation
    | StrOutputParser()
)


def _clean_json_response(response: str) -> str:
    """JSON 응답에서 코드 블록 제거"""
    response = response.strip()
    if response.startswith("```"):
        response = response.split("```")[1]
        if response.startswith("json"):
            response = response[4:]
        response = response.strip()
    return response


def _format_answer_groups(intent_candidates: List[Dict]) -> str:
    """
    Intent candidates를 LLM이 읽을 수 있는 형태로 포맷팅
    
    Args:
        intent_candidates: [{"num": "0", "answers": [...]}, ...]
    
    Returns:
        Group 1:
        - I'm reading a book at a cafe with my friend.
        - I'm reading with my friend.
        ...
        
        Group 2:
        - I'm working at a cafe with my friend.
        ...
    """
    formatted = []
    
    for idx, candidate in enumerate(intent_candidates, start=1):
        answers = candidate.get("answers", [])
        
        # 첫 5개만 사용 (토큰 절약)
        sample_answers = answers[:5]
        
        group_text = f"Group {idx}:\n"
        for answer in sample_answers:
            if answer and answer != "END":
                group_text += f"- {answer}\n"
        
        formatted.append(group_text)
    
    return "\n".join(formatted)


def _extract_required_grammar(mission_text: str) -> List[str]:
    """미션 텍스트에서 필수 문법 패턴 추출"""
    required_grammar = []
    lines = mission_text.strip().split("\n")
    
    in_grammar_section = False
    for line in lines:
        if "필수 사용 문법" in line:
            in_grammar_section = True
            continue
        
        if in_grammar_section and line.strip().startswith("-"):
            patterns = re.findall(r'\(([^)]+)\)', line)
            required_grammar.extend(patterns)
    
    return required_grammar


def _has_essential_categories(essential_words: List[str]) -> bool:
    """essential_words에 [카테고리] 형태가 있는지 확인"""
    if not essential_words:
        return False
    return any(word.startswith("[") and word.endswith("]") for word in essential_words)


def _format_essential_categories(essential_words: List[str]) -> str:
    """[카테고리] 형태만 추출해서 포맷팅"""
    categories = [w for w in essential_words if w.startswith("[") and w.endswith("]")]
    if not categories:
        return ""
    return "Categories: " + ", ".join(categories)


async def evaluate_answer(
    student_answer: str,
    guide: str,
    intent_candidates: List[Dict],
    is_mission: bool = False,
    mission_text: str = None,
    essential_words: List[str] = None,
) -> dict:
    """
    Answers 기반 통합 평가 함수 + Essential Categories (조건부)
    
    [1단계] LLM이 학생 답변과 각 intent의 answers 배열을 직접 비교
             - Essential Categories가 있으면 해당 프롬프트 사용
             - Essential Categories가 없으면 기본 프롬프트 사용
    [2단계] 가장 유사한 그룹 선택 + 문법 체크
    [3단계] (미션인 경우) 미션 필수 문법 검증
    
    Args:
        student_answer: 학생 답변
        guide: 가이드 텍스트 (사용 안 함, 호환성 유지)
        intent_candidates: Intent 후보 목록 (answers 포함!)
        is_mission: 미션 여부
        mission_text: 미션 텍스트
        essential_words: Essential words 리스트 (카테고리 포함 가능)
    
    Returns:
        {
            "is_correct": bool,
            "matched_intent_num": str or None,
            "grammar_feedback": str,
            "mission_pass": bool/None,
        }
    """
    if not intent_candidates:
        return {
            "is_correct": False,
            "matched_intent_num": None,
            "grammar_feedback": "",
            "mission_pass": None,
        }
    
    try:
        # [1단계] Answers 기반 매칭 (Essential Categories 조건부 처리)
        answer_groups = _format_answer_groups(intent_candidates)
        
        # Essential Categories 유무 확인
        has_categories = _has_essential_categories(essential_words or [])
        
        if has_categories:
            # 카테고리가 있는 경우
            essential_categories = _format_essential_categories(essential_words)
            debug(f"[1단계] Essential Categories: {essential_categories}")
            debug(f"[1단계] 답변 그룹 전달:\n{answer_groups}")
            
            result = await answer_and_grammar_check_with_categories_chain.ainvoke({
                "student_answer": student_answer,
                "answer_groups": answer_groups,
                "essential_categories": essential_categories,
            })
        else:
            # 카테고리가 없는 경우
            debug("[1단계] Essential Categories: 없음")
            debug(f"[1단계] 답변 그룹 전달:\n{answer_groups}")
            
            result = await answer_and_grammar_check_chain.ainvoke({
                "student_answer": student_answer,
                "answer_groups": answer_groups,
            })
        
        debug(f"[1단계 응답] {result}")
        
        result_clean = _clean_json_response(result)
        if not result_clean:
            debug("[1단계 오류] 빈 응답")
            return {
                "is_correct": False,
                "matched_intent_num": None,
                "grammar_feedback": "",
                "mission_pass": None,
            }
        
        evaluation = json.loads(result_clean)
        matched_group = evaluation.get("matched_group", "none")
        grammar_acceptable = evaluation.get("grammar_acceptable", False)
        
        debug(f"[1단계] 매칭된 그룹: {matched_group}, 문법: {grammar_acceptable}")
        
        # 매칭 실패 -> 오답
        if matched_group == "none":
            return {
                "is_correct": False,
                "matched_intent_num": None,
                "grammar_feedback": "",
                "mission_pass": None,
            }
        
        # matched_group (예: "group_1") -> intent_num 변환
        group_index = int(matched_group.split("_")[1]) - 1  # "group_1" -> 0
        
        if group_index < 0 or group_index >= len(intent_candidates):
            debug(f"[오류] 그룹 인덱스 {group_index}가 범위를 벗어남")
            return {
                "is_correct": False,
                "matched_intent_num": None,
                "grammar_feedback": "",
                "mission_pass": None,
            }
        
        matched_intent_num = intent_candidates[group_index]["num"]
        
        debug(f"[2단계] {matched_group} → Intent {matched_intent_num}")
        
        # 문법 오류 -> 피드백 생성
        if not grammar_acceptable:
            feedback_result = await grammar_feedback_chain.ainvoke({
                "student_answer": student_answer,
            })
            grammar_feedback = feedback_result.strip()
            
            debug(f"[문법 피드백] {grammar_feedback}")
            
            return {
                "is_correct": False,
                "matched_intent_num": matched_intent_num,
                "grammar_feedback": grammar_feedback,
                "mission_pass": None,
            }
        
        # [3단계] 미션인 경우 필수 문법 검증
        mission_pass = None
        if is_mission and mission_text:
            required_grammar = _extract_required_grammar(mission_text)
            
            if required_grammar:
                mission_result = await mission_grammar_chain.ainvoke({
                    "required_grammar": ", ".join(required_grammar),
                    "student_answer": student_answer,
                })
                
                debug(f"[3단계 응답] {mission_result}")
                
                mission_clean = _clean_json_response(mission_result)
                mission_eval = json.loads(mission_clean)
                all_patterns_used = mission_eval.get("all_patterns_used", False)
                missing_patterns = mission_eval.get("missing_patterns", [])
                
                debug(f"[3단계] 모든 패턴 사용: {all_patterns_used}, 미사용: {missing_patterns}")
                
                mission_pass = all_patterns_used
                
                # 미션 필수 문법 미사용
                if not mission_pass and missing_patterns:
                    feedback = f"미션 필수 문법을 사용해야 합니다: {', '.join(missing_patterns)}"
                    return {
                        "is_correct": True,
                        "matched_intent_num": matched_intent_num,
                        "grammar_feedback": feedback,
                        "mission_pass": False,
                    }
            else:
                mission_pass = True
        
        # 최종 정답
        return {
            "is_correct": True,
            "matched_intent_num": matched_intent_num,
            "grammar_feedback": "",
            "mission_pass": mission_pass,
        }
    
    except Exception as e:
        debug(f"[평가 오류] {e}")
        import traceback
        debug(traceback.format_exc())
        return {
            "is_correct": False,
            "matched_intent_num": None,
            "grammar_feedback": "",
            "mission_pass": None,
        }
