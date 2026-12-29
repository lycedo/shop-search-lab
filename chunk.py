"""상세 페이지를 LLM에게 보내 검색용 조각으로 자른다. (미션 1)

사용법: python chunk.py
        FAKE_LLM=1 python chunk.py   # LLM 없이 흐름만 확인 (PowerShell: $env:FAKE_LLM="1")

1. 상품을 몇 개씩 묶고, 묶음 몇 개를 동시에 LLM에게 보낸다.
2. 받은 조각이 규칙을 지켰는지 검사한다. (원문 그대로인가, 빠진 문장은 없나 ...)
3. 검사를 통과한 상품만 data/chunks.json에 저장한다.

이미 저장된 상품은 LLM을 다시 부르지 않는다. 실패한 상품만 다시 하려면 한 번 더 실행하면 된다.
가짜 LLM의 결과는 진짜와 섞이지 않게 data/chunks_fake.json에 따로 저장한다.
"""

import csv
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from llm import ask

ROOT = Path(__file__).resolve().parent
FAKE = os.environ.get("FAKE_LLM") == "1"
OUT = ROOT / "data" / ("chunks_fake.json" if FAKE else "chunks.json")
BATCH = 6  # 한 번에 보내는 상품 수
WORKERS = 4  # 동시에 보내는 묶음 수
MAX_LEN = 400  # 조각 하나의 최대 글자 수 (머리말 포함)
SKIP = "배송과 교환"  # 상품 고유의 정보가 아니라서 빼는 구역

RULES = f"""너는 쇼핑몰 상세 페이지를 검색용 조각으로 자르는 일을 한다. 아래 규칙을 지켜라.

- 뜻이 한 덩어리인 단위로 나눈다. 서로 다른 ## 구역의 내용은 한 조각에 섞지 않는다.
- 한 조각은 머리말을 포함해 {MAX_LEN}자를 넘지 않는다.
- 원문 문장을 바꾸거나 요약하지 말고 그대로 옮긴다. 빠뜨리는 문장도 없어야 한다.
- "{SKIP}" 구역과 맨 위의 상품 코드·카테고리·가격 목록은 조각으로 만들지 않는다.
- 조각의 body 맨 앞에는 상품마다 적어 둔 머리말을 그대로 붙이고 한 칸 띄운다.
- section에는 그 내용이 있던 ## 구역 이름을 적는다.
- 도구를 쓰지 말고, 설명 없이 JSON 배열로만 답한다. 형식:
[{{"product_id": "P001", "section": "상품 소개", "body": "[린넨 와이드 팬츠 · 의류 · 39,000원] ..."}}]"""


def load_products() -> dict[str, dict]:
    """상품마다 머리말(header)과 상세 페이지 원문(page)을 모은다."""
    products = {}
    with open(ROOT / "data" / "products.csv", encoding="utf-8") as f:
        for p in csv.DictReader(f):
            page = (ROOT / "data" / "pages" / f"{p['id']}.md").read_text(encoding="utf-8")
            header = f"[{p['name']} · {p['category']} · {int(p['price']):,}원]"
            products[p["id"]] = {"header": header, "page": page}
    return products


def sections(page: str) -> dict[str, str]:
    """상세 페이지를 {구역 이름: 내용}으로 나눈다. 배송 안내는 뺀다."""
    result = {}
    for block in page.split("\n## ")[1:]:
        title, _, body = block.partition("\n")
        if title.strip() != SKIP:
            result[title.strip()] = body.strip()
    return result


def clean(text: str) -> str:
    """목록 기호와 줄바꿈 차이를 없애 글 내용만 비교할 수 있게 한다."""
    return " ".join(re.sub(r"^\s*- ", "", text, flags=re.M).split())


def sentences(text: str) -> list[str]:
    """글을 문장으로 나눈다. 1.2kg 같은 소수점에서는 나누지 않는다."""
    return [s for s in re.split(r"(?<=[.!?])\s+", clean(text)) if s]


def build_prompt(batch: dict[str, dict]) -> str:
    """상품 몇 개의 머리말과 원문을 프롬프트 하나로 만든다."""
    pages = [f"=== {pid}\n머리말: {p['header']}\n\n{p['page']}" for pid, p in batch.items()]
    return RULES + "\n\n" + "\n\n".join(pages)


def fake_reply(batch: dict[str, dict]) -> str:
    """LLM 대신 ## 구역마다 잘라 같은 형식(JSON)으로 답한다."""
    return json.dumps(
        [
            {"product_id": pid, "section": title, "body": f"{p['header']} {clean(body)}"}
            for pid, p in batch.items()
            for title, body in sections(p["page"]).items()
        ],
        ensure_ascii=False,
    )


def parse(reply: str) -> list[dict]:
    """답에서 JSON 배열만 꺼낸다. 앞뒤에 ```json 같은 글이 붙어도 된다."""
    start, end = reply.find("["), reply.rfind("]")
    if start < 0 or end < start:
        raise ValueError(f"답에 JSON이 없음: {reply[:60]}")
    chunks = json.loads(reply[start : end + 1])
    return [{key: str(c[key]).strip() for key in ("product_id", "section", "body")} for c in chunks]


def find_problems(product: dict, chunks: list[dict]) -> list[str]:
    """상품 하나의 조각이 규칙을 어긴 곳을 찾는다. 빈 목록이면 통과다."""
    if not chunks:
        return ["조각이 없음"]
    problems = []
    originals = {title: sentences(body) for title, body in sections(product["page"]).items()}
    used = set()
    for c in chunks:
        if len(c["body"]) > MAX_LEN:
            problems.append(f"{len(c['body'])}자로 너무 김")
        if not c["body"].startswith(product["header"]):
            problems.append(f"머리말이 다름: {c['body'][:40]}")
            continue
        for s in sentences(c["body"].removeprefix(product["header"])):
            if s in originals.get(c["section"], []):
                used.add(s)
            else:
                problems.append(f"'{c['section']}' 구역 원문에 없는 문장: {s[:40]}")
    problems += [f"빠진 문장: {s[:40]}" for body in originals.values() for s in body if s not in used]
    return problems


def cut(batch: dict[str, dict]) -> list[dict]:
    """상품 묶음 하나를 LLM에게 보내 조각을 받는다."""
    return parse(fake_reply(batch) if FAKE else ask(build_prompt(batch)))


def save(chunks: list[dict]) -> None:
    """상품 ID 순서로 저장한다."""
    chunks.sort(key=lambda c: c["product_id"])
    OUT.write_text(json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    products = load_products()
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    finished = {c["product_id"] for c in done}
    todo = [pid for pid in products if pid not in finished]
    batches = [{pid: products[pid] for pid in todo[i : i + BATCH]} for i in range(0, len(todo), BATCH)]
    print(f"이미 자른 상품 {len(finished)}개, 새로 자를 상품 {len(todo)}개 (묶음 {len(batches)}개)")

    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {pool.submit(cut, batch): batch for batch in batches}
        for job in as_completed(jobs):
            batch = jobs[job]
            try:
                chunks = job.result()
            except Exception as e:  # 묶음 하나가 실패해도 나머지는 계속한다
                print(f"  실패 {', '.join(batch)}: {e}")
                continue
            for pid, product in batch.items():
                mine = [c for c in chunks if c["product_id"] == pid]
                problems = find_problems(product, mine)
                if problems:
                    print(f"  다시 필요 {pid}: {' / '.join(problems[:3])}")
                else:
                    done += mine
            save(done)  # 중간에 멈춰도 끝난 묶음은 남는다

    missing = [pid for pid in products if pid not in {c["product_id"] for c in done}]
    print(f"\n조각 {len(done)}개, 상품 {len(products) - len(missing)}/{len(products)}개 → {OUT.relative_to(ROOT)}")
    if done:
        lengths = [len(c["body"]) for c in done]
        print(f"조각 길이: 평균 {sum(lengths) / len(lengths):.0f}자, 가장 긴 것 {max(lengths)}자")
    if missing:
        print(f"아직 못 자른 상품: {', '.join(missing)}\n한 번 더 실행하면 이 상품만 다시 자릅니다.")


if __name__ == "__main__":
    main()
