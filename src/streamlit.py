"""
Chatbot UI - Dynamic Topic Selection with API Integration
주제를 동적으로 선택할 수 있는 버전 - 중복 미션 제거 버전 + 가이드 기능
"""

import streamlit as st
import requests
import json
import os
import re
import sys
from pathlib import Path

# 프로젝트 루트 경로 추가
sys.path.append(str(Path(__file__).parent.parent))


# 직접 함수 정의
def get_available_topics():
    """사용 가능한 모든 주제(폴더) 목록 반환 - 번호순 정렬"""
    intent_dir = "src/v1/model/intent"
    topics = []
    if os.path.exists(intent_dir):
        for folder in os.listdir(intent_dir):
            folder_path = os.path.join(intent_dir, folder)
            if os.path.isdir(folder_path) and os.path.exists(
                os.path.join(folder_path, "inform.json")
            ):
                topics.append(folder)

    # 자연스러운 정렬
    def natural_sort_key(topic):
        parts = re.split(r"(\d+)", topic)
        return [int(part) if part.isdigit() else part.lower() for part in parts]

    return sorted(topics, key=natural_sort_key)


def load_topic_data(topic_name):
    """특정 주제의 데이터 로드"""
    topic_path = f"src/v1/model/intent/{topic_name}/inform.json"
    if os.path.exists(topic_path):
        with open(topic_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        try:
            data = {
                int(key) if key not in ["-1", "-2"] else key: value
                for key, value in data.items()
            }
        except:
            pass
        return data
    return None


def get_topic_info(topic_name):
    """주제의 기본 정보 반환 - 중복 미션 제거"""
    data = load_topic_data(topic_name)
    if data and "question_info" in data:
        situation = data["question_info"].get("-1", {}).get("situation", "")

        # 중복된 미션 텍스트 제거
        unique_mission_texts = []
        seen_missions = set()

        for q_idx, q_info in data["question_info"].items():
            if q_info.get("is_mission", False):
                mission_text = q_info.get("mission", "")
                if mission_text and mission_text not in seen_missions:
                    seen_missions.add(mission_text)
                    unique_mission_texts.append(mission_text)

        mission_count = len(unique_mission_texts)
        display_name = (
            topic_name.split("_", 1)[-1].replace("_", " ").title()
            if "_" in topic_name
            else topic_name
        )

        return {
            "name": topic_name,
            "display_name": display_name,
            "situation": situation,
            "mission_count": mission_count,
            "total_questions": len(
                [k for k in data["question_info"].keys() if k not in ["-1", "-2"]]
            ),
        }

    return None


# 페이지 설정
st.set_page_config(page_title="English Chat Practice", page_icon="💬", layout="wide")

# CSS 스타일 - 가이드 포함
st.markdown(
    """
<style>
    .main { background-color: #abc2d8; }
    section[data-testid="stSidebar"] { background-color: #2a2a2a; }
    section[data-testid="stSidebar"] * { color: white !important; }
    
    .bot-message, .user-message {
        padding: 16px 20px;
        border-radius: 18px;
        max-width: 70%;
        margin: 12px 0;
        display: inline-block;
        font-size: 18px;
    }
    
    .bot-message { background: white; color: #000; }
    .user-message { background: #fee500; color: #000; }
    .message-row { width: 100%; display: flex; margin: 18px 0; }
    .message-row.user { justify-content: flex-end; }
    .message-row.bot { justify-content: flex-start; }
    
    .feedback-content {
        background: white;
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 10px 15px;
        color: #ff6b6b;
        margin-top: -10px;
        margin-bottom: 10px;
        max-width: 60%;
        margin-left: auto;
    }
    
    .guide-content {
        background: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 12px;
        padding: 20px;
        margin: 8px 0 20px 0;
        max-width: 70%;
        color: #333333 !important;
        font-size: 16px;
        line-height: 1.8;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    }
    
    .guide-content code {
        background: #e9ecef;
        padding: 2px 6px;
        color: #d63384;
        font-weight: bold;
    }
    
    .guide-content * {
        color: #333333 !important;
    }
    
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
</style>
""",
    unsafe_allow_html=True,
)

# 세션 상태 초기화
if "initialized" not in st.session_state:
    st.session_state.update(
        {
            "messages": [],
            "current_q_index": "0",
            "attempt_history": {},
            "processing": False,
            "pending_input": None,
            "show_guides": {},  # 가이드 토글 상태
            "mission_status": {},
            "step_attempts": {},
            "waiting_for_retry": False,
            "completed": False,
            "mission_groups": {},
            "initialized": True,
            "selected_topic": None,
            "question_data": None,
            "conversation_started": False,
        }
    )


# API 호출 함수
def call_api(model_name, question, answer, q_index):
    """API 호출 - Form 방식"""
    api_base = os.getenv("API_BASE_URL", "http://121.78.147.172:7146")
    api_url = f"{api_base}/v1/sw-chat/rule"

    # 현재 질문의 시도 횟수 가져오기
    attempt_key = f"q_{q_index}"
    current_attempts = st.session_state.attempt_history.get(attempt_key, 0)

    data = {
        "model": model_name,
        "question": question,
        "student_answer": answer,
        "question_index": str(q_index),
        "attempt_count": current_attempts,
    }

    try:
        # Form 방식으로 전송
        response = requests.post(api_url, data=data, timeout=30)

        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"API Error {response.status_code}")
            st.error(f"Error Details: {response.text}")
            return None
    except Exception as e:
        st.error(f"API 오류: {str(e)}")
    return None


# 가이드 텍스트 처리 함수
def format_guide_text(guide_text):
    """가이드 텍스트를 번호와 키워드 형식으로 처리"""
    if not guide_text:
        return ""

    lines = guide_text.strip().split("\n")
    processed_lines = []
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        if not line:
            i += 1
            continue

        if line and len(line) > 2 and line[0].isdigit() and line[1] == ".":
            processed_lines.append(line)
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("키워드:"):
                keyword_line = lines[i + 1].strip()
                keyword = keyword_line.replace("키워드:", "").strip()
                processed_lines.append(f"   (주요 키워드: {keyword})")
                i += 2
            else:
                i += 1
        elif "말해보세요." in line or "말해보세요" in line:
            processed_lines.append(line)
            i += 1
        elif line.startswith("키워드:"):
            keyword = line.replace("키워드:", "").strip()
            processed_lines.append(f"   (주요 키워드: {keyword})")
            i += 1
        else:
            processed_lines.append(line)
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("키워드:"):
                keyword_line = lines[i + 1].strip()
                keyword = keyword_line.replace("키워드:", "").strip()
                processed_lines.append(f"   (주요 키워드: {keyword})")
                i += 2
            else:
                i += 1

    return "\n".join(processed_lines)


# 피드백 텍스트를 HTML로 변환
def format_feedback_to_html(feedback_text):
    """피드백 텍스트를 HTML 형식으로 변환"""
    if not feedback_text:
        return ""
    return feedback_text.replace("\n", "<br>")


# 가이드 버튼 표시
def show_guide_button(guide_text, key, q_index=None):
    """가이드 버튼과 내용 표시"""
    if guide_text:
        col1, col2 = st.columns([1, 9])
        with col1:
            if st.button("💡 가이드", key=key):
                st.session_state.show_guides[
                    key
                ] = not st.session_state.show_guides.get(key, False)

        if st.session_state.show_guides.get(key):
            formatted_guide = format_guide_text(guide_text)
            formatted_guide = formatted_guide.replace("\n", "<br>")

            if formatted_guide:
                st.markdown(
                    f'<div class="message-row bot"><div class="guide-content">{formatted_guide}</div></div>',
                    unsafe_allow_html=True,
                )


# 대화 초기화 함수
def reset_conversation():
    """대화 상태 초기화"""
    st.session_state.messages = []
    st.session_state.current_q_index = "0"
    st.session_state.attempt_history = {}
    st.session_state.processing = False
    st.session_state.pending_input = None
    st.session_state.show_guides = {}
    st.session_state.mission_status = {}
    st.session_state.step_attempts = {}
    st.session_state.waiting_for_retry = False
    st.session_state.completed = False
    st.session_state.mission_groups = {}
    st.session_state.conversation_started = False


# 사이드바
with st.sidebar:
    st.markdown("### 📚 주제 선택")

    available_topics = get_available_topics()

    if available_topics:
        if not st.session_state.selected_topic:
            st.session_state.selected_topic = available_topics[0]

        # 주제별 정보 가져오기
        topic_options = {}
        for topic in available_topics:
            topic_info = get_topic_info(topic)
            if topic_info:
                topic_number = topic.split("_")[0] if "_" in topic else ""
                display_name = topic_info["display_name"]
                display_text = (
                    f"{topic_number}. {display_name}" if topic_number else display_name
                )
                topic_options[display_text] = topic

        # 주제 선택 드롭다운
        selected_display = st.selectbox(
            "주제 선택",
            options=list(topic_options.keys()),
            index=list(topic_options.values()).index(st.session_state.selected_topic)
            if st.session_state.selected_topic in topic_options.values()
            else 0,
            label_visibility="collapsed",
        )

        # 선택된 주제 변경 감지
        new_topic = topic_options[selected_display]
        if new_topic != st.session_state.selected_topic:
            st.session_state.selected_topic = new_topic
            st.session_state.question_data = None
            reset_conversation()
            st.rerun()

        # 대화 시작/재시작 버튼
        if not st.session_state.conversation_started:
            if st.button("🚀 대화 시작", type="primary", use_container_width=True):
                st.session_state.conversation_started = True
                if st.session_state.question_data:
                    first_question = (
                        st.session_state.question_data["question_info"]
                        .get("0", {})
                        .get("question", "")
                    )
                    if first_question:
                        st.session_state.messages.append(
                            {
                                "role": "assistant",
                                "content": first_question,
                                "q_index": "0",
                            }
                        )
                st.rerun()
        else:
            if st.button("🔄 대화 재시작", use_container_width=True):
                reset_conversation()
                st.rerun()
    else:
        st.warning("사용 가능한 주제가 없습니다.")

    # 선택된 주제 데이터 로드
    if st.session_state.selected_topic and not st.session_state.question_data:
        st.session_state.question_data = load_topic_data(
            st.session_state.selected_topic
        )

    # 상황 및 미션 표시
    if st.session_state.question_data and st.session_state.conversation_started:
        st.markdown("---")

        question_data = st.session_state.question_data
        situation = question_data["question_info"].get("-1", {}).get("situation", "")

        # 상황 섹션
        st.markdown("### 📍 상황")
        formatted_situation = situation.replace("\n\n", "<br><br>").replace(
            "\n", "<br>"
        )
        st.markdown(
            f"""<div style='color: white; font-size: 16px; line-height: 1.6;'>
        {formatted_situation}
        </div>""",
            unsafe_allow_html=True,
        )

        # 미션 그룹 수집
        if not st.session_state.mission_groups:
            mission_texts = {}
            for q_idx, q_info in question_data["question_info"].items():
                if q_info.get("is_mission") == True and q_info.get("mission"):
                    mission_text = q_info.get("mission")
                    if mission_text not in mission_texts:
                        mission_texts[mission_text] = []
                    mission_texts[mission_text].append(q_idx)
            st.session_state.mission_groups = mission_texts

        # 미션 섹션
        st.markdown("### 🎯 미션")

        mission_count = 0
        for mission_text, q_indices in st.session_state.mission_groups.items():
            mission_count += 1

            # 미션 성공 여부 확인
            mission_success = any(
                st.session_state.mission_status.get(idx) == True for idx in q_indices
            )

            # 미션 실패 여부 확인 (하나라도 실패했으면 실패)
            mission_failed = any(
                st.session_state.mission_status.get(idx) == False for idx in q_indices
            )

            # 상태 아이콘 및 색상 결정
            status_icon = ""
            border_color = "#6c757d"

            if mission_success:
                status_icon = " - ✅ 성공"
                border_color = "#28a745"
            elif mission_failed:
                status_icon = " - ❌ 실패"
                border_color = "#dc3545"

            formatted_mission_text = mission_text
            formatted_mission_text = re.sub(
                r"미션\s*\d+\s*\n", "", formatted_mission_text
            )
            formatted_mission_text = formatted_mission_text.replace("\n", "<br>")
            formatted_mission_text = formatted_mission_text.replace(
                "• ", "&nbsp;&nbsp;• "
            )
            formatted_mission_text = formatted_mission_text.replace(
                "  - ", "&nbsp;&nbsp;&nbsp;&nbsp;- "
            )

            st.markdown(
                f"""
            <div style="background: rgba(255,255,255,0.1); 
                        border-left: 4px solid {border_color}; 
                        padding: 15px; margin: 12px 0; border-radius: 6px;">
                <div style="color: white; font-weight: bold; font-size: 17px; margin-bottom: 10px;">
                    📝 미션 {mission_count}{status_icon}
                </div>
                <div style="color: #ddd; font-size: 15px; line-height: 1.8;">
                    {formatted_mission_text}
                </div>
            </div>
            """,
                unsafe_allow_html=True,
            )

# 메인 채팅
st.markdown(
    "<h2 style='text-align: center;'>English Conversation Practice</h2>",
    unsafe_allow_html=True,
)

if not st.session_state.conversation_started:
    st.info("👈 사이드바에서 주제를 선택하고 '대화 시작' 버튼을 클릭하세요!")

    if st.session_state.selected_topic:
        topic_info = get_topic_info(st.session_state.selected_topic)
        if topic_info:
            st.markdown(f"""
            ### 선택된 주제: {topic_info["display_name"]}
            - **미션 개수**: {topic_info["mission_count"]}개
            - **전체 질문 수**: {topic_info["total_questions"]}개
            
            **상황 설명**: {topic_info["situation"]}
            """)
else:
    if st.session_state.question_data:
        question_data = st.session_state.question_data

        # 메시지 표시
        for i, msg in enumerate(st.session_state.messages):
            if msg["role"] == "assistant":
                formatted_content = (
                    msg["content"].replace("\n\n", "<br><br>").replace("\n", "<br>")
                )
                st.markdown(
                    f'<div class="message-row bot"><div class="bot-message">{formatted_content}</div></div>',
                    unsafe_allow_html=True,
                )

                # 가이드 버튼 표시
                if "q_index" in msg:
                    q_idx = str(msg["q_index"])
                    q_info = question_data["question_info"].get(q_idx, {})
                    guide_text = q_info.get("guide") or msg.get("guide")
                    show_guide_button(guide_text, f"guide_{i}_{q_idx}", q_idx)
            else:  # user
                formatted_content = (
                    msg["content"].replace("\n\n", "<br><br>").replace("\n", "<br>")
                )
                st.markdown(
                    f'<div class="message-row user"><div class="user-message">{formatted_content}</div></div>',
                    unsafe_allow_html=True,
                )
                # 피드백 표시
                if msg.get("feedback"):
                    formatted_feedback = format_feedback_to_html(msg["feedback"])
                    st.markdown(
                        f'<div class="feedback-content">{formatted_feedback}</div>',
                        unsafe_allow_html=True,
                    )

        # API 처리
        if st.session_state.processing and st.session_state.pending_input:
            with st.spinner("처리 중..."):
                current_q_info = question_data["question_info"].get(
                    st.session_state.current_q_index, {}
                )

                result = call_api(
                    st.session_state.selected_topic,
                    current_q_info.get("question", ""),
                    st.session_state.pending_input,
                    st.session_state.current_q_index,
                )

                if result:
                    # attempt_count 업데이트
                    attempt_key = f"q_{st.session_state.current_q_index}"
                    new_attempt_count = result.get("attempt_count", 0)
                    st.session_state.attempt_history[attempt_key] = new_attempt_count

                    step_key = f"step_{st.session_state.current_q_index}"
                    st.session_state.step_attempts[step_key] = (
                        st.session_state.step_attempts.get(step_key, 0) + 1
                    )

                    user_msg = {
                        "role": "user",
                        "content": st.session_state.pending_input,
                        "is_correct": result.get("is_good_answer", False),
                    }
                    # 3회 실패 시에만 피드백 표시 (correct_answer가 있을 때)
                    if (
                        not user_msg["is_correct"]
                        and result.get("correct_answer")
                        and result.get("feedback_message")
                    ):
                        user_msg["feedback"] = result["feedback_message"]

                    st.session_state.messages.append(user_msg)

                    if result.get("is_good_answer") or result.get("correct_answer"):
                        # attempt 초기화
                        st.session_state.attempt_history[attempt_key] = 0

                        # 미션 성공/실패 기록
                        if current_q_info.get("is_mission") == True:
                            # 정답을 맞췄거나 3회 실패한 경우 모두 기록
                            if result.get("is_good_answer"):
                                is_success = True
                            elif result.get("correct_answer"):
                                # 3회 실패 시
                                is_success = False
                            else:
                                is_success = False
                            st.session_state.mission_status[
                                st.session_state.current_q_index
                            ] = is_success

                        # 종료 처리 - next_question_index만 확인
                        if result.get("next_question_index") == "-2":
                            if (
                                result.get("next_question")
                                and result.get("next_question") != "END"
                            ):
                                st.session_state.messages.append(
                                    {
                                        "role": "assistant",
                                        "content": result["next_question"],
                                        "q_index": "-2",
                                    }
                                )
                            st.session_state.completed = True
                        else:
                            # 다음 질문으로 이동
                            next_idx = result.get("next_question_index")
                            if next_idx and next_idx != "-2":
                                st.session_state.current_q_index = str(next_idx)

                                # 새 질문 attempt 초기화
                                new_attempt_key = f"q_{next_idx}"
                                st.session_state.attempt_history[new_attempt_key] = 0

                                # 다음 질문 추가
                                if result.get("is_good_answer") and result.get(
                                    "next_question"
                                ):
                                    next_q_text = result["next_question"]
                                elif result.get("correct_answer"):
                                    question_info = question_data["question_info"].get(
                                        next_idx, {}
                                    )
                                    next_q_text = question_info.get("question", "")
                                else:
                                    next_q_text = None

                                if next_q_text:
                                    next_msg = {
                                        "role": "assistant",
                                        "content": next_q_text,
                                        "q_index": str(next_idx),
                                    }
                                    if result.get("next_guide"):
                                        next_msg["guide"] = result["next_guide"]
                                    st.session_state.messages.append(next_msg)

                        st.session_state.show_guides = {}
                        st.session_state.waiting_for_retry = False
                    else:
                        # 재시도 (1-2회 실패)
                        if result.get("feedback_message"):
                            retry_q_idx = str(
                                result.get(
                                    "question_index", st.session_state.current_q_index
                                )
                            )

                            st.session_state.messages.append(
                                {
                                    "role": "assistant",
                                    "content": result["feedback_message"],
                                    "q_index": retry_q_idx,
                                    "guide": result.get("guide"),
                                }
                            )
                            st.session_state.waiting_for_retry = True

                            if not (
                                retry_q_idx.startswith("-")
                                and retry_q_idx not in ["-1", "-2"]
                            ):
                                st.session_state.current_q_index = retry_q_idx

            st.session_state.processing = False
            st.session_state.pending_input = None
            st.rerun()

        # 입력 영역
        if not st.session_state.completed and not st.session_state.processing:
            form_key = f"form_{st.session_state.current_q_index}_{st.session_state.step_attempts.get(f'step_{st.session_state.current_q_index}', 0)}"
            with st.form(key=form_key, clear_on_submit=True):
                col1, col2 = st.columns([6, 1])
                with col1:
                    user_input = st.text_input(
                        "Your answer:",
                        placeholder="Type your answer...",
                        label_visibility="collapsed",
                    )
                with col2:
                    submit = st.form_submit_button(
                        "➤", type="primary", use_container_width=True
                    )

                if submit and user_input and user_input.strip():
                    st.session_state.processing = True
                    st.session_state.pending_input = user_input.strip()
                    st.rerun()

st.markdown("---")
st.markdown(
    "<p style='text-align: center;'>엔터키를 누르거나 전송 버튼을 클릭하세요</p>",
    unsafe_allow_html=True,
)
