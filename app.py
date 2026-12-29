"""상품 검색 챗봇 웹사이트. (과제 1)

실행: python -m streamlit run app.py

질문을 입력하면 왼쪽에서 고른 검색 방식으로 상품을 찾고,
answer.py의 answer()가 그 상세 페이지를 근거로 쓴 답과 참고한 상품을 함께 보여 준다.
"""

import csv
from pathlib import Path

import requests
import streamlit as st

from answer import answer, find

ROOT = Path(__file__).resolve().parent

# 화면에 보여 줄 검색 방식 이름. 여기에 없는 파일은 파일 이름이 그대로 나온다.
SEARCH_LABELS = {
    "random_baseline": "무작위 (비교용)",
    "keyword": "글자로 찾기 (미션 2)",
    "vector": "뜻으로 찾기 (미션 3)",
    "my_best": "개선한 검색 (미션 4)",
}
DEFAULT_SEARCH = "my_best"

with open(ROOT / "data" / "products.csv", encoding="utf-8") as f:
    PRODUCTS = {row["id"]: row for row in csv.DictReader(f)}


def show_products(product_ids: list[str]) -> None:
    """찾은 상품을 카드로 나란히 보여 준다."""
    if not product_ids:
        st.warning("찾은 상품이 없습니다. 다른 말로 검색해 보세요.")
        return
    for column, pid in zip(st.columns(len(product_ids)), product_ids):
        product = PRODUCTS[pid]
        with column.container(border=True):
            st.caption(f"{pid} · {product['category']}")
            st.markdown(f"**{product['name']}**")
            st.write(f"{int(product['price']):,}원")


@st.cache_resource(show_spinner="검색 모델을 준비하는 중... (웹을 켠 뒤 처음 한 번만)")
def prepare_model() -> bool:
    """임베딩 모델을 미리 한 번 읽어 두어 첫 질문도 빨리 답하게 한다."""
    from search.vector import embed  # 읽는 데 오래 걸려서 입력창을 먼저 보여 준 뒤 가져온다

    embed(["준비"], "query: ")
    return True


@st.cache_data(show_spinner="상세 페이지를 읽고 답을 쓰는 중...")
def get_answer(search_name: str, question: str) -> tuple[str, list[str]]:
    """같은 질문은 LLM을 다시 부르지 않고 전에 받은 답을 쓴다."""
    return answer(search_name, question)


def show_answer(text: str) -> None:
    """AI 답을 보여 준다. 7~8월의 ~가 취소선으로 바뀌지 않게 한다."""
    st.success(text.replace("~", "\\~"))


st.set_page_config(page_title="상품 검색 챗봇", page_icon="🛍️")
st.title("🛍️ 상품 검색 챗봇")

names = sorted(p.stem for p in (ROOT / "search").glob("*.py") if p.stem != "__init__")
search_name = st.sidebar.selectbox(
    "검색 방식",
    names,
    index=names.index(DEFAULT_SEARCH) if DEFAULT_SEARCH in names else 0,
    format_func=lambda n: SEARCH_LABELS.get(n, n),
)

question = st.text_input("무엇을 찾으세요?", placeholder="예: 여름에 입기 시원한 바지")
prepare_model()

if question.strip():
    st.subheader("AI 답변")
    try:
        text, found = get_answer(search_name, question.strip())
        show_answer(text)
    except (requests.RequestException, RuntimeError) as e:  # AI가 안 되어도 찾은 상품은 보여 준다
        st.error(f"AI 답을 받지 못했습니다. 잠시 뒤 다시 시도해 주세요. ({type(e).__name__})")
        found = find(search_name, question.strip())

    st.subheader("참고한 상품")
    show_products(found)
