## 🧭 프로젝트 개요

**목적**: 비개발자 클라이언트가 웹 UI에서 직접 AI 챗봇 시나리오를 생성·수정·저장할 수 있는 노드 기반 편집기

**배경**: 챗봇의 텍스트/흐름 수정을 매번 개발자가 직접 하던 비효율을 해소하기 위해, 구글 Dialogflow처럼 시각적으로 편집 가능한 웹 인터페이스를 제공

---

## 기술 스택
 
| 영역 | 기술 |
|------|------|
| 백엔드 | Python 3.11+, FastAPI, uvicorn |
| 프론트엔드 | Vanilla JS, HTML5, CSS3 |
| 캔버스 | jsPlumb (`static/js/jsplumb.min.js` — 로컬 번들, CDN 금지) |
| 데이터 | JSON |
| LLM | Claude API (`claude-sonnet-4-6`) |
 
---
 
## 파일 맵
 
```
chatbot_pre/                         ← 작업 허용 루트
└── src/
    ├── static/
    │   ├── css/
    │   └── js/
    │       ├── api.js               ← 백엔드 API 통신
    │       ├── canvas.js            ← jsPlumb 래퍼 (노드/엣지 관리)
    │       ├── editor.js            ← 편집기 핵심 로직
    │       ├── jsplumb.min.js       ← 캔버스 라이브러리 (로컬)
    │       └── node.js              ← 노드 생성/렌더링
    ├── index.html                   ← 프론트엔드 진입점
    ├── editor_api.py                ← FastAPI 서버 (포트 8513)
    └── v1/model/intent_complete/    ← ⭐ JSON 데이터 원본
        └── {프로젝트명}/inform.json
        └── ansers.txt
```
 
---
 
## 실행 방법
 
```bash
# 가상환경: /data/edutem/kke/ (uv 관리, uv pip 명령어만 사용)
cd /data/edutem/kke-claude-lab/chatbot_pre/src
/data/edutem/kke/bin/python -m uvicorn editor_api:app --reload --port 8513
# → http://localhost:8513
```
 
## 변경사항 검증
 
```bash
# 서버 정상 기동 확인
curl http://localhost:8513/api/projects
 
# 저장 확인 (타임스탬프 파일 생성 여부)
ls src/v1/model/intent_complete/{프로젝트명}/inform_*.json
```
 
---
 
## JSON 데이터 구조
 
두 테이블로 구성. **`question_info`** = 화면 노드(대사·가이드), **`intent_num`** = 라우팅 규칙(답변 판단·분기).
 
```
intent_num[N].question_index  →  question_info 키와 매핑 (소속 노드 ID)
intent_num[N].next_question   →  { "다음_라우팅ID": "표시용 대사" }  ← 값은 노드 ID 아님
```
 
- 분기가 있는 노드는 `intent_num`에 항목이 분기 수만큼 생긴다 (question_index 동일, next_question 상이)
- 노드 인덱스: `-1` 시작 / `0~N` 중간 / `-2` 종료
- 미션 노드 판별: `question_info[idx].is_mission == true`

---

## 🤖 Claude Code 작업 지침

### 작업 원칙

- **Plan Mode 필수**: 새 기능 구현 전 반드시 플랜 먼저 제시하고 승인 후 구현
- **파일 단위 명시**: 수정 전 반드시 `@파일명`으로 대상 파일 확인
- **기존 JSON 구조 불변**: `question_info`, `intent_num` 키 구조는 절대 변경 금지
- **인덱스 규칙 준수**: `-1`(시작), `-2`(종료), `0~N`(중간) 노드 인덱스 규칙 유지

### 절대 하지 말 것

- ❌ 기존 저장된 JSON 파일 삭제
- ❌ 캔버스 라이브러리 없이 복잡한 노드 시스템을 처음부터 구현 (라이브러리 활용 권장)
- ❌ 프론트엔드에 백엔드 로직 혼입
- ❌ `uv` 대신 `pip` 직접 사용 (반드시 `uv pip` 명령어 사용)
- ❌ `/data/edutem/kke-claude-lab/chatbot_pre/src/kke/` 환경 사용 — fastapi 미설치 환경이므로 `/data/edutem/kke/ 만 사용`

---

## 🗄️ 환경 및 작업 경로 제약

### 가상환경
- **정규 환경 경로**: `/data/edutem/kke/`
- **환경 관리 도구**: `uv`
- **가상환경 이름**: `kke`

### 작업 디렉토리 (엄격 준수)

- **허용 경로**: `/data/edutem/kke-claude-lab/chatbot_pre/` **하위 파일만** 수정·삭제 가능
- 해당 경로 외부의 파일은 **읽기 전용** — 절대 수정·삭제·이동 금지
- 새 파일 생성도 반드시 위 경로 내에서만 수행