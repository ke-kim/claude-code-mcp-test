# src/v1/schemas.py
"""
API 스키마 정의
"""
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from src.v1.chat_utils.utils import MODEL_LIST

class ChatAIDTRequest(BaseModel):
    """채팅 요청 스키마"""
    model: str = Field(
        ...,
        description="사용할 모델 이름"
    )
    question: str = Field(
        ...,
        description="현재 질문"
    )
    student_answer: str = Field(
        ...,
        description="학생 답변"
    )
    question_index: str = Field(
        ...,
        description="질문 인덱스"
    )
    attempt_count: int = Field(
        default=0,
        description="현재 질문에 대한 시도 횟수"
    )
    
    @field_validator('model')
    @classmethod
    def validate_model(cls, v):
        """모델명 검증"""
        if v not in MODEL_LIST:
            raise ValueError(f"Invalid model: {v}")
        return v
    
    @field_validator('question_index')
    @classmethod
    def validate_index(cls, v):
        """인덱스 형식 검증"""
        try:
            int(v)  # 숫자 형태인지 확인
        except ValueError:
            raise ValueError("question_index must be a numeric string")
        return v


class ChatAIDTResponse(BaseModel):
    """채팅 응답 스키마"""
    is_good_answer: bool = Field(description="정답 여부")
    question_index: str = Field(description="현재 질문 인덱스")
    next_question: str = Field(description="다음 질문")
    next_question_index: str = Field(description="다음 질문 인덱스")
    feedback_message: Optional[str] = Field(default=None, description="피드백 메시지 (오답/욕설 시)")
    is_mission: bool = Field(description="미션 여부")
    mission_result: Optional[str] = Field(default=None, description="미션 결과 (success/fail/None)")
    next_mission: Optional[list] = Field(default=None, description="다음 미션 리스트")
    cleared_mission: Optional[list] = Field(default=None, description="클리어한 미션 리스트")
    is_start: bool = Field(description="시작 여부")
    is_last: bool = Field(description="종료 여부")
    attempt_count: int = Field(description="시도 횟수")
    correct_answer: Optional[str] = Field(default=None, description="정답 (3회차)")
    
    
    class Config:
        json_schema_extra = {
            "example": {
                "is_good_answer": True,
                "next_question": "Great! Are you good at it?",
                "feedback_message": None,
                "question_index": "0",
                "next_question_index": "1",
                "is_mission": False,
                "mission_result": "fail",
                "next_mission": ["2-1", "2-2"],
                "cleared_mission": ["2-1"],
                "is_start": False,
                "is_last": False,
                "attempt_count": 0,
                "correct_answer": None
            }
        }
