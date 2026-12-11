import os
import sys
import json
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from vector_store import VectorStore

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

EMBED_MODEL = os.getenv("EMBED_MODEL", "paraphrase-multilingual-mpnet-base-v2")
PORT = int(os.getenv("MCP_PORT", "8000"))
PG_URL = "postgresql://{user}:{pw}@{host}:{port}/{db}".format(
    user=os.getenv("PG_USER", "postgres"),
    pw=os.getenv("PG_PASSWORD", ""),
    host=os.getenv("PG_HOST", "localhost"),
    port=os.getenv("PG_PORT", "5432"),
    db=os.getenv("PG_DB", "pdfrag"),
)

_store: VectorStore | None = None


def get_store() -> VectorStore:
    global _store
    if _store is None:
        _store = VectorStore(pg_url=PG_URL, model_name=EMBED_MODEL)
    return _store


def _reset_store():
    global _store
    _store = None


mcp = FastMCP(
    "PDF RAG",
    host="0.0.0.0",
    port=PORT,
    instructions=(
        "이 서버는 PDF 문서 기반 RAG 검색을 제공합니다.\n\n"
        "규정·자격요건·제외기준·결격사유 관련 질문에는 반드시 아래 원칙을 따르세요:\n"
        "1. 검색 결과에서 동일하거나 가장 유사한 제목을 찾는다.\n"
        "2. 해당 제목 아래 내용만 사용한다.\n"
        "3. 다른 섹션의 내용을 반대로 해석하거나 추론하지 않는다.\n"
        "4. 원문에 없는 항목은 추가하지 않는다.\n\n"
        "근거가 없으면 '문서에서 확인되지 않음'이라고 답하세요."
    ),
)


@mcp.tool()
def search_knowledge(question: str, n_results: int = 5) -> str:
    """PDF 지식베이스에서 관련 내용을 검색합니다."""
    results = get_store().search(question, n_results=n_results)

    if not results:
        return "검색 결과가 없습니다."

    lines = ["[주의] 아래 검색 결과에 포함된 내용만 답변에 사용하세요.\n"]
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] 출처: {r['source']} — {r['label']} (p.{r['pages']})")
        lines.append(f"[요약] {r['summary']}")
        lines.append(f"[원본] {r['original_text'][:2000]}")
        lines.append("")
    return "\n".join(lines)


@mcp.tool()
def list_documents() -> str:
    """로드된 PDF 문서 목록을 반환합니다."""
    docs = get_store().list_documents()
    if not docs:
        return "로드된 문서가 없습니다."
    return "\n".join(f"- {d}" for d in docs)


if __name__ == "__main__":
    # stdout을 fd 수준에서 stderr로 리다이렉트한 뒤 모델 로드
    # → 로드 중 발생하는 모든 출력이 MCP 통신 채널(stdout)을 오염시키지 않음
    old_fd1 = os.dup(1)
    os.dup2(2, 1)
    try:
        get_store()
    finally:
        os.dup2(old_fd1, 1)
        os.close(old_fd1)

    if len(sys.argv) > 1 and sys.argv[1] == "sse":
        mcp.run(transport="sse")
    else:
        mcp.run(transport="stdio")
