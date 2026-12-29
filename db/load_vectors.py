"""chunks 표의 조각을 벡터로 바꿔 chunks_vec 표에 넣는다. (미션 3)

사용법: python db/load_vectors.py

이미 벡터가 있는 조각은 다시 만들지 않는다.
처음부터 다시 만들려면 python db/load_chunks.py 를 먼저 실행한다. (벡터 표도 함께 비운다)
처음 한 번은 임베딩 모델(약 470MB)을 내려받는다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.connect import connect  # noqa: E402
from search.vector import embed  # noqa: E402


def main() -> None:
    conn = connect()
    todo = conn.execute("SELECT id, body FROM chunks WHERE id NOT IN (SELECT rowid FROM chunks_vec)").fetchall()
    if todo:
        vectors = embed([body for _, body in todo], "passage: ")
        with conn:
            conn.executemany(
                "INSERT INTO chunks_vec (rowid, embedding) VALUES (?, ?)",
                [(chunk_id, v.tobytes()) for (chunk_id, _), v in zip(todo, vectors)],
            )
    total = conn.execute("SELECT count(*) FROM chunks_vec").fetchone()[0]
    print(f"벡터 {len(todo)}개를 새로 만들었습니다. 모두 {total}개가 들어 있습니다.")


if __name__ == "__main__":
    main()
