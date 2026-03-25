# Chatbot Scenario Editor & Chat AI+

비개발자 클라이언트가 웹 UI에서 AI 챗봇 시나리오를 생성·수정·저장할 수 있는 노드 기반 편집기와, 시나리오 기반 대화를 체험할 수 있는 채팅 인터페이스입니다.

## 주요 기능

### 시나리오 편집기 (`/`)
- jsPlumb 기반 노드 캔버스에서 시각적으로 대화 흐름 편집
- 노드 추가/삭제/연결, 대사·가이드·미션 편집
- JSON 기반 저장/불러오기

### Chat AI+ (`/chat.html`)
- 100개 영어 회화 시나리오 기반 대화 연습
- LLM(GPT-4o) 기반 의미적 정답 판별
- 미션 노드 배지 및 미션 설명 카드
- 오답 시 가이드 힌트 표시 및 재시도

## 기술 스택

| 영역 | 기술 |
|------|------|
| 백엔드 | Python 3.11+, FastAPI, uvicorn |
| 프론트엔드 | Vanilla JS, HTML5, CSS3 |
| 캔버스 | jsPlumb (로컬 번들) |
| 데이터 | JSON |
| LLM | Azure OpenAI / OpenAI GPT-4o |

## 프로젝트 구조

```
chatbot_pre/
├── src/
│   ├── editor_api.py              # FastAPI 서버 (포트 8513)
│   ├── static/
│   │   ├── index.html             # 시나리오 편집기
│   │   ├── chat.html              # Chat AI+ 인터페이스
│   │   ├── css/
│   │   │   ├── editor.css
│   │   │   └── chat.css
│   │   └── js/
│   │       ├── api.js             # 백엔드 API 통신
│   │       ├── canvas.js          # jsPlumb 래퍼
│   │       ├── editor.js          # 편집기 로직
│   │       ├── chat-app.js        # 채팅 UI 로직
│   │       ├── node.js            # 노드 생성/렌더링
│   │       └── jsplumb.min.js     # 캔버스 라이브러리
│   └── v1/model/intent_complete/  # 시나리오 JSON 데이터 (100개)
├── CLAUDE.md
└── README.md
```

## 실행 방법

```bash
cd src
python -m uvicorn editor_api:app --reload --port 8513
```

- 시나리오 편집기: `http://localhost:8513/`
- Chat AI+: `http://localhost:8513/chat.html`

## 환경 변수

`.env` 파일을 `src/` 디렉토리에 생성:

```env
AZURE_OPENAI_API_KEY=your-azure-key
AZURE_OPENAI_ENDPOINT=https://your-endpoint.openai.azure.com/
OPENAI_API_KEY=your-openai-key   # Azure 실패 시 fallback
```

## API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | `/api/projects` | 프로젝트 목록 |
| GET | `/api/projects/{name}` | 프로젝트 데이터 조회 |
| POST | `/api/projects/{name}/save` | 프로젝트 저장 |
| POST | `/api/chat` | 시나리오 대화 (정답 판별) |
