from langchain_anthropic import ChatAnthropic
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

_PROMPT = ChatPromptTemplate.from_messages([
    ("human", (
        "다음은 '해외취업연수사업 운영기관 모집공고' 문서의 [{label}] 섹션입니다.\n"
        "이 요약은 RAG 검색 인덱스로 사용됩니다. 담당자나 지원자가 아래와 같은 질문을 할 때 이 요약이 검색되어야 합니다:\n"
        "- 지원 자격 및 요건이 무엇인가?\n"
        "- 인원수 제한(최소/최대)은 얼마인가?\n"
        "- 정부지원금 규모와 지급 조건은?\n"
        "- 신청·선정 일정은 언제인가?\n"
        "- 운영기관이 갖춰야 할 조건은?\n\n"
        "⚠️ 반드시 지켜야 할 규칙:\n"
        "- '단', '다만', '~인 경우', '~가 아닌', '~에 한하여' 등 조건절과 예외사항은 절대 생략하지 마세요.\n"
        "- 수치나 제한 조건에 붙은 단서(예: '국내 대학·고등학교가 아닌 기관에 한함')를 원문 그대로 포함하세요.\n"
        "- 조건이 누락되면 전혀 다른 의미가 되므로, 요약이 길어지더라도 조건절은 반드시 유지하세요.\n\n"
        "다음 형식으로 작성하세요:\n\n"
        "## 요약\n"
        "이 섹션의 핵심 내용을 3~5문장으로 서술\n\n"
        "## 주요 수치 및 조건\n"
        "(해당 항목만 작성, 없으면 생략)\n"
        "- 인원: (최소/최대 인원수)\n"
        "- 금액: (지원금, 한도 등)\n"
        "- 기간: (연수 기간, 신청 기간 등)\n"
        "- 자격: (지원 자격, 제한 조건 — 조건절 포함)\n"
        "- 비율: (퍼센트 조건 및 적용 대상 기관 포함)\n\n"
        "## 검색 키워드\n"
        "사용자가 검색할 만한 핵심 단어 5~10개\n\n"
        "---\n{text}"
    ))
])


class ChunkProcessor:
    def __init__(self, api_key: str):
        llm = ChatAnthropic(
            model="claude-haiku-4-5-20251001",
            api_key=api_key,
            max_tokens=800,
        )
        self.chain = _PROMPT | llm | StrOutputParser()

    def process(self, chunk_id: str, label: str, text: str, source: str, pages: list) -> dict:
        summary = self.chain.invoke({"label": label, "text": text})
        return {
            "id": chunk_id,
            "label": label,
            "original_text": text,
            "summary": summary,
            "source": source,
            "pages": pages,
        }
