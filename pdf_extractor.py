import re
import fitz
import pdfplumber
import anthropic

class PDFExtractor:
    def __init__(self, api_key: str | None = None):
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else None

    def extract_pages(self, filepath: str, start_page: int, end_page: int) -> str:
        texts = []
        doc = fitz.open(filepath)

        with pdfplumber.open(filepath) as pdf:
            for page_num in range(start_page - 1, end_page):
                if page_num >= len(doc):
                    break

                # PyMuPDF로 일반 텍스트 추출
                texts.append(doc[page_num].get_text())

                # pdfplumber로 표 추출 (표 구조가 있는 경우만)
                if page_num < len(pdf.pages):
                    tables = pdf.pages[page_num].extract_tables()
                    for table in tables:
                        if table:
                            formatted = self._format_table(table)
                            if self._is_broken(table) and self.client:
                                formatted = self._reformat_with_llm(formatted)
                            texts.append(f"\n[표]\n{formatted}\n")

        doc.close()
        return self._clean("\n".join(texts))

    def _format_table(self, table: list) -> str:
        rows = []
        for row in table:
            cells = [str(cell or "").strip() for cell in row]
            rows.append(" | ".join(cells))
        return "\n".join(rows)

    def _is_broken(self, table: list) -> bool:
        # 전체 셀 중 빈 셀 비율이 50% 이상이면 깨진 표로 판단
        total = sum(len(row) for row in table)
        if total == 0:
            return False
        empty = sum(1 for row in table for cell in row if not str(cell or "").strip())
        return (empty / total) >= 0.5

    def _reformat_with_llm(self, raw_table: str) -> str:
        resp = self.client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=600,
            messages=[{"role": "user", "content": (
                "다음은 PDF에서 추출된 표인데 셀 내용이 일부 누락되어 깨져 있습니다.\n"
                "표의 구조와 내용을 최대한 복원하여 '헤더 | 값' 형식으로 다시 작성해줘.\n"
                "알 수 없는 셀은 추론하지 말고 빈칸으로 두세요.\n\n"
                f"{raw_table}"
            )}],
        )
        return resp.content[0].text.strip()

    def _clean(self, text: str) -> str:
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
