"""개선한 검색. 가격 조건은 SQL로 거르고, 남은 상품을 글자 점수와 뜻 점수를 섞어 줄 세운다. (미션 4)

1. 질문에서 가격 조건(2만 원 이하, 가장 비싼 ...)을 떼어 낸다.
2. 조건에 맞는 상품만 SQL로 고른다.
3. 상품마다 뜻 점수(벡터)와 글자 점수(단어)를 구해 섞는다. 조각이 아니라 상품 단위로 섞는다.
4. 상품 코드가 질문에 있으면 맨 위에, "가장 싼/비싼"이면 가격 순서로 놓는다.
"""

import math
import re
from contextlib import closing
from dataclasses import dataclass

from db.connect import connect
from search.vector import embed

KEYWORD_WEIGHT = 0.4  # 글자 점수의 비율. 나머지는 뜻 점수다
BODY_SCORE = 0.5  # 단어가 이름이 아니라 상세 페이지에만 있을 때의 점수 (이름에 있으면 1)

# 손님이 카테고리를 부르는 말
CATEGORY_WORDS = {
    "의류": "의류", "옷": "의류", "신발": "신발", "주방": "주방", "주방용품": "주방",
    "가전": "생활가전", "생활가전": "생활가전", "가전제품": "생활가전", "캠핑": "캠핑", "캠핑용품": "캠핑",
    "뷰티": "뷰티", "화장품": "뷰티", "식품": "식품", "먹거리": "식품", "문구": "문구", "문구류": "문구",
    "반려동물": "반려동물", "애완동물": "반려동물", "유아": "유아", "아기": "유아", "유아용품": "유아",
}  # fmt: skip
# 무엇을 찾는지 알려 주지 않는 말
STOPWORDS = set("용품 제품 상품 물건 것 거 중 중에 중에서 좀 뭐 살 수 있는 있어 있어요 있나요 추천 추천해 추천해줘 추천해주세요 찾아줘 보여줘 알려줘 줘 주세요 있을까요 팔아요 얼마예요".split())
PARTICLES = r"(은|는|이|가|을|를|에|에서|으로|로|의|와|과|도|만|용)$"

# 문장 끝의 부탁하거나 묻는 말. 찾는 상품과 상관없어서 떼고 검색한다
ASKING = (
    r"(?:[은는이가을를도]?\s*(?:얼마예요|얼마에요|얼마인가요|얼마야|얼마|가격이? 어떻게 (?:돼요|되나요)|있어요|있나요|있을까요|있습니까|있어"
    r"|팔아요|파나요|팝니까|추천\s*(?:좀\s*)?(?:해\s*)?(?:줘요?|주세요|주실래요)?|찾아\s*(?:줘요?|주세요)|알려\s*(?:줘요?|주세요)"
    r"|보여\s*(?:줘요?|주세요)|찾고 있어요|찾아요|주세요))+\s*(?=[?!.]|$)"
)

NUMBER = r"\d[\d,]*(?:\.\d+)?"
AMOUNT = rf"((?:{NUMBER}\s*만\s*(?:\d[\d,]*\s*천?)?|{NUMBER}\s*천|만)\s*원?|\d[\d,]*\s*원)"
DIGITS = "일이삼사오육칠팔구"


@dataclass
class Condition:
    """질문에서 읽은 조건. rest는 조건을 떼고 남은 질문이다."""

    rest: str
    low: float = 0
    high: float = math.inf
    order: str = ""  # "싼" 또는 "비싼"


def to_won(text: str) -> int:
    """'1만 5천 원', '15,000원', '만 원'을 숫자로 바꾼다."""
    text = re.sub(r"[\s,원]", "", text)
    man, found, rest = text.partition("만")
    if not found:
        man, rest = "0", text
    small = float(rest.replace("천", "") or 0) * (1000 if "천" in rest else 1)
    return round(float(man or 1) * 10000 + small)


def korean_digits(text: str) -> str:
    """'오만 원', '십오만 원'의 한글 숫자를 5만, 15만으로 바꾼다."""
    num = lambda ch, empty: DIGITS.index(ch) + 1 if ch else empty  # noqa: E731
    text = re.sub(rf"([{DIGITS}]?)십([{DIGITS}]?)(?=만)", lambda m: str(num(m[1], 1) * 10 + num(m[2], 0)), text)
    return re.sub(rf"([{DIGITS}])(?=[만천])", lambda m: str(num(m[1], 0)), text)


def read_condition(query: str) -> Condition:
    """질문에서 가격 조건을 찾아 떼어 낸다. 조건이 없으면 질문을 그대로 둔다."""
    text = korean_digits(query)
    cond = Condition(rest=query)

    def cut(m: re.Match) -> None:
        nonlocal text
        text = text[: m.start()] + " " + text[m.end() :]
        cond.rest = " ".join(text.split())

    if m := re.search(rf"{AMOUNT}\s*(?:에서|부터|~|-)\s*{AMOUNT}(?:\s*(?:사이|까지|이하)[가-힣]*)?", text):
        cond.low, cond.high = to_won(m[1]), to_won(m[2])
        cut(m)
    elif m := re.search(rf"{AMOUNT}\s*대(?:의|로|인|에)?(?![가-힣])", text):
        cond.low = to_won(m[1])
        unit = 10 ** (len(str(cond.low)) - len(str(cond.low).rstrip("0")))  # 2만 → 1만 단위
        cond.high = cond.low + unit - 1
        cut(m)
    elif m := re.search(rf"{AMOUNT}\s*(?:정도|쯤|안팎)[가-힣]*", text):
        cond.low, cond.high = to_won(m[1]) * 0.8, to_won(m[1]) * 1.2
        cut(m)
    elif m := re.search(
        rf"{AMOUNT}[을를]?\s*(이하|이내|안쪽|아래|밑|까지|안 넘|넘지 않|미만|보다 싼|보다 저렴)[가-힣]*", text
    ):
        cond.high = to_won(m[1]) - (m[2] in ("미만", "보다 싼", "보다 저렴"))
        cut(m)
    elif m := re.search(rf"{AMOUNT}[을를]?\s*(이상|부터|넘|초과|보다 비싼)[가-힣]*", text):
        cond.low = to_won(m[1]) + (m[2] in ("넘", "초과", "보다 비싼"))
        cut(m)

    if m := re.search(r"(?:가장|제일)\s*(비싼|싼|저렴한|값싼)|(최고가|최저가)", text):
        cond.order = "비싼" if (m[1] or m[2]) in ("비싼", "최고가") else "싼"
        cut(m)
    return cond


def strip_asking(text: str) -> str:
    """'패딩 있어요?', '바지는 얼마예요?'에서 묻는 말을 떼어 '패딩', '바지'만 남긴다."""
    return " ".join(re.sub(r"[?!.]+(?=\s|$)", " ", re.sub(ASKING, "", text.strip())).split())


def content_words(text: str) -> list[str]:
    """질문에서 찾는 데 도움이 되는 단어만 남긴다. 조사(은, 는, 이, 가 ...)는 뗀다."""
    words = []
    for word in re.findall(r"[0-9A-Za-z가-힣+%.-]+", text):
        if word in STOPWORDS:
            continue
        stem = re.sub(PARTICLES, "", word)
        words.append(stem if len(stem) >= 2 else word)
    return words


def keyword_scores(words: list[str], products: dict[str, dict]) -> dict[str, float]:
    """글자 점수(0~1). 여러 상품에 나오는 흔한 단어일수록 적게 센다."""
    words = [w.lower() for w in words if len(w) >= 2]  # 한 글자는 엉뚱한 단어에 걸린다 (원 → 원목)
    weight = {}
    for w in words:
        count = sum(w in p["name"] or w in p["body"] for p in products.values())
        weight[w] = math.log((len(products) + 1) / (count + 1))
    total = sum(weight.values()) or 1
    return {
        pid: sum(v * (1 if w in p["name"] else BODY_SCORE if w in p["body"] else 0) for w, v in weight.items()) / total
        for pid, p in products.items()
    }


def vector_scores(conn, text: str, pids: list[str]) -> dict[str, float]:
    """뜻 점수(0~1). 상품마다 가장 가까운 조각을 보고, 고른 상품 안에서 가장 가까우면 1, 가장 멀면 0이다."""
    marks = ",".join("?" * len(pids))
    rows = conn.execute(
        f"""SELECT c.product_id, min(v.distance)
            FROM (SELECT rowid, distance FROM chunks_vec
                  WHERE embedding MATCH ? AND k = 4096
                    AND rowid IN (SELECT id FROM chunks WHERE product_id IN ({marks}))) v
            JOIN chunks c ON c.id = v.rowid
            GROUP BY c.product_id""",
        [embed([text], "query: ")[0].tobytes(), *pids],
    ).fetchall()
    if not rows:
        raise RuntimeError("조각 벡터가 없습니다. 먼저 python db/load_vectors.py 를 실행하세요.")
    near, far = min(d for _, d in rows), max(d for _, d in rows)
    return {pid: (far - d) / ((far - near) or 1) for pid, d in rows}


def load_products(conn) -> dict[str, dict]:
    """모든 상품의 이름, 카테고리, 가격, 조각 글을 읽는다."""
    rows = conn.execute(
        """SELECT p.id, p.sku, p.name, p.category, p.price, group_concat(c.body, ' ')
           FROM products p JOIN chunks c ON c.product_id = p.id GROUP BY p.id"""
    )
    keys = ("sku", "name", "category", "price", "body")
    products = {pid: dict(zip(keys, values)) for pid, *values in rows}
    for p in products.values():
        p["name"], p["body"] = p["name"].lower(), p["body"].lower()
    return products


def pick_by_condition(conn, cond: Condition, words: list[str]) -> list[str]:
    """가격 조건에 맞는 상품 ID를 SQL로 고른다. 질문이 카테고리 이름으로 끝나면 카테고리도 거른다."""
    high = min(cond.high, 10**12)
    sql, params = "SELECT id FROM products WHERE price BETWEEN ? AND ?", [cond.low, high]
    has_condition = cond.order or cond.low > 0 or high < 10**12
    category = CATEGORY_WORDS.get(words[-1]) if words and has_condition else None
    if category:
        found = conn.execute(sql + " AND category = ?", [*params, category]).fetchall()
        if found:
            return [pid for (pid,) in found]
    return [pid for (pid,) in conn.execute(sql, params)]


def sort_by_price(ranked: list[str], cond: Condition, words: list[str], products: dict[str, dict]) -> list[str]:
    """'가장 싼/비싼 ○○'이면 ○○에 해당하는 상품을 가격 순서로 맨 앞에 놓는다."""
    if not words or words[-1] in CATEGORY_WORDS:  # 찾는 물건을 말하지 않았거나 카테고리로 걸렀으면 전체
        target = ranked
    else:  # 이름에 그 물건이 들어 있는 상품, 없으면 가장 관련 있는 3개
        target = [pid for pid in ranked if words[-1].lower() in products[pid]["name"]] or ranked[:3]
    target = sorted(target, key=lambda pid: products[pid]["price"], reverse=cond.order == "비싼")
    return target + [pid for pid in ranked if pid not in target]


def search(query: str, k: int = 5) -> list[str]:
    """조건에 맞는 상품 중 질문과 관련 있는 순서로 k개를 돌려준다. 조건에 맞는 상품이 없으면 빈 목록이다."""
    cond = read_condition(query)
    text = strip_asking(cond.rest) or query
    words = content_words(text)
    with closing(connect()) as conn:
        products = load_products(conn)
        pids = pick_by_condition(conn, cond, words)
        if not pids:
            return []
        meaning = vector_scores(conn, text, pids)
    letters = keyword_scores(words, products)

    def score(pid: str) -> float:
        return (1 - KEYWORD_WEIGHT) * meaning[pid] + KEYWORD_WEIGHT * letters[pid]

    ranked = sorted(meaning, key=score, reverse=True)
    if cond.order:
        ranked = sort_by_price(ranked, cond, words, products)
    codes = {a.upper() + "-" + b for a, b in re.findall(r"([A-Za-z]{2})-?(\d{4})", query)}
    ranked.sort(key=lambda pid: products[pid]["sku"] not in codes)  # 상품 코드가 맞으면 맨 앞으로
    return ranked[:k]
