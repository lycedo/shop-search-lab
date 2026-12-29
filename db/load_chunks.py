"""미션 1에서 만든 조각(data/chunks.json)을 chunks 표에 넣는다. (미션 2)

사용법: python db/load_chunks.py

여러 번 실행해도 된다. 실행할 때마다 chunks 표를 비우고 다시 넣는다.
조각이 바뀌면 예전 벡터는 맞지 않으므로 chunks_vec 표도 함께 비운다.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from db.connect import connect  # noqa: E402


def main() -> None:
    chunks = json.loads((ROOT / "data" / "chunks.json").read_text(encoding="utf-8"))
    conn = connect()
    with conn:
        conn.execute("DELETE FROM chunks_vec")
        conn.execute("DELETE FROM chunks")
        conn.executemany(
            "INSERT INTO chunks (id, product_id, section, body) VALUES (?, ?, ?, ?)",
            [(i, c["product_id"], c["section"], c["body"]) for i, c in enumerate(chunks, start=1)],
        )
    n_chunks, n_products = conn.execute("SELECT count(*), count(DISTINCT product_id) FROM chunks").fetchone()
    print(f"조각 {n_chunks}개(상품 {n_products}개)를 넣었습니다.")


if __name__ == "__main__":
    main()
