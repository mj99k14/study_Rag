import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from dotenv import load_dotenv
load_dotenv()
from vector_store import VectorStore
store = VectorStore(pg_url="postgresql://postgres:pdfrag1234@localhost:5432/pdfrag", model_name="paraphrase-multilingual-mpnet-base-v2")
results = store.search("트랙Ⅰ 1인당 최대 정부지원금은?", 5)
for r in results:
    found = "800" in r["summary"] or "800" in r["original_text"]
    print(r["label"], "800포함=", found)
