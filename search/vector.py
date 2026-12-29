"""뜻으로 찾는 검색. 질문과 조각을 벡터로 바꿔 가까운 것을 찾는다. (미션 3)

먼저 python db/load_vectors.py 로 조각 벡터를 만들어 두어야 한다.
검색할 때 새로 만드는 벡터는 질문 하나뿐이다.
"""

from contextlib import closing
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

from db.connect import connect

MODEL = "dragonkue/multilingual-e5-small-ko"
CHUNKS_PER_PRODUCT = 10  # 한 상품의 조각이 여러 개 나와도 상품 k개를 채우도록 넉넉히 찾는다


@lru_cache(maxsize=1)
def load_model() -> SentenceTransformer:
    """임베딩 모델을 한 번만 읽어 두고 다시 쓴다."""
    return SentenceTransformer(MODEL)


def embed(texts: list[str], prefix: str) -> np.ndarray:
    """글을 숫자 384개짜리 벡터로 바꾼다. prefix는 문서면 'passage: ', 질문이면 'query: '이다."""
    vectors = load_model().encode([prefix + t for t in texts], normalize_embeddings=True)
    return vectors.astype("float32")


def search(query: str, k: int = 5) -> list[str]:
    """질문과 뜻이 가까운 조각을 찾아, 그 조각의 상품을 가까운 순서로 k개 돌려준다."""
    question = embed([query], "query: ")[0].tobytes()
    with closing(connect()) as conn:
        rows = conn.execute(
            """SELECT c.product_id
               FROM chunks_vec v JOIN chunks c ON c.id = v.rowid
               WHERE v.embedding MATCH ? AND k = ?
               ORDER BY v.distance""",
            (question, k * CHUNKS_PER_PRODUCT),
        ).fetchall()
    if not rows:
        raise RuntimeError("조각 벡터가 없습니다. 먼저 python db/load_vectors.py 를 실행하세요.")
    # 같은 상품은 가장 가까운 조각 하나만 남긴다
    return list(dict.fromkeys(pid for (pid,) in rows))[:k]
