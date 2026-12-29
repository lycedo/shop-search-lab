"""검색 결과를 근거로 LLM이 손님 질문에 답한다. (RAG: 검색 + 답 쓰기)

사용법: python answer.py <search 폴더의 파일 이름> "질문"
예시:   python answer.py vector "세탁기로 빨 수 있는 패딩 있어요?"
        python answer.py vector "세탁기로 빨 수 있는 패딩 있어요?" --dry-run   # LLM에 보낼 글만 보기

1. 검색 파일의 search()로 상품 3개를 찾는다.
2. 그 상품의 상세 페이지 구역을 근거로 모아 프롬프트를 만든다.
3. LLM에게 "근거만 보고 답하고, 쓴 근거의 상품 ID를 [P002]처럼 붙여라"라고 시킨다.
"""

import importlib
import sys
from pathlib import Path

from llm import ask

ROOT = Path(__file__).resolve().parent
TOP = 3
NOT_FOUND = "자료에서 찾을 수 없습니다."

SYSTEM = """너는 쇼핑몰 상담원이다.
아래 [근거]에 적힌 내용만 보고 손님 질문에 한국어로 짧게 답해라.
답에 쓴 문장마다 그 근거의 상품 ID를 [P002]처럼 붙여라.
근거는 검색으로 찾은 것이라 질문과 상관없는 상품이 섞여 있다. 질문에 맞는 상품만 말해라.
손님이 말한 조건(가격, 용도, 관리 방법 등)에 맞지 않는 상품은 권하지 마라.
크기, 가격, 세탁 방법처럼 손님이 물은 내용은 근거에 적힌 숫자와 표현을 그대로 써라.
질문에 맞는 상품이나 내용이 근거에 없으면 지어내지 말고, 상품 ID 없이 "자료에서 찾을 수 없습니다."라고만 답해라."""


def sections(product_id: str) -> list[str]:
    """상세 페이지를 ## 구역별로 나눠 '상품 이름 - 구역: 내용' 줄로 돌려준다."""
    text = (ROOT / "data" / "pages" / f"{product_id}.md").read_text(encoding="utf-8")
    head, *blocks = text.split("\n## ")
    name, _, info = head.partition("\n")
    name = name.removeprefix("# ")
    lines = [f"{name} - 상품 정보: {' '.join(info.split())}"]  # 상품 코드, 카테고리, 가격
    for block in blocks:
        title, _, body = block.partition("\n")
        lines.append(f"{name} - {title.strip()}: {' '.join(body.split())}")
    return lines


def build_prompt(question: str, product_ids: list[str]) -> str:
    """찾은 상품의 구역을 근거로 붙인 프롬프트를 만든다."""
    evidence = [f"[{pid}] {line}" for pid in product_ids for line in sections(pid)]
    return "[근거]\n" + "\n".join(evidence) + f"\n\n[질문]\n{question}"


def find(search_name: str, question: str) -> list[str]:
    """고른 검색 방식으로 근거로 쓸 상품을 TOP개 찾는다."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    search = importlib.import_module(f"search.{search_name}").search
    return list(dict.fromkeys(search(question, k=TOP * 4)))[:TOP]


def answer(search_name: str, question: str) -> tuple[str, list[str]]:
    """검색 → 프롬프트 → LLM 순서로 답과 근거 상품 ID를 돌려준다."""
    found = find(search_name, question)
    if not found:  # 근거가 없으면 LLM을 부르지 않는다
        return NOT_FOUND, []
    return ask(build_prompt(question, found), system=SYSTEM), found


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    if len(args) != 2:
        print(__doc__)
        sys.exit(1)
    if "--dry-run" in sys.argv:
        print(SYSTEM + "\n\n" + build_prompt(args[1], find(args[0], args[1])))
        return
    text, found = answer(args[0], args[1])
    print(text)
    print("\n근거로 쓴 상품:", ", ".join(found))


if __name__ == "__main__":
    main()
