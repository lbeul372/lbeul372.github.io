"""Collect our team's practice submissions from BOJ and publish them on the repo's `live` branch.

Reads each member's public status page (/status?user_id=..., no login needed): practice
submissions show there too. Keeps those on this contest's problems inside the practice window.

Runs in GitHub Actions (see .github/workflows/collect.yml). Standard library only.

Env:
  GITHUB_TOKEN, GITHUB_REPOSITORY   Provided by Actions (needs contents: write).
  PRACTICE     Optional: practice id to collect instead of the schedule entry running now.
  START        Optional with PRACTICE: practice start, "YYYY-MM-DDTHH:MM" KST.
  CONTEST      Optional with PRACTICE: contest id whose letters/problems to use.
  PROBLEMS,DUR Test only: problem ids (comma, letter order) and minutes, for a practice not in data.
  DRY          Test only: print the payload instead of publishing it.

Output (live branch file c<contest>.json):
  {"contest": 1488, "practice": 41, "start": "2026-12-19T13:00", "dur": 180,
   "members": [...], "runs": [[handle, probIdx, minute, ok], ...], "updated": unix}
"""
import base64
import html.parser
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLL = 60          # seconds between polls
EARLY = 25         # minutes before the start a run may begin waiting
LATE = 30          # minutes after the end a run still picks the practice up (late judging)
MAX_PAGES = 15     # safety cap per poll
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

AC = {"ac"}
WRONG = {"wa", "tle", "mle", "ole", "rte", "pe", "pac", "fail"}   # counted as a wrong try (+20)
IGNORED = {"ce", "del", "nojudge", "awaiting"}                     # not counted at all
# anything else (wait, compile, judging, rejudge...) = still pending, re-read next poll


def log(*a):
    print(datetime.now(KST).strftime("%H:%M:%S"), *a, flush=True)


class StatusParser(html.parser.HTMLParser):
    """Rows of #status-table: (id, user, problem, result_code, timestamp); next page href."""

    def __init__(self):
        super().__init__()
        self.rows, self.next = [], None
        self.cur, self.in_table = None, False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table" and a.get("id") == "status-table":
            self.in_table = True
        elif tag == "a" and a.get("id") == "next_page":
            self.next = a.get("href")
        if not self.in_table:
            return
        if tag == "tr" and (a.get("id") or "").startswith("solution-"):
            self.cur = {"id": int(a["id"].split("-")[1]), "user": None, "problem": None, "result": None, "ts": None}
        elif self.cur is not None:
            href = a.get("href") or ""
            if tag == "a" and href.startswith("/user/") and not self.cur["user"]:
                self.cur["user"] = href[len("/user/"):]
            elif tag == "a" and href.startswith("/problem/") and not self.cur["problem"]:
                self.cur["problem"] = int(href[len("/problem/"):].split("?")[0])
            elif tag == "span" and "result-text" in (a.get("class") or "") and not self.cur["result"]:
                cls = [c for c in a["class"].split() if c.startswith("result-") and c != "result-text"]
                self.cur["result"] = cls[0][len("result-"):] if cls else "unknown"
            elif a.get("data-timestamp"):
                self.cur["ts"] = int(a["data-timestamp"])

    def handle_endtag(self, tag):
        if tag == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None
        elif tag == "table" and self.in_table:
            self.in_table = False


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "ko-KR,ko;q=0.9",
        "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def write_live(repo, token, name, payload):
    """Put <name> on the repo's `live` branch via the contents API (Actions' own GITHUB_TOKEN).
    Not main, so GitHub Pages does not rebuild."""
    url = f"https://api.github.com/repos/{repo}/contents/{name}"
    hdr = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
           "User-Agent": "vsb-collector", "Content-Type": "application/json"}
    sha = None
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "?ref=live", headers=hdr), timeout=30) as r:
            sha = json.load(r)["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = {"message": f"live: {name}", "branch": "live",
            "content": base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()}
    if sha:
        body["sha"] = sha
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="PUT", headers=hdr)
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()


def main():
    data = json.load(open(os.path.join(ROOT, "data", "contests.json"), encoding="utf-8"))
    team = data["team"]
    members = set(team["members"])

    if os.environ.get("PRACTICE"):
        practice = int(os.environ["PRACTICE"])
        contest = os.environ["CONTEST"]
        start_s = os.environ["START"]
    else:
        # The schedule entry whose window (EARLY min before start .. LATE min after end) holds now;
        # matched by time, not date, so a practice that runs past midnight is still found.
        now = time.time()
        def window(s):
            t = datetime.strptime(s["start"], "%Y-%m-%dT%H:%M").replace(tzinfo=KST).timestamp()
            return t - EARLY * 60, t + data["contests"][str(s["contest"])]["dur"] * 60 + LATE * 60
        entry = next((s for s in data["schedule"] if window(s)[0] <= now <= window(s)[1]), None)
        if not entry:
            log("no practice running now")
            return
        practice, contest, start_s = entry["practice"], str(entry["contest"]), entry["start"]

    if os.environ.get("PROBLEMS"):   # test mode: a practice not in data (problem ids in letter order)
        sb = {"P": [int(x) for x in os.environ["PROBLEMS"].split(",")], "dur": int(os.environ["DUR"])}
    else:
        sb = data["contests"][str(contest)]
    pidx = {p: i for i, p in enumerate(sb["P"])}
    start = datetime.strptime(start_s, "%Y-%m-%dT%H:%M").replace(tzinfo=KST)
    t0, t1 = start.timestamp(), start.timestamp() + sb["dur"] * 60
    if time.time() < t0 - EARLY * 60:   # don't burn the job timeout waiting; a later cron run takes over
        log(f"too early: practice starts {start_s}")
        return

    dry = bool(os.environ.get("DRY"))   # print instead of publishing
    token, repo = ("", "") if dry else (os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"])
    log(f"practice {practice} contest {contest} start {start_s} dur {sb['dur']}m")

    final = {}        # submission id -> [handle, probIdx, minute, ok]
    last_written = None
    pending = set()

    while True:
        prev_pending, pending, pages = pending, set(), 0
        for member in team["members"]:
            page_url = f"https://www.acmicpc.net/status?user_id={member}"
            n = 0
            while page_url and n < MAX_PAGES:
                doc = fetch(page_url)
                n += 1
                if "status-table" not in doc:
                    log("status table missing for", member, "- blocked?")
                    sys.exit(1)
                p = StatusParser()
                p.feed(doc)
                stop = False
                for r in p.rows:
                    if r["ts"] is None or r["ts"] < t0:
                        stop = True
                        break
                    # Rows below a submission we already had final are known too, unless one was pending.
                    if r["id"] in final and not any(x < r["id"] for x in prev_pending):
                        stop = True
                        break
                    if r["ts"] >= t1 or r["user"] not in members or r["problem"] not in pidx:
                        continue
                    res = r["result"]
                    if res in AC or res in WRONG:
                        final[r["id"]] = [r["user"], pidx[r["problem"]], int((r["ts"] - t0) // 60), 1 if res in AC else 0]
                    elif res not in IGNORED:
                        pending.add(r["id"])
                if stop or not p.next:
                    break
                page_url = "https://www.acmicpc.net" + p.next
            pages += n

        runs = [final[k] for k in sorted(final)]
        payload = {"contest": int(contest), "practice": practice, "start": start_s, "dur": sb["dur"],
                   "members": team["members"], "runs": runs}
        if runs != last_written:
            payload["updated"] = int(time.time())
            if dry:
                print(json.dumps(payload))
            else:
                write_live(repo, token, f"c{contest}.json", payload)
            last_written = runs
            log(f"wrote {len(runs)} runs ({pages} page(s), {len(pending)} pending)")
        else:
            log(f"no change ({pages} page(s), {len(pending)} pending)")

        now = time.time()
        if now >= t1 + 120 and not pending:
            log("practice over")
            return
        time.sleep(POLL)


if __name__ == "__main__":
    main()
