"""Live check of task 314 (slice deep-research-agent): the real Gemini Deep Research agent in a topic.

The app `scripts/live_deep_app.py` runs under uvicorn as a subprocess (local storage, the fixed person of
local mode, the real model on Vertex `eu`, the real agent with THINKHOW_GEMINI_API_KEY — taken from
GEMINI_API_KEY of this server when unset). Steps of the contract's Exit criterion, each checked in code:
  (1) a new topic, a request to research → the agent's plan and the consent question; deep_pending.json has a
      plan_id; the plan (Planned.text) has more Cyrillic than Latin letters;
  (2) a change → a new plan, another plan_id;
  (3) «так» → the answer comes while the research runs (its state is Running); deep_running.json has the id;
      the page has #researching;
  (4) one more turn → an ordinary answer while the research runs;
  (8) a second topic asking for the deepest research → «так» → `deepest: true` in deep_running.json;
  (5) the server stopped and started again (a new process);
  (6) `/research` polled until delivered == 1 (at most 60 minutes);
  (7) the page after the reload holds the report with a link to a real address, no #researching, and
      research.json has the `deep` entry with that text; for (8) the same, and `agent` of its
      `deep_research_finished` line is the Max agent; the Max plan's items and the report's headings are
      printed side by side (read by a person, not checked).
The time of every step, ~1 500 characters of every report, the usage of every `deep_research_finished` line
and its price by the rates of the spike's README §2 go to the output.

Run: `uv run python scripts/live_deep_research.py`; the output goes to
.engine/artifacts/314/live-deep-research.txt (and to the screen). Exit 1 on any FAIL.
"""

import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from thinkhow.platform.research import AGENT_MAX, GeminiResearcher, Running  # noqa: E402

OUT = ROOT / ".engine" / "artifacts" / "314" / "live-deep-research.txt"
UID = "local-owner"
OPENER = (
    "Я думаю відкрити невелику кав'ярню у Львові. Досліди, будь ласка, глибоко ринок: скільки там кав'ярень "
    "і які середні чеки."
)
CHANGE = "Не треба про середні чеки, додай, які кав'ярні там найпопулярніші і чому."
YES = "Так, запускай."
MEANWHILE = "Поки дослідження йде: як мені думати, чи мені взагалі варто братися за кав'ярню?"
DEEPEST = (
    "Я хочу зрозуміти, як працюють платформи для фрилансерів у Європі. Досліди якнайглибше, максимально "
    "детально: які є платформи, скільки беруть комісії і як вибирають виконавців."
)
POLL_S = 20.0
LIMIT_S = 60 * 60.0
# The rates of the spike's README §2 (aistudio.google.com/docs/pricing, read 2026-11-18), USD a token or query
IN_LOW, IN_HIGH, OUT_LOW, OUT_HIGH, CACHED, SEARCH = 2e-6, 4e-6, 12e-6, 18e-6, 0.2e-6, 0.014


class Run:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.failed: list[str] = []
        self.t0 = time.monotonic()

    def say(self, text: str) -> None:
        print(text, flush=True)
        self.lines.append(text)

    def check(self, ok: bool, what: str) -> bool:
        self.say(f"  [{'PASS' if ok else 'FAIL'}] {what}")
        if not ok:
            self.failed.append(what)
        return ok

    def step(self, name: str) -> float:
        self.say(f"\n=== {name} (t+{time.monotonic() - self.t0:.0f} с) ===")
        return time.monotonic()

    def took(self, since: float) -> None:
        self.say(f"  час кроку: {time.monotonic() - since:.1f} с")


class Server:
    """uvicorn with the live app on a free port; its stdout (the journal lines) into a file per process."""

    def __init__(self, data: Path, logs: Path, env: dict[str, str]) -> None:
        self.data, self.logs, self.env = data, logs, env
        self.proc: subprocess.Popen[bytes] | None = None
        self.n = 0
        self.port = 0

    def start(self) -> None:
        self.n += 1
        self.port = _free_port()
        log = (self.logs / f"server-{self.n}.log").open("wb")
        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "--factory",
            "scripts.live_deep_app:build",
            "--port",
            str(self.port),
        ]
        self.proc = subprocess.Popen(cmd, cwd=ROOT, env=self.env, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                httpx.get(self.url("/"), timeout=2)
                return
            except httpx.HTTPError:
                time.sleep(0.5)
        raise SystemExit(f"the server did not start: {self.logs / f'server-{self.n}.log'}")

    def stop(self) -> None:
        if self.proc is not None:
            self.proc.send_signal(signal.SIGINT)
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def journal(self, event: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        for file in sorted(self.logs.glob("server-*.log")):
            for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
                if f'"event": "{event}"' in line:
                    try:
                        found.append(json.loads(line))
                    except ValueError:
                        continue
        return found


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def topic_file(data: Path, topic: str, name: str) -> Any:
    path = data / "users" / UID / topic / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def new_topic(server: Server, title: str) -> str:
    got = httpx.post(server.url("/topics"), data={"title": title}, follow_redirects=False, timeout=30)
    return got.headers["location"].rsplit("/", 1)[1]


def say(server: Server, topic: str, text: str) -> tuple[str, str]:
    """One turn through `/reply`: the answer's text and the stream's last event."""
    body = httpx.post(
        server.url(f"/topics/{UID}/{topic}/reply"), data={"text": text}, timeout=httpx.Timeout(600.0)
    ).text
    shown, last = [], ""
    for block in body.split("\n\n"):
        event = re.search(r"^event: (\w+)", block, re.M)
        data = re.search(r"^data: (.*)$", block, re.M)
        if not event:
            continue
        last = event.group(1)
        if last == "delta" and data:
            shown.append(json.loads(data.group(1))["text"])
    return "".join(shown), last


def page(server: Server, topic: str) -> str:
    got = httpx.get(server.url(f"/topics/{UID}/{topic}"), timeout=60)
    if got.status_code != 200:  # a redirect or an error page is not the topic page
        return f"<!-- status {got.status_code} -->"
    return got.text


def research(server: Server, topic: str) -> dict[str, Any]:
    got = httpx.get(server.url(f"/topics/{UID}/{topic}/research"), timeout=300)
    result: dict[str, Any] = got.json()
    return result


def letters(text: str) -> tuple[int, int]:
    cyr = sum(1 for c in text if "Ѐ" <= c <= "ӿ")
    lat = sum(1 for c in text if c.isascii() and c.isalpha())
    return cyr, lat


def price(usage: dict[str, Any]) -> str:
    """The USD range of one research by the README rates (≤200k a prompt low, over it high)."""
    inp = int(usage.get("total_input_tokens") or 0)
    cached = int(usage.get("total_cached_tokens") or 0)
    out = int(usage.get("total_output_tokens") or 0) + int(usage.get("total_thought_tokens") or 0)
    searches = sum(int(g.get("count") or 0) for g in usage.get("grounding_tool_count") or [])
    fresh = max(inp - cached, 0)
    low = fresh * IN_LOW + cached * CACHED + out * OUT_LOW + searches * SEARCH
    high = fresh * IN_HIGH + cached * CACHED + out * OUT_HIGH + searches * SEARCH
    return (
        f"≈ ${low:.2f}–{high:.2f} (input {inp}, cached {cached}, output+thought {out}, searches {searches})"
    )


def propose_and_agree(run: Run, server: Server, data: Path, topic: str, opener: str) -> dict[str, Any]:
    """A request to research → the proposal → «так»: the pending proposal as it was before the yes."""
    started = time.monotonic()
    shown, last = say(server, topic, opener)
    run.say(f"> людина: {opener}\n< ThinkHow:\n{shown}")
    waiting = topic_file(data, topic, "deep_pending.json") or {}
    run.check(last == "answered" and bool(waiting.get("pending", {}).get("plan_id")), "пропозиція з plan_id")
    run.took(started)
    started = time.monotonic()
    shown, last = say(server, topic, YES)
    run.say(f"> людина: {YES}\n< ThinkHow:\n{shown}")
    run.check(last == "answered", "відповідь на «так» записана")
    run.took(started)
    return waiting


def main() -> None:
    env = dict(os.environ)
    env.setdefault("THINKHOW_GEMINI_API_KEY", env.get("GEMINI_API_KEY", ""))
    if not env["THINKHOW_GEMINI_API_KEY"]:
        raise SystemExit("set THINKHOW_GEMINI_API_KEY (or GEMINI_API_KEY)")
    work = Path(tempfile.mkdtemp(prefix="thinkhow-314-"))
    data, logs = work / "data", work / "logs"
    logs.mkdir(parents=True)
    env |= {"THINKHOW_LOCAL": "true", "THINKHOW_LOCAL_DIR": str(data), "PYTHONPATH": str(ROOT / "src")}
    env.pop("K_SERVICE", None)
    server = Server(data, logs, env)
    run = Run()
    run.say(f"Жива перевірка 314 (deep-research-agent), {time.strftime('%Y-%m-%d %H:%M:%S %Z')}, тека {work}")
    from google import genai

    probe = GeminiResearcher(genai.Client(api_key=env["THINKHOW_GEMINI_API_KEY"]), lambda url: url)
    server.start()
    try:
        chosen = httpx.post(server.url("/language"), data={"code": "uk-UA"}, timeout=30)
        if not run.check(chosen.status_code == 303, f"мову обрано (uk-UA): {chosen.status_code}"):
            raise SystemExit(1)
        first, second = steps_one_to_four(run, server, data, probe)
        step_eight_start(run, server, data, second)
        started = run.step("(5) сервер зупинено і запущено знову")
        server.stop()
        server.start()
        run.check(server.n == 2, f"новий процес uvicorn (#{server.n})")
        run.took(started)
        for topic, deepest in ((first, False), (second, True)):
            deliver(run, server, data, topic, deepest)
    finally:
        server.stop()
    usage_lines(run, server)
    run.say(f"\nПідсумок: {'усе PASS' if not run.failed else 'FAIL: ' + '; '.join(run.failed)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(run.lines) + "\n", encoding="utf-8")
    sys.exit(1 if run.failed else 0)


def steps_one_to_four(run: Run, server: Server, data: Path, probe: GeminiResearcher) -> tuple[str, str]:
    first = new_topic(server, "Кав'ярня у Львові")
    started = run.step("(1) нова тема, прохання дослідити")
    shown, last = say(server, first, OPENER)
    run.say(f"> людина: {OPENER}\n< ThinkHow:\n{shown}")
    one = topic_file(data, first, "deep_pending.json") or {}
    plan = one.get("pending", {}).get("plan", "")
    run.check(last == "answered", "відповідь записана")
    run.check(bool(one.get("pending", {}).get("plan_id")), "deep_pending.json має plan_id")
    run.check(bool(plan) and plan in shown, "відповідь містить план агента")
    cyr, lat = letters(plan)
    run.check(cyr > lat, f"план мовою людини: кириличних {cyr} > латинських {lat}")
    run.took(started)

    started = run.step("(2) правка")
    shown, last = say(server, first, CHANGE)
    run.say(f"> людина: {CHANGE}\n< ThinkHow:\n{shown}")
    two = topic_file(data, first, "deep_pending.json") or {}
    run.check(last == "answered", "відповідь записана")
    new_id = two.get("pending", {}).get("plan_id")
    run.check(bool(new_id) and new_id != one.get("pending", {}).get("plan_id"), "новий план, інший plan_id")
    run.took(started)

    started = run.step("(3) «так»")
    shown, last = say(server, first, YES)
    run.say(f"> людина: {YES}\n< ThinkHow:\n{shown}")
    run.check(last == "answered", "відповідь на «так» прийшла")
    running = topic_file(data, first, "deep_running.json") or {"researches": []}
    ids = [r["id"] for r in running["researches"]]
    run.check(len(ids) == 1, f"deep_running.json має id: {ids}")
    run.check(bool(ids) and isinstance(probe.state(ids[0]), Running), "стан дослідження — Running")
    run.check('id="researching"' in page(server, first), "сторінка теми має #researching")
    run.took(started)

    started = run.step("(4) ще одна репліка, поки дослідження йде")
    shown, last = say(server, first, MEANWHILE)
    run.say(f"> людина: {MEANWHILE}\n< ThinkHow:\n{shown}")
    run.check(last == "answered" and bool(shown.strip()), "звичайна відповідь записана")
    still = topic_file(data, first, "deep_running.json") or {"researches": []}
    run.check([r["id"] for r in still["researches"]] == ids, "дослідження далі в deep_running.json")
    run.took(started)
    second = new_topic(server, "Платформи фрилансу")
    return first, second


def step_eight_start(run: Run, server: Server, data: Path, topic: str) -> None:
    started = run.step("(8) друга тема: якнайглибше → «так»")
    waiting = propose_and_agree(run, server, data, topic, DEEPEST)
    run.check(waiting.get("pending", {}).get("deepest") is True, "у пропозиції deepest: true")
    running = topic_file(data, topic, "deep_running.json") or {"researches": []}
    run.check([r["deepest"] for r in running["researches"]] == [True], "deepest: true у deep_running.json")
    run.say("  план, погоджений для Max:\n" + waiting.get("pending", {}).get("plan", ""))
    run.took(started)


def deliver(run: Run, server: Server, data: Path, topic: str, deepest: bool) -> None:
    name = "(8) Max" if deepest else "(6)–(7)"
    started = run.step(f"{name}: опитування /research до доставки, тема {topic}")
    running = topic_file(data, topic, "deep_running.json") or {"researches": []}
    rid = running["researches"][0]["id"] if running["researches"] else ""
    last: dict[str, Any] = {}
    delivered = False
    while time.monotonic() - started < LIMIT_S:
        try:
            last = research(server, topic)
        except httpx.HTTPError as exc:
            last = {"error": type(exc).__name__}
        if last.get("delivered", 0) >= 1:
            delivered = True
            break
        time.sleep(POLL_S)
    run.check(delivered, f"delivered == 1 за {time.monotonic() - started:.0f} с (остання відповідь {last})")
    run.took(started)
    if not delivered:
        return
    started = run.step(f"{'(8)' if deepest else '(7)'} сторінка після перезавантаження, тема {topic}")
    html = page(server, topic)
    entries = (topic_file(data, topic, "research.json") or {"entries": []})["entries"]
    deep = [e for e in entries if e["depth"] == "deep"]
    report = deep[-1]["report"] if deep else ""
    real = re.findall(r'<a href="(https://[^"]+)"', html)
    real = [u for u in real if "vertexaisearch" not in u]
    run.check(bool(deep) and bool(report), "research.json має запис deep зі звітом")
    run.check(bool(report) and _escaped_start(report) in html, "сторінка містить репліку зі звітом")
    run.check(bool(real), f"щонайменше одне посилання не на vertexaisearch ({len(real)})")
    run.check('id="researching"' not in html, "#researching немає")
    run.say("  уривок звіту:\n" + report[:1500])
    finished = [line for line in server.journal("deep_research_finished") if line.get("id") == rid]
    if deepest:
        run.check(any(line.get("agent") == AGENT_MAX for line in finished), f"agent == {AGENT_MAX}")
        heads = [line for line in report.splitlines() if line.startswith("#")]
        run.say("  заголовки звіту Max (поруч із планом вище; судить людина):\n" + "\n".join(heads[:30]))
    run.took(started)


def _escaped_start(report: str) -> str:
    """A run of plain words of the report (no markup, nothing the page escapes) to find it on the page."""
    found = re.search(r"[^\W\d_][\w ]{24,}", report)
    return found.group(0)[:40] if found else report[:20]


def usage_lines(run: Run, server: Server) -> None:
    run.step("usage і ціна (deep_research_finished)")
    for line in server.journal("deep_research_finished"):
        usage = line.get("usage") or {}
        created, updated = line.get("created"), line.get("updated")
        run.say(f"- {line.get('id')} {line.get('agent')} {line.get('status')} {created} → {updated}")
        if isinstance(usage, dict) and usage:
            run.say(f"  {price(usage)}")


if __name__ == "__main__":
    main()
