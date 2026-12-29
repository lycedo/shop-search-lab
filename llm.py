"""LLM에게 글을 보내고 답을 받는다.

- 기본(키 없음): Claude Code의 `claude -p` 명령을 부른다. (먼저 `claude`를 한 번 실행해 로그인해 둘 것)
- .env 파일에 LLM_API_KEY가 있으면 짓다 AI를 부른다. Claude에 로그인하지 않아도 된다.
- LLM_CLI=codex 로 두면 `codex exec`를, LLM_CLI=claude 로 두면 키가 있어도 `claude -p`를 부른다.
- FAKE_LLM=1 로 두면 LLM을 부르지 않고 규칙대로 가짜 답을 만든다. 돈과 시간이 들지 않아 흐름 확인용으로 쓴다.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
JITDA_URL = "https://hackathon.jitda.io/llm/v1/chat/completions"
JITDA_MODEL = "jitda-chat"


def read_api_key() -> str:
    """짓다 AI 키를 환경 변수나 .env 파일의 LLM_API_KEY에서 읽는다. 없으면 빈 글자를 돌려준다."""
    if os.environ.get("LLM_API_KEY"):
        return os.environ["LLM_API_KEY"].strip()
    env_file = ROOT / ".env"
    if not env_file.exists():
        return ""
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "LLM_API_KEY":
            return value.strip().strip("\"'")
    return ""


def ask_jitda(prompt: str, api_key: str) -> str:
    """짓다 AI에 프롬프트를 보내고 답 글자를 돌려준다."""
    res = requests.post(
        JITDA_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": JITDA_MODEL, "messages": [{"role": "user", "content": prompt}]},
        timeout=60,
    )
    if not res.ok:
        raise RuntimeError(f"짓다 AI 오류 {res.status_code}: {res.text[:300]}")
    return res.json()["choices"][0]["message"]["content"].strip()


def fake_answer(prompt: str) -> str:
    """프롬프트에 들어 있는 첫 번째 근거를 그대로 옮겨 답하는 가짜 LLM."""
    m = re.search(r"\[(P\d{3})\] (.+)", prompt)
    if not m:
        return "자료에서 찾을 수 없습니다."
    return f"{m.group(2)[:80]} [{m.group(1)}]"


def ask(prompt: str, system: str | None = None) -> str:
    """프롬프트를 LLM에 보내고 답 글자를 돌려준다."""
    if system:
        prompt = f"{system}\n\n{prompt}"
    if os.environ.get("FAKE_LLM") == "1":
        return fake_answer(prompt)
    api_key = read_api_key()
    if api_key and not os.environ.get("LLM_CLI"):
        return ask_jitda(prompt, api_key)
    if os.environ.get("LLM_CLI") == "codex":
        cmd = ["codex", "exec", "-"]
    else:
        cmd = ["claude", "-p"]
    path = shutil.which(cmd[0])  # Windows의 claude.cmd 도 찾는다
    if path is None:
        raise RuntimeError(f"{cmd[0]} 명령을 찾을 수 없습니다. 설치하고 로그인하거나 .env에 LLM_API_KEY를 적으세요.")
    # 프롬프트는 표준 입력으로 보낸다. Windows에서 여러 줄 글이 잘리거나 한글이 깨지지 않게 하려는 것이다.
    result = subprocess.run(
        [path, *cmd[1:]], input=prompt, capture_output=True, encoding="utf-8", timeout=180, check=True
    )
    return result.stdout.strip()
