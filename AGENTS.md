# 작업 규칙

이 저장소는 수업 실습용 쇼핑몰 상품 검색기다. 학생이 요청하면 아래 규칙을 지켜 코드를 짠다.

## 꼭 지킬 것

- 유료 API를 쓰지 않는다. 임베딩은 `sentence-transformers`로 내려받는 무료 모델만 쓴다.
- LLM은 `llm.py`의 `ask()`로만 부른다(`claude -p`, 짓다 AI, `codex exec`). API 키는 `.env`의 `LLM_API_KEY`에만 두고, 코드에 넣거나 화면에 출력하지 않는다.
- 챗봇(`answer.py`)과 AI 조각 나누기(`chunk.py`)를 고칠 때는 먼저 `FAKE_LLM=1`로 흐름을 확인하고, 실제 LLM 호출은 학생이 원할 때만 한다.
- AI가 자른 조각은 `data/chunks.json`에 저장하고, 이미 있으면 LLM을 다시 부르지 않는다.
- `eval/queries.json`의 정답 상품 ID를 코드에 넣거나, 질문 문장별로 결과를 정해 두지 않는다.
- `eval/score.py`와 `eval/queries.json`은 고치지 않는다.
- 검색 파일은 `search/` 폴더에 두고 `search(query: str, k: int = 5) -> list[str]` 함수로 상품 ID 목록을 돌려준다.
- 웹사이트는 Streamlit 뼈대 `app.py`를 고쳐서 만든다. 답은 `answer.py`의 `answer()`를 불러 받는다.
- 데이터베이스는 SQLite 파일 `data/shop.db`이고, 벡터 검색은 sqlite-vec로 한다. 연결은 `db/connect.py`의 `connect()`를 쓴다.
- 조각은 `chunks`, 벡터는 `chunks_vec`(`rowid` = `chunks.id`)에 float32 바이트로 넣고, `WHERE embedding MATCH ? AND k = ?`로 찾는다.
- 문서 벡터는 한 번 만들어 DB에 저장하고 다시 쓴다. 검색할 때마다 문서 벡터를 새로 만들지 않는다.
- 임베딩 모델은 `dragonkue/multilingual-e5-small-ko`(384차원)를 기본으로 쓴다. 문서에는 `passage: `, 질문에는 `query: `를 붙인다.
- `db/schema.sql`의 테이블 구조를 바꿔야 하면 먼저 학생에게 묻는다.

## 코드 스타일

- 파이썬 3.10 이상, 표준 라이브러리와 `requirements.txt`의 패키지만 쓴다. 새 패키지가 필요하면 먼저 학생에게 묻는다.
- 학생이 읽고 이해할 수 있게 짧게 쓴다. 함수 하나에 한 가지 일만 한다.
- 주석과 설명은 한국어로 쓴다.
- 임베딩 벡터처럼 만드는 데 오래 걸리는 결과는 데이터베이스에 저장해 두고 다시 쓴다. 이미 들어 있으면 다시 만들지 않는다.

## 작업을 마치면

- `python eval/score.py <파일 이름>`으로 채점하고, 점수와 놓친 질문을 학생에게 보여 준다.
- 무엇을 바꿨고 점수가 어떻게 달라졌는지 한두 문장으로 설명한다.
