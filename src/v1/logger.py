"""
로그 설정 모듈 - 간단한 print/log 기반 + 텍스트 파일 저장 + SSE 스트리밍
"""
import threading
from datetime import datetime
from pathlib import Path

# 로그 디렉토리 설정
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)

# 스레드 안전성을 위한 Lock
_log_lock = threading.Lock()

# 스트리밍 콜백
_streaming_callback = None


def set_streaming_callback(callback):
    """스트리밍 콜백 설정"""
    global _streaming_callback
    _streaming_callback = callback


def _get_timestamp() -> str:
    """타임스탬프 생성"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _get_log_file_path() -> Path:
    """날짜별 로그 파일 경로 반환"""
    today = datetime.now().strftime("%Y-%m-%d")
    return LOG_DIR / f"SW_{today}.log"


def _write_to_file(msg: str):
    """로그를 파일에 쓰기 (스레드 안전)"""
    try:
        log_file = _get_log_file_path()
        with _log_lock:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(msg + '\n')
    except Exception:
        # 파일 쓰기 실패해도 프로그램은 계속 실행
        pass


def debug(msg: str):
    """디버그 로그 (항상 출력 + 파일 저장 + SSE 스트리밍)"""
    print(msg)
    _write_to_file(msg)
    
    # 스트리밍 콜백이 설정되어 있으면 메시지 전송
    if _streaming_callback:
        try:
            _streaming_callback(msg)
        except:
            pass


def log_chat(model: str, question_index: str, is_good_answer: bool, **kwargs):
    """채팅 결과 로그 (출력 + 파일 저장)"""
    extra = " | ".join(f"{k}={v}" for k, v in kwargs.items() if v is not None)
    msg = f"model={model} | q_idx={question_index} | is_good_answer={is_good_answer}"
    if extra:
        msg += f" | {extra}"
    log_msg = f"{_get_timestamp()} | INFO | [CHAT] {msg}"
    print(log_msg)
    _write_to_file(log_msg)


def log_error(msg: str, exc: Exception = None):
    """에러 로그 (파일만 저장, 콘솔 출력 안 함)"""
    error_msg = f"{_get_timestamp()} | ERROR | {msg}"
    if exc:
        error_msg += f" | Exception: {str(exc)}"
    _write_to_file(error_msg)


def log_similarity(intent_num: str, score: float, matched_text: str):
    """유사도 로그"""
    debug(f"[Intent {intent_num}] 점수: {score:.4f}, 매칭: {matched_text}")


def log_nli(student: str, answer: str, is_contradiction: bool, score: float):
    """NLI 로그"""
    result = "contradiction" if is_contradiction else "entailment"
    debug(f"[NLI] {result} (score: {score:.3f})")


def log_sentiment(student_sent: str, student_score: float, answer_sent: str, answer_score: float, is_same: bool):
    """감정 분석 로그"""
    debug(f"[Sentiment] student: {student_sent}({student_score:.2f}), answer: {answer_sent}({answer_score:.2f})")


def log_preprocess(original: str, result: str):
    """전처리 로그"""
    debug(f"[전처리] 원본: '{original}' → 결과: '{result}'")


def log_intent_start(intent_num: str):
    """Intent 평가 시작 로그"""
    debug(f"[Intent {intent_num} 평가 시작]")


def log_intent_skip(intent_num: str, reason: str):
    """Intent 스킵 로그"""
    debug(f"[Intent {intent_num}] {reason} - 건너뜀")


def log_final_choice(intent_num: str, score_dict: dict):
    """최종 선택 로그"""
    score = score_dict.get('score', 0)
    if hasattr(score, 'item'):
        score = score.item()
    matched_text = score_dict.get('most_sim_text', '')
    debug(f"[최종 선택] Intent {intent_num}")
    debug(f"highest score : {{'score': {score:.4f}, 'most_sim_text': '{matched_text}'}}")


def log_intent_evaluation(
    intent_num: str,
    status: str,  # "start" | "skip" | "success"
    reason: str = None,
    score: float = None,
    matched_text: str = None
):
    """Intent 평가 로그"""
    if status == "start":
        log_intent_start(intent_num)
    elif status == "skip":
        log_intent_skip(intent_num, reason or "")
    elif status == "success":
        log_similarity(intent_num, score or 0.0, matched_text or "")
