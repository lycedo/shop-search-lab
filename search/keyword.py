"""글자로 찾는 검색. 질문의 단어가 글에 그대로 들어 있는지 SQL LIKE로 본다. (미션 2)

먼저 python db/load_chunks.py 로 조각을 넣어 두어야 한다.

단어마다 점수를 매겨 더한다.
- 상품 이름이나 상품 코드에 들어 있으면 2점
- 상세 페이지 조각에 들어 있으면 1점
"""

from contextlib import closing

from db.connect import connect


def like_pattern(word: str) -> str:
    """단어가 어디에 있든 찾는 LIKE 무늬. %와 _는 특별한 뜻이 없는 보통 글자로 바꾼다."""
    for ch in "\\%_":
        word = word.replace(ch, "\\" + ch)
    return f"%{word}%"


def search(query: str, k: int = 5) -> list[str]:
    """질문의 단어가 많이 들어 있는 상품부터 k개를 돌려준다. 하나도 없으면 빈 목록이다."""
    words = query.split()
    if not words:
        return []
    # ?1, ?2 ... 는 단어 번호다. max()는 상품의 여러 조각 중 하나라도 맞으면 1이 된다.
    score = " + ".join(
        rf"2 * max((p.sku || ' ' || p.name) LIKE ?{i} ESCAPE '\') + max(c.body LIKE ?{i} ESCAPE '\')"
        for i in range(1, len(words) + 1)
    )
    sql = f"""SELECT p.id, {score} AS score
              FROM products p JOIN chunks c ON c.product_id = p.id
              GROUP BY p.id
              HAVING score > 0
              ORDER BY score DESC, p.id
              LIMIT {int(k)}"""
    with closing(connect()) as conn:
        rows = conn.execute(sql, [like_pattern(w) for w in words]).fetchall()
    return [pid for pid, _ in rows]
