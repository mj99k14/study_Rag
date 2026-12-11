# PDFRAG 시스템 구조

PDF 문서를 지식베이스로 사용하는 RAG MCP 서버.  
Claude Desktop이 MCP 프로토콜로 도구를 호출하면 PostgreSQL에 저장된 벡터를 검색해 답변한다.

---

## 전체 흐름

```
[사람] chunks.json 작성 (페이지 범위 지정)
    │
    ▼
[ingest.py] 파이프라인 실행
    ├─ PDFExtractor   → PDF 페이지 텍스트 추출
    ├─ ChunkProcessor → Claude Haiku로 청크 요약 생성
    └─ VectorStore    → 요약 임베딩 → PostgreSQL 저장
                                           │
                               (이후 서버 실행 시 참조)
                                           │
[Claude Desktop] 질문
    │
    ▼
[mcp_server.py] MCP 도구 호출 수신
    └─ search_knowledge(question)
         └─ VectorStore.search()
              ├─ 쿼리 임베딩 생성
              ├─ 코사인 유사도 계산 (벡터 검색)
              ├─ 키워드 매칭 (조사 제거 후 substring)
              └─ RRF 융합 → 상위 N개 반환
```

---

## 파일별 역할

### `ingest.py` — 파이프라인 진입점 (1회성 오프라인 실행)

```
python ingest.py           # chunks/ 전체 처리
python ingest.py 2026      # 2026.json 하나만 처리
```

1. `chunks/*.json`에서 PDF명 + 청크 목록(페이지 범위) 읽기
2. 이미 DB에 있는 source는 건너뜀 (`document_exists` 체크)
3. 각 청크를 `PDFExtractor → ChunkProcessor → VectorStore`로 순서대로 처리

---

### `pdf_extractor.py` — PDF 텍스트 추출

**입력:** PDF 파일 경로 + 시작/끝 페이지  
**출력:** 해당 페이지 범위의 텍스트 문자열

- PyMuPDF(`fitz`)로 일반 텍스트 추출
- pdfplumber로 표(table) 별도 추출 후 합침
- 빈 셀 비율이 50% 이상인 깨진 표는 Claude Haiku로 복원 (`_reformat_with_llm`)

---

### `chunk_processor.py` — LLM 요약 생성

**입력:** 청크 텍스트 + 레이블  
**출력:** 구조화된 요약 (요약 / 주요 수치·조건 / 검색 키워드)

LangChain 체인 구조:
```python
ChatPromptTemplate → ChatAnthropic(haiku) → StrOutputParser
```

요약 형식:
```
## 요약
핵심 내용 3~5문장

## 주요 수치 및 조건
- 인원: ...
- 금액: ...
- 자격: ...  ← 조건절·예외사항 반드시 포함

## 검색 키워드
핵심 단어 5~10개
```

> 임베딩 대상이 원본이 아닌 **요약문**이기 때문에 검색 품질이 높다.  
> 단서 조건("단", "다만", "~에 한하여")을 누락하면 검색 결과가 오답이 되므로 프롬프트에서 명시적으로 강제한다.

---

### `vector_store.py` — PostgreSQL 벡터 저장·검색

#### 저장 (`add_processed_chunks`)

```python
summaries → HuggingFaceEmbeddings.embed_documents() → JSONB 컬럼으로 저장
```

테이블 구조:
```sql
pdf_chunks (
    id            TEXT PRIMARY KEY,  -- "2026.pdf_ch01"
    source        TEXT,              -- "2026.pdf"
    label         TEXT,              -- "Ⅲ. 공모 유형"
    pages         TEXT,              -- "[4, 5]"
    summary       TEXT,              -- LLM 요약
    original_text TEXT,              -- 원본 텍스트
    embedding     JSONB              -- 벡터 (float 배열)
)
```

#### 검색 (`search`)

3단계 하이브리드 검색:

| 단계 | 방식 | 설명 |
|------|------|------|
| 1 | 벡터 검색 | 쿼리 임베딩 ↔ 저장된 임베딩 코사인 유사도 |
| 2 | 키워드 검색 | 조사 제거 후 요약+원본에 substring 매칭, 히트 수로 순위 |
| 3 | RRF 융합 | `score += 1/(60 + rank)` 로 두 순위 합산 |

한국어 조사 처리:
```python
"지원금은" → "지원금"   # 조사 목록에서 longest match 제거
"운영기관이" → "운영기관"
```

---

### `mcp_server.py` — FastMCP 서버

#### 시작 순서

```
1. load_dotenv()  ← __file__ 기준 절대경로 (Claude Desktop CWD가 달라도 안전)
2. stdout → fd 수준에서 stderr로 리다이렉트
3. VectorStore 초기화 (임베딩 모델 로드 ~13초)  ← 로딩 출력이 MCP 채널 오염 안 함
4. stdout 복원
5. mcp.run(transport="stdio")  ← Claude Desktop 연결 시작
```

#### 제공 도구

| 도구 | 설명 |
|------|------|
| `search_knowledge(question, n_results=5)` | 벡터+키워드 하이브리드 검색, 결과 포맷팅 |
| `list_documents()` | DB에 저장된 PDF 목록 반환 |

#### stdout fd 리다이렉트가 필요한 이유

MCP stdio 모드에서 stdout은 통신 채널이다.  
HuggingFaceEmbeddings 모델 로드 시 라이브러리 내부에서 fd 1(stdout)에 직접 출력이 발생한다.  
`sys.stdout = sys.stderr`는 Python 레이어만 막고 fd 레벨은 막지 못한다.  
따라서 `os.dup`/`os.dup2`로 OS 레벨에서 fd 1을 fd 2(stderr)로 교체해야 한다.

```python
old_fd1 = os.dup(1)   # fd 1 백업
os.dup2(2, 1)         # fd 1 → fd 2(stderr)
try:
    get_store()       # 모델 로드 (출력이 stderr로)
finally:
    os.dup2(old_fd1, 1)  # fd 1 복원
    os.close(old_fd1)
```

---

## 임베딩 모델

| 항목 | 값 |
|------|----|
| 모델 | `paraphrase-multilingual-mpnet-base-v2` |
| 제공 | sentence-transformers (via langchain_huggingface) |
| 한/영 지원 | O |
| 로드 시간 | ~13초 (최초 1회) |
| 벡터 차원 | 768 |

---

## 환경변수 (.env)

```
ANTHROPIC_API_KEY=sk-ant-...
PG_HOST=localhost
PG_PORT=5432
PG_DB=pdfrag
PG_USER=postgres
PG_PASSWORD=...
EMBED_MODEL=paraphrase-multilingual-mpnet-base-v2
MCP_PORT=8000
PDF_DIR=./pdfs
CHUNK_DIR=./chunks
```
