"""LLM에게 글을 보내고 답을 받는다.

- 기본: 해커톤 LLM API를 부른다. 키는 .env 파일에 LLM_API_KEY=... 로 적는다. (.env는 Git에 올리지 않는다)
- LLM_CLI=claude 로 두면 `claude -p`, LLM_CLI=codex 로 두면 `codex exec`를 부른다.
- FAKE_LLM=1 로 두면 LLM을 부르지 않고 규칙대로 가짜 답을 만든다. 돈과 시간이 들지 않아 흐름 확인용으로 쓴다.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import requests

ENV_FILE = Path(__file__).resolve().parent / ".env"
API_URL = "https://hackathon.jitda.io/llm/v1/chat/completions"
API_MODEL = "jitda-chat"
TIMEOUT = 180  # 답을 기다리는 최대 시간(초)


def fake_answer(prompt: str) -> str:
    """프롬프트에 들어 있는 첫 번째 근거를 그대로 옮겨 답하는 가짜 LLM."""
    m = re.search(r"\[(P\d{3})\] (.+)", prompt)
    if not m:
        return "자료에서 찾을 수 없습니다."
    return f"{m.group(2)[:80]} [{m.group(1)}]"


def api_key() -> str:
    """환경 변수나 .env 파일에서 API 키를 읽는다."""
    key = os.environ.get("LLM_API_KEY", "")
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "LLM_API_KEY":
                key = value.strip().strip("\"'")
    if not key:
        raise RuntimeError("LLM_API_KEY가 없습니다. .env 파일에 LLM_API_KEY=키 를 적으세요.")
    return key


def ask_api(prompt: str, system: str | None) -> str:
    """해커톤 LLM API에 보내고 답을 받는다."""
    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": prompt})
    res = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {api_key()}"},
        json={"model": API_MODEL, "messages": messages},
        timeout=TIMEOUT,
    )
    res.raise_for_status()
    return res.json()["choices"][0]["message"]["content"].strip()


def ask_cli(name: str, prompt: str) -> str:
    """claude 또는 codex 명령에 보내고 답을 받는다."""
    path = shutil.which(name)  # Windows의 claude.cmd 도 찾는다
    if path is None:
        raise RuntimeError(f"{name} 명령을 찾을 수 없습니다. 먼저 설치하고 로그인하세요.")
    args = ["exec", "-"] if name == "codex" else ["-p"]
    # 프롬프트는 표준 입력으로 보낸다. Windows에서 여러 줄 글이 잘리거나 한글이 깨지지 않게 하려는 것이다.
    result = subprocess.run(
        [path, *args], input=prompt, capture_output=True, encoding="utf-8", timeout=TIMEOUT, check=True
    )
    return result.stdout.strip()


def ask(prompt: str, system: str | None = None) -> str:
    """프롬프트를 LLM에 보내고 답 글자를 돌려준다."""
    full = f"{system}\n\n{prompt}" if system else prompt
    if os.environ.get("FAKE_LLM") == "1":
        return fake_answer(full)
    cli = os.environ.get("LLM_CLI")
    if cli in ("claude", "codex"):
        return ask_cli(cli, full)
    return ask_api(prompt, system)
