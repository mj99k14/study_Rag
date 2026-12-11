from dotenv import load_dotenv
load_dotenv()

from vector_store import VectorStore

store = VectorStore(
    pg_url="postgresql://postgres:pdfrag1234@localhost:5432/pdfrag",
    model_name="paraphrase-multilingual-mpnet-base-v2",
)

results = store.search("해외취업연수 대상자 선발 제외 기준", 5)
keyword = "선발 제외"

for r in results:
    found = keyword in r["original_text"] or keyword in r["summary"]
    print(f"[{r['label']}]  '{keyword}' 포함={found}")
    if found:
        idx = r["original_text"].find(keyword)
        if idx != -1:
            print(f"  원본 문맥: ...{r['original_text'][max(0,idx-30):idx+120]}...")
    print()
