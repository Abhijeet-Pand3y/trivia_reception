"""Wedding reception trivia: "What did the couple answer?"

Views:  /screen (projector)  /play (guests' phones)  /host (live control)  /admin (build the quiz)
Run:    python server.py [--port 8080] [--host 0.0.0.0] [--public-url http://...] [--fresh]
"""
import argparse
import asyncio
import copy
import json
import random
import re
import secrets
import socket
import time
import unicodedata
from pathlib import Path

from aiohttp import WSMsgType, web

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
QUIZ_DIR = DATA / "quizzes"
MEDIA_DIR = DATA / "media"
STATE_FILE = DATA / "game_state.json"

MEDIA_KINDS = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".avif"},
    "video": {".mp4", ".webm", ".mov", ".m4v", ".ogv", ".mkv"},
    "audio": {".mp3", ".wav", ".ogg", ".m4a", ".aac", ".flac", ".opus", ".weba"},
}
QUESTION_TYPES = ("text", "choice", "couple", "truefalse", "number", "poll", "slide")
CHOICE_TYPES = ("choice", "couple", "truefalse", "poll")

DEFAULT_THEME = {
    "bg": "#fbf5ef",
    "surface": "#ffffff",
    "text": "#3d2c2e",
    "muted": "#8c7a76",
    "accent": "#b5657a",
    "accent2": "#c8a165",
    "headingFont": "Playfair Display",
    "bodyFont": "Lato",
    "scriptFont": "Great Vibes",
    "backgroundImage": "",
    "backgroundDim": 0.55,
    "logo": "",
    "decor": "hearts",       # hearts | petals | sparkles | none
    "radius": 18,
    "screenScale": 1.0,
}

DEFAULT_SETTINGS = {
    "title": "How Well Do You Know the Couple?",
    "subtitle": "Wedding Reception Trivia",
    "partnerA": "Alex",
    "partnerB": "Jordan",
    "date": "",
    "welcomeText": "Scan the code, enter your name, and guess what the couple answered!",
    "finalText": "Thank you for celebrating with us!",
    "playerLabel": "Name",            # what guests type: "Name", "Team name", "Table name" ...
    "askTable": False,
    "maxTable": 30,
    "requireCode": False,
    "defaultTimer": True,
    "defaultSeconds": 30,
    "points": 10,
    "speedBonus": 5,                  # extra points (max) for answering fast; 0 = off
    "showGuestAnswers": True,         # show what guests guessed before the reveal
    "showScoresAfterEach": False,
    "leaderboardSize": 10,
    "showWhoAnswered": True,
    "showCorrectGuessers": True,
    "showQuestionOnPhones": True,
    "allowAnswerChange": False,
    "lockWhenAllAnswered": False,
    "autoRevealOnTimeUp": False,
    "sounds": True,
    "showQuestionNumbers": True,
    "revealLabel": "The couple said",
    "joinUrl": "",                    # override the address in the QR code (e.g. http://192.168.1.20:8080)
    "lobbyMedia": [],
    "finalMedia": [],
    "theme": DEFAULT_THEME,
}

DEFAULT_QUESTION = {
    "id": "",
    "type": "text",
    "label": "",
    "text": "",
    "answer": "",
    "accept": [],
    "options": [],
    "correct": [],
    "allowBoth": True,
    "tolerance": 0,
    "closest": True,
    "unit": "",
    "timer": None,          # None = quiz default, True/False = override
    "seconds": None,
    "points": None,
    "speedBonus": None,
    "showGuestAnswers": None,
    "showScores": None,
    "explanation": "",
    "hostNote": "",
    "skip": False,
    "before": [],
    "during": [],
    "after": [],
}

DEFAULT_MEDIA = {
    "id": "",
    "kind": "image",        # image | video | audio | text
    "src": "",
    "text": "",
    "caption": "",
    "start": None,
    "end": None,
    "autoplay": True,
    "loop": False,
    "volume": 1.0,
    "fit": "contain",       # contain | cover
    "phones": False,        # also show on guests' phones (image / video / text)
    "advance": "manual",    # manual | ended | seconds
    "advanceSeconds": 8,
}


def uid(prefix=""):
    return prefix + secrets.token_hex(4)


def now():
    return time.time()


# ---------------------------------------------------------------- answer matching

def normalize(s):
    s = unicodedata.normalize("NFC", str(s)).casefold()
    return "".join(ch for ch in s if unicodedata.category(ch)[0] in "LMN")


def lev(a, b, limit):
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        best = cur[0]
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            best = min(best, cur[j])
        if best > limit:
            return limit + 1
        prev = cur
    return prev[-1]


def allowance(n):
    return 0 if n <= 3 else 1 if n <= 5 else 2 if n <= 9 else 3


def text_match(guess, answers):
    g = normalize(guess)
    if not g:
        return False
    for ans in answers:
        a = normalize(ans)
        if not a:
            continue
        if g == a:
            return True
        if a.isdigit() or g.isdigit():
            if len(a) >= 2 and re.search(r"(?<!\d)" + re.escape(a) + r"(?!\d)", g):
                return True
            continue
        if lev(g, a, allowance(len(a))) <= allowance(len(a)):
            return True
        if len(a) >= 4 and a in g:
            return True
    return False


def parse_number(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def fmt_num(x):
    if x is None:
        return ""
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


# ---------------------------------------------------------------- quiz files

def fill(defaults, obj):
    out = copy.deepcopy(defaults)
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in out and isinstance(out[k], dict) and isinstance(v, dict):
                out[k] = fill(out[k], v)
            else:
                out[k] = v
    return out


def norm_media_list(items):
    out = []
    for m in items or []:
        m = fill(DEFAULT_MEDIA, m)
        m["id"] = m["id"] or uid("m")
        if m["kind"] not in ("image", "video", "audio", "text"):
            m["kind"] = "image"
        out.append(m)
    return out


def normalize_quiz(quiz):
    quiz = dict(quiz or {})
    quiz["settings"] = fill(DEFAULT_SETTINGS, quiz.get("settings"))
    s = quiz["settings"]
    s["lobbyMedia"] = norm_media_list(s.get("lobbyMedia"))
    s["finalMedia"] = norm_media_list(s.get("finalMedia"))
    qs = []
    seen = set()
    for q in quiz.get("questions") or []:
        q = fill(DEFAULT_QUESTION, q)
        if not q["id"] or q["id"] in seen:
            q["id"] = uid("q")
        seen.add(q["id"])
        if q["type"] not in QUESTION_TYPES:
            q["type"] = "text"
        for part in ("before", "during", "after"):
            q[part] = norm_media_list(q[part])
        q["accept"] = [str(a) for a in q["accept"] if str(a).strip()]
        q["options"] = [str(o) for o in q["options"]]
        q["correct"] = [int(c) for c in q["correct"] if isinstance(c, (int, float)) or str(c).isdigit()]
        qs.append(q)
    quiz["questions"] = qs
    quiz["id"] = quiz.get("id") or uid("quiz-")
    return quiz


def quiz_path(qid):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", qid or ""):
        raise web.HTTPBadRequest(text="bad quiz id")
    return QUIZ_DIR / f"{qid}.json"


def list_quizzes():
    out = []
    for p in sorted(QUIZ_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            d = json.loads(p.read_text("utf-8"))
            out.append({"id": p.stem, "title": d.get("settings", {}).get("title", p.stem),
                        "questions": len(d.get("questions", [])), "updated": p.stat().st_mtime})
        except Exception:
            continue
    return out


def load_quiz(qid):
    p = quiz_path(qid)
    if not p.exists():
        return None
    q = normalize_quiz(json.loads(p.read_text("utf-8")))
    q["id"] = qid
    return q


def save_quiz(quiz):
    quiz = normalize_quiz(quiz)
    p = quiz_path(quiz["id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(quiz, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(p)
    return quiz


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", normalize_ascii(s).lower()).strip("-")
    return (s[:40] or "quiz")


def normalize_ascii(s):
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()


def sample_quiz():
    def m(**kw):
        return fill(DEFAULT_MEDIA, {"id": uid("m"), **kw})

    qs = [
        {"type": "slide", "label": "Welcome", "text": "Let's see how well you know the happy couple!",
         "during": [m(kind="text", text="Answer on your phone.\nThe couple already answered every question.\nCan you guess what they said?")]},
        {"type": "couple", "text": "Who said \"I love you\" first?", "correct": [1], "allowBoth": False},
        {"type": "text", "text": "Where did they go on their first date?", "answer": "The pizza place downtown",
         "accept": ["pizza", "pizza place", "pizzeria"], "explanation": "And they split the bill!"},
        {"type": "number", "text": "How many months did they date before getting engaged?", "answer": "26",
         "closest": True, "unit": "months"},
        {"type": "choice", "text": "What is their favorite date night?",
         "options": ["Movie night at home", "Fancy dinner", "Hiking", "Karaoke"], "correct": [0]},
        {"type": "couple", "text": "Who is the better cook?", "correct": [2], "allowBoth": True},
        {"type": "truefalse", "text": "True or false: they met online.", "options": ["True", "False"], "correct": [1],
         "explanation": "They met at a friend's birthday party."},
        {"type": "poll", "text": "Who will cry first during the speeches?",
         "options": ["Alex", "Jordan", "The parents", "Everyone"], "timer": False},
    ]
    return normalize_quiz({"id": "sample-wedding", "settings": {}, "questions": qs})


# ---------------------------------------------------------------- game

def _ip_rank(ip):
    a, b = (int(x) for x in ip.split(".")[:2])
    if a == 192 and b == 168:
        return 0
    if a == 10:
        return 1
    if a == 172 and 16 <= b <= 31:
        return 2
    if a == 100 and 64 <= b <= 127:     # VPN / carrier NAT (e.g. Tailscale, WARP)
        return 5
    return 3


def local_ips():
    ips = set()
    for target in ("8.8.8.8", "192.168.0.1", "10.0.0.1", "172.16.0.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((target, 80))
            ips.add(s.getsockname()[0])
            s.close()
        except Exception:
            pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            ips.add(ip)
    except Exception:
        pass
    ips = [ip for ip in ips if not ip.startswith(("127.", "169.254."))]
    return sorted(ips, key=_ip_rank) or ["127.0.0.1"]


def local_ip():
    return local_ips()[0]


class Game:
    def __init__(self, args):
        self.args = args
        self.sockets = {}           # ws -> {"role", "pid"}
        self.quiz = None
        self.steps = []
        self.qmap = {}
        self.qnum = {}
        self.step = 0
        self.players = {}           # pid -> {id, name, table, token, joined}
        self.rounds = {}            # qid -> round
        self.adjust = {}            # pid -> int
        self.overlay = None         # None | "scores" | "lobby"
        self.join_code = f"{random.randint(0, 9999):04d}"
        self.media_ctl = {"seq": 0, "action": "play"}
        self.screen_media = None
        self.step_at = now()
        self.step_seq = 0
        self.time_up_seq = 0
        self._save_handle = None
        self._dirty_broadcast = False

    # ---------- persistence
    def load(self, fresh=False):
        st = {}
        if STATE_FILE.exists() and not fresh:
            try:
                st = json.loads(STATE_FILE.read_text("utf-8"))
            except Exception:
                st = {}
        quizzes = list_quizzes()
        if not quizzes:
            save_quiz(sample_quiz())
            quizzes = list_quizzes()
        qid = st.get("quiz")
        if not qid or not quiz_path(qid).exists():
            qid = quizzes[0]["id"]
        self.players = st.get("players", {})
        self.rounds = st.get("rounds", {})
        self.adjust = st.get("adjust", {})
        self.join_code = st.get("joinCode", self.join_code)
        self.set_quiz(load_quiz(qid), keep_step=st.get("stepKey"), step_index=st.get("step", 0))

    def save_now(self):
        self._save_handle = None
        st = {"quiz": self.quiz["id"], "step": self.step, "stepKey": self.step_key(self.step),
              "players": self.players, "rounds": self.rounds, "adjust": self.adjust, "joinCode": self.join_code}
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False), "utf-8")
        tmp.replace(STATE_FILE)

    def save(self):
        if self._save_handle is None:
            self._save_handle = asyncio.get_event_loop().call_later(0.4, self.save_now)

    # ---------- quiz / steps
    @property
    def S(self):
        return self.quiz["settings"]

    def set_quiz(self, quiz, keep_step=None, step_index=0):
        self.quiz = quiz
        self.qmap = {q["id"]: q for q in quiz["questions"]}
        self.build_steps()
        idx = None
        if keep_step:
            for i in range(len(self.steps)):
                if self.step_key(i) == keep_step:
                    idx = i
                    break
            if idx is None and keep_step.get("q"):
                for i, st in enumerate(self.steps):
                    if st.get("q") == keep_step.get("q"):
                        idx = i
                        break
        if idx is None:
            idx = min(max(int(step_index or 0), 0), len(self.steps) - 1) if not keep_step else 0
        self.step = idx

    def build_steps(self):
        S = self.S
        steps = [{"k": "lobby"}]
        self.qnum = {}
        n = 0
        for q in self.quiz["questions"]:
            if q["skip"]:
                continue
            qid = q["id"]
            for i, _ in enumerate(q["before"]):
                steps.append({"k": "media", "q": qid, "part": "before", "i": i})
            if q["type"] == "slide":
                steps.append({"k": "slide", "q": qid})
            else:
                n += 1
                self.qnum[qid] = n
                steps.append({"k": "question", "q": qid})
                show_ans = q["showGuestAnswers"] if q["showGuestAnswers"] is not None else S["showGuestAnswers"]
                if show_ans:
                    steps.append({"k": "answers", "q": qid})
                steps.append({"k": "reveal", "q": qid})
            for i, _ in enumerate(q["after"]):
                steps.append({"k": "media", "q": qid, "part": "after", "i": i})
            show_sc = q["showScores"] if q["showScores"] is not None else S["showScoresAfterEach"]
            if show_sc and q["type"] not in ("slide", "poll"):
                steps.append({"k": "scores", "q": qid})
        steps.append({"k": "final"})
        self.steps = steps
        self.total_q = n

    def step_key(self, i):
        if not self.steps:
            return None
        st = self.steps[min(i, len(self.steps) - 1)]
        return {k: st.get(k) for k in ("k", "q", "part", "i")}

    def cur(self):
        return self.steps[self.step]

    def cur_q(self):
        qid = self.cur().get("q")
        return self.qmap.get(qid) if qid else None

    def step_media(self, st):
        q = self.qmap.get(st.get("q"))
        if st["k"] == "media" and q:
            lst = q[st["part"]]
            return lst[st["i"]] if st["i"] < len(lst) else None
        return None

    def reload_quiz(self):
        quiz = load_quiz(self.quiz["id"])
        if quiz:
            self.set_quiz(quiz, keep_step=self.step_key(self.step))
            self.save()

    def step_label(self, st):
        q = self.qmap.get(st.get("q"))
        k = st["k"]
        if k == "lobby":
            return "Lobby / welcome"
        if k == "final":
            return "Final results"
        title = (q.get("label") or q.get("text") or "").strip() if q else ""
        if k == "media":
            m = self.step_media(st) or {}
            name = m.get("caption") or (m.get("src") or m.get("text") or "").split("/")[-1][:40]
            return f"{'Before' if st['part'] == 'before' else 'After'}: {m.get('kind', '')} {name}".strip()
        return {"question": "Question", "answers": "Guesses", "reveal": "Reveal", "scores": "Scoreboard",
                "slide": "Slide"}[k] + (f": {title[:60]}" if k in ("question", "slide") else "")

    # ---------- question helpers
    def options(self, q):
        t = q["type"]
        if t == "couple":
            opts = [self.S["partnerA"], self.S["partnerB"]]
            if q.get("allowBoth"):
                opts.append("Both")
            return opts
        if t == "truefalse":
            o = [x for x in q["options"] if str(x).strip()]
            return o[:2] if len(o) >= 2 else ["True", "False"]
        if t in ("choice", "poll"):
            return [o for o in q["options"]]
        return []

    def timer_on(self, q):
        return q["timer"] if q["timer"] is not None else self.S["defaultTimer"]

    def seconds(self, q):
        try:
            return max(3, int(q["seconds"] if q["seconds"] not in (None, "") else self.S["defaultSeconds"]))
        except (TypeError, ValueError):
            return 30

    def answer_text(self, q):
        t = q["type"]
        if t in CHOICE_TYPES:
            opts = self.options(q)
            return " / ".join(opts[i] for i in q["correct"] if 0 <= i < len(opts))
        if t == "number":
            return f"{q['answer']} {q['unit']}".strip()
        return q["answer"]

    def display_value(self, q, v):
        if v is None:
            return ""
        if q["type"] in CHOICE_TYPES:
            opts = self.options(q)
            return opts[v] if isinstance(v, int) and 0 <= v < len(opts) else "?"
        if q["type"] == "number":
            return f"{fmt_num(v)} {q['unit']}".strip()
        return str(v)

    def autos(self, q, rnd):
        t = q["type"]
        ans = rnd["answers"]
        out = {}
        if t in ("poll", "slide"):
            return {pid: None for pid in ans}
        if t in CHOICE_TYPES:
            for pid, a in ans.items():
                out[pid] = a["v"] in q["correct"]
        elif t == "number":
            target = parse_number(q["answer"])
            tol = parse_number(q["tolerance"]) or 0
            if target is None:
                return {pid: None for pid in ans}
            diffs = {pid: abs(a["v"] - target) for pid, a in ans.items() if isinstance(a["v"], (int, float))}
            best = min(diffs.values()) if diffs else None
            for pid in ans:
                d = diffs.get(pid)
                ok = d is not None and (d <= tol + 1e-9 or (q["closest"] and abs(d - best) < 1e-9))
                out[pid] = ok
        else:
            pool = [q["answer"]] + q["accept"]
            for pid, a in ans.items():
                out[pid] = text_match(a["v"], pool)
        return out

    def correct_of(self, rnd, autos, pid):
        a = rnd["answers"].get(pid)
        if not a:
            return None
        return a["mark"] if a.get("mark") is not None else autos.get(pid)

    def points_of(self, q, rnd, a):
        base = q["points"] if q["points"] not in (None, "") else self.S["points"]
        bonus = q["speedBonus"] if q["speedBonus"] not in (None, "") else self.S["speedBonus"]
        try:
            base = int(base)
            bonus = int(bonus or 0)
        except (TypeError, ValueError):
            base, bonus = 10, 0
        dur = rnd.get("duration") or 0
        if bonus > 0 and dur > 0:
            frac = max(0.0, 1.0 - (a["t"] - rnd["opened"]) / dur)
            base += round(bonus * frac)
        return base

    def revealed_qids(self):
        return {st["q"] for i, st in enumerate(self.steps) if st["k"] == "reveal" and i <= self.step}

    def scores(self):
        rows = {pid: {"id": pid, "name": p["name"], "table": p.get("table"), "score": 0, "correct": 0, "time": 0.0}
                for pid, p in self.players.items()}
        for qid in self.revealed_qids():
            q = self.qmap.get(qid)
            rnd = self.rounds.get(qid)
            if not q or not rnd or q["type"] == "poll":
                continue
            au = self.autos(q, rnd)
            for pid, a in rnd["answers"].items():
                if pid in rows and self.correct_of(rnd, au, pid):
                    rows[pid]["score"] += self.points_of(q, rnd, a)
                    rows[pid]["correct"] += 1
                    rows[pid]["time"] += max(0, a["t"] - rnd["opened"])
        for pid, d in self.adjust.items():
            if pid in rows:
                rows[pid]["score"] += int(d)
        out = sorted(rows.values(), key=lambda r: (-r["score"], r["time"], r["name"].lower()))
        rank = 0
        prev = None
        for i, r in enumerate(out):
            key = (r["score"], round(r["time"], 2))
            if key != prev:
                rank = i + 1
                prev = key
            r["rank"] = rank
            r["time"] = round(r["time"], 1)
        return out

    # ---------- rounds
    def open_round(self, q, fresh=False):
        rnd = self.rounds.get(q["id"])
        if rnd and not fresh:
            return rnd
        t = now()
        on = self.timer_on(q)
        dur = self.seconds(q) if on else 0
        rnd = {"opened": t, "duration": dur, "endsAt": t + dur if on else 0, "closed": False,
               "paused": None, "answers": {}}
        self.rounds[q["id"]] = rnd
        return rnd

    def close_round(self, q):
        rnd = self.rounds.get(q["id"]) if q else None
        if rnd and not rnd["closed"]:
            rnd["closed"] = True
            if rnd["endsAt"] and rnd["paused"] is None:
                rnd["endsAt"] = min(rnd["endsAt"], now())

    def round_open(self, rnd):
        if not rnd or rnd["closed"]:
            return False
        if rnd["paused"] is not None:
            return True
        return not rnd["endsAt"] or now() < rnd["endsAt"]

    # ---------- navigation
    def enter_step(self):
        self.step_at = now()
        self.step_seq += 1
        self.overlay = None
        st = self.cur()
        q = self.cur_q()
        if st["k"] in ("question", "slide") and q and st["k"] == "question":
            self.open_round(q)
        self.media_ctl = {"seq": self.media_ctl["seq"] + 1, "action": "start"}
        self.screen_media = None
        self.save()

    def goto(self, idx):
        idx = max(0, min(int(idx), len(self.steps) - 1))
        if idx == self.step:
            return
        old = self.cur()
        if old["k"] == "question" and self.steps[idx].get("q") != old["q"] or (
                old["k"] == "question" and idx > self.step):
            self.close_round(self.qmap.get(old["q"]))
        self.step = idx
        self.enter_step()

    def next(self):
        if self.overlay:
            self.overlay = None
            return
        self.goto(self.step + 1)

    def back(self):
        if self.overlay:
            self.overlay = None
            return
        self.goto(self.step - 1)

    def tick(self):
        """Called a few times per second. Returns True if a broadcast is needed."""
        st = self.cur()
        q = self.cur_q()
        t = now()
        if st["k"] == "question" and q:
            rnd = self.rounds.get(q["id"])
            if rnd and not rnd["closed"] and rnd["paused"] is None and rnd["endsAt"] and t >= rnd["endsAt"]:
                rnd["closed"] = True
                self.time_up_seq += 1
                self.save()
                if self.S["autoRevealOnTimeUp"]:
                    self.next()
                return True
        if st["k"] == "media" and not self.overlay:
            m = self.step_media(st)
            if m and m["advance"] == "seconds":
                try:
                    secs = float(m["advanceSeconds"] or 0)
                except (TypeError, ValueError):
                    secs = 0
                if secs > 0 and t - self.step_at >= secs:
                    self.next()
                    return True
        return False

    # ---------- answers
    def submit(self, pid, raw):
        st = self.cur()
        q = self.cur_q()
        if st["k"] != "question" or not q:
            return "No question is open right now."
        rnd = self.rounds.get(q["id"])
        if not self.round_open(rnd):
            return "Time's up! Answers are closed."
        if pid in rnd["answers"] and not self.S["allowAnswerChange"]:
            return "You already answered."
        t = q["type"]
        if t in CHOICE_TYPES:
            try:
                v = int(raw)
            except (TypeError, ValueError):
                return "Pick an option."
            if not 0 <= v < len(self.options(q)):
                return "Pick an option."
        elif t == "number":
            v = parse_number(raw)
            if v is None:
                return "Please enter a number."
        else:
            v = str(raw or "").strip()[:200]
            if not v:
                return "Please type an answer."
        prev = rnd["answers"].get(pid)
        rnd["answers"][pid] = {"v": v, "t": now(), "mark": prev.get("mark") if prev else None}
        if self.S["lockWhenAllAnswered"] and self.players and all(p in rnd["answers"] for p in self.players):
            rnd["closed"] = True
            if rnd["endsAt"]:
                rnd["endsAt"] = now()
            self.time_up_seq += 1
        self.save()
        return None

    # ---------- views
    def join_url(self):
        override = str(self.S.get("joinUrl") or "").strip()
        base = (override or self.args.public_url or f"http://{local_ip()}:{self.args.port}").rstrip("/")
        if base.endswith("/play"):
            base = base[:-5]
        return base + "/play" + (f"?code={self.join_code}" if self.S["requireCode"] else "")

    def media_for(self, items, role):
        if role == "player":
            return [m for m in items if m.get("phones") and m["kind"] != "audio"]
        return items

    def public_settings(self):
        S = self.S
        keys = ("title", "subtitle", "partnerA", "partnerB", "date", "welcomeText", "finalText", "playerLabel",
                "askTable", "maxTable", "requireCode", "sounds", "leaderboardSize", "showWhoAnswered",
                "showCorrectGuessers", "showQuestionOnPhones", "allowAnswerChange", "showQuestionNumbers",
                "revealLabel", "theme")
        return {k: S[k] for k in keys}

    def view(self, role, pid=None):
        S = self.S
        st = self.cur()
        q = self.cur_q()
        k = st["k"]
        is_host = role == "host"
        idx = self.step
        # has this question reached reveal?
        revealed = bool(q) and q["id"] in self.revealed_qids()
        in_answers = bool(q) and any(s["k"] in ("answers", "reveal") and s.get("q") == q["id"] and i <= idx
                                     for i, s in enumerate(self.steps))
        v = {
            "t": "state", "now": now(), "role": role,
            "settings": self.public_settings(),
            "step": {"i": idx, "k": k, "count": len(self.steps), "seq": self.step_seq, "at": self.step_at,
                     "part": st.get("part")},
            "overlay": self.overlay,
            "playerCount": len(self.players),
            "totalQ": self.total_q,
            "mediaCtl": self.media_ctl,
            "timeUpSeq": self.time_up_seq,
        }
        if role in ("screen", "host"):
            v["joinCode"] = self.join_code
            v["joinUrl"] = self.join_url()
            v["lobbyMedia"] = S["lobbyMedia"]
            v["finalMedia"] = S["finalMedia"]
            v["playerNames"] = [p["name"] for p in sorted(self.players.values(), key=lambda p: p.get("joined", 0))]
        if role == "player":
            v["lobbyMedia"] = self.media_for(S["lobbyMedia"], role)
            v["finalMedia"] = self.media_for(S["finalMedia"], role)
        if k == "media":
            m = self.step_media(st)
            if m and (role != "player" or (m.get("phones") and m["kind"] != "audio")):
                v["media"] = m
        if q:
            show_text = role != "player" or S["showQuestionOnPhones"] or k != "question"
            qv = {"id": q["id"], "type": q["type"], "label": q["label"],
                  "text": q["text"] if show_text else "", "options": self.options(q), "unit": q["unit"],
                  "num": self.qnum.get(q["id"]), "timer": self.timer_on(q),
                  "during": self.media_for(q["during"], role)}
            if revealed or is_host:
                qv["answer"] = self.answer_text(q)
                qv["correct"] = q["correct"]
                qv["explanation"] = q["explanation"]
            if is_host:
                qv["accept"] = q["accept"]
                qv["hostNote"] = q["hostNote"]
                qv["rawAnswer"] = q["answer"]
            v["q"] = qv
            rnd = self.rounds.get(q["id"])
            if rnd and q["type"] != "slide":
                au = self.autos(q, rnd)
                answered = [pid_ for pid_ in rnd["answers"] if pid_ in self.players]
                v["round"] = {"opened": rnd["opened"], "duration": rnd["duration"], "endsAt": rnd["endsAt"],
                              "closed": rnd["closed"], "paused": rnd["paused"], "open": self.round_open(rnd),
                              "answered": len(answered)}
                if role in ("screen", "host") and S["showWhoAnswered"] or is_host:
                    v["answeredNames"] = [self.players[p]["name"] for p in
                                          sorted(answered, key=lambda p: rnd["answers"][p]["t"])]
                opts = self.options(q)
                if (in_answers or is_host) and q["type"] in CHOICE_TYPES:
                    dist = [0] * len(opts)
                    for p_ in answered:
                        a = rnd["answers"][p_]["v"]
                        if isinstance(a, int) and 0 <= a < len(dist):
                            dist[a] += 1
                    v["dist"] = dist
                if (in_answers and role == "screen") or is_host:
                    rows = []
                    for p_ in sorted(answered, key=lambda p: rnd["answers"][p]["t"]):
                        a = rnd["answers"][p_]
                        row = {"id": p_, "name": self.players[p_]["name"], "table": self.players[p_].get("table"),
                               "value": self.display_value(q, a["v"]), "secs": round(a["t"] - rnd["opened"], 1)}
                        if revealed or is_host:
                            c = self.correct_of(rnd, au, p_)
                            row["correct"] = c
                            row["points"] = self.points_of(q, rnd, a) if c and q["type"] != "poll" else 0
                        if is_host:
                            row["mark"] = a.get("mark")
                            row["auto"] = au.get(p_)
                        rows.append(row)
                    v["answers"] = rows
                if role == "player" and pid:
                    a = rnd["answers"].get(pid)
                    if a:
                        mine = {"value": self.display_value(q, a["v"]), "raw": a["v"]}
                        if revealed and q["type"] != "poll":
                            c = self.correct_of(rnd, au, pid)
                            mine["correct"] = bool(c)
                            mine["points"] = self.points_of(q, rnd, a) if c else 0
                        v["mine"] = mine
        need_scores = is_host or k in ("scores", "final") or self.overlay == "scores" or role == "player"
        if need_scores:
            sc = self.scores()
            if role == "player":
                me = next((r for r in sc if r["id"] == pid), None)
                v["me"] = me
                if k in ("scores", "final") or self.overlay == "scores":
                    v["scores"] = sc[:max(3, int(S["leaderboardSize"] or 10))]
            elif is_host:
                v["scores"] = sc
            else:
                v["scores"] = sc[:max(3, int(S["leaderboardSize"] or 10))]
        if role == "player" and pid and pid in self.players:
            p = self.players[pid]
            v["player"] = {"id": pid, "name": p["name"], "table": p.get("table")}
        if is_host:
            v["steps"] = [{"k": s["k"], "q": s.get("q"), "label": self.step_label(s),
                           "num": self.qnum.get(s.get("q"))} for s in self.steps]
            v["quizId"] = self.quiz["id"]
            v["quizzes"] = list_quizzes()
            v["screenMedia"] = self.screen_media
            v["online"] = sorted({i["pid"] for i in self.sockets.values() if i.get("pid")})
            v["screens"] = sum(1 for i in self.sockets.values() if i["role"] == "screen")
            v["stepMedia"] = self.step_media(st)
        return v


# ---------------------------------------------------------------- server

game: Game = None


async def send(ws, obj):
    try:
        await ws.send_str(json.dumps(obj, ensure_ascii=False))
    except Exception:
        pass


async def broadcast():
    cache = {}
    tasks = []
    for ws, info in list(game.sockets.items()):
        role = info["role"]
        if role == "player":
            data = game.view("player", info.get("pid"))
        else:
            if role not in cache:
                cache[role] = game.view(role)
            data = cache[role]
        tasks.append(send(ws, data))
    if tasks:
        await asyncio.gather(*tasks)


async def ticker():
    while True:
        await asyncio.sleep(0.2)
        try:
            if game.tick():
                await broadcast()
        except Exception as e:
            print("tick error:", e)


def host_action(msg):
    a = msg.get("a")
    q = game.cur_q()
    if a == "next":
        game.next()
    elif a == "back":
        game.back()
    elif a == "goto":
        game.goto(msg.get("i", 0))
    elif a == "goto_q":
        for i, st in enumerate(game.steps):
            if st.get("q") == msg.get("q") and st["k"] in ("question", "slide", "media"):
                game.goto(i)
                break
    elif a == "overlay":
        game.overlay = msg.get("name") if game.overlay != msg.get("name") else None
    elif a == "mark":
        rnd = game.rounds.get(msg.get("q") or (q and q["id"]))
        if rnd and msg.get("pid") in rnd["answers"]:
            rnd["answers"][msg["pid"]]["mark"] = msg.get("correct")
    elif a == "mark_all":
        rnd = game.rounds.get(q["id"]) if q else None
        if rnd:
            for ans in rnd["answers"].values():
                ans["mark"] = bool(msg.get("correct"))
    elif a == "clear_marks":
        rnd = game.rounds.get(q["id"]) if q else None
        if rnd:
            for ans in rnd["answers"].values():
                ans["mark"] = None
    elif a == "timer" and q:
        rnd = game.rounds.get(q["id"])
        act = msg.get("do")
        t = now()
        if not rnd:
            return
        if act == "add":
            s = float(msg.get("seconds", 10))
            if rnd["paused"] is not None:
                rnd["paused"] += s
            else:
                base = max(rnd["endsAt"], t) if rnd["endsAt"] else t
                rnd["endsAt"] = base + s
                rnd["duration"] = rnd["endsAt"] - rnd["opened"] if rnd["duration"] == 0 else rnd["duration"]
            rnd["closed"] = False
        elif act == "pause" and rnd["paused"] is None and rnd["endsAt"] and not rnd["closed"]:
            rnd["paused"] = max(0.0, rnd["endsAt"] - t)
        elif act == "resume" and rnd["paused"] is not None:
            rnd["endsAt"] = t + rnd["paused"]
            rnd["paused"] = None
        elif act == "stop":
            game.close_round(q)
            rnd["paused"] = None
            game.time_up_seq += 1
        elif act == "reopen":
            rnd["closed"] = False
            rnd["paused"] = None
            if rnd["endsAt"]:
                rnd["endsAt"] = max(rnd["endsAt"], t + float(msg.get("seconds", 15)))
        elif act == "untimed":
            rnd["endsAt"] = 0
            rnd["paused"] = None
            rnd["closed"] = False
    elif a == "restart_question" and q and q["type"] != "slide":
        game.open_round(q, fresh=True)
        for i, st in enumerate(game.steps):
            if st.get("q") == q["id"] and st["k"] == "question":
                game.step = i
                break
        game.enter_step()
    elif a == "media":
        game.media_ctl = {"seq": game.media_ctl["seq"] + 1, "action": msg.get("do", "play")}
    elif a == "kick":
        pid = msg.get("pid")
        game.players.pop(pid, None)
        game.adjust.pop(pid, None)
        for rnd in game.rounds.values():
            rnd["answers"].pop(pid, None)
    elif a == "rename":
        p = game.players.get(msg.get("pid"))
        name = str(msg.get("name", "")).strip()[:40]
        if p and name:
            p["name"] = name
    elif a == "adjust":
        pid = msg.get("pid")
        if pid in game.players:
            game.adjust[pid] = int(game.adjust.get(pid, 0)) + int(msg.get("delta", 0))
    elif a == "new_code":
        game.join_code = f"{random.randint(0, 9999):04d}"
    elif a == "reset":
        quiz = load_quiz(msg.get("quiz") or game.quiz["id"]) or game.quiz
        if not msg.get("keepPlayers"):
            game.players = {}
            game.join_code = f"{random.randint(0, 9999):04d}"
        game.rounds = {}
        game.adjust = {}
        game.set_quiz(quiz)
        game.step = 0
        game.enter_step()
    elif a == "reload":
        game.reload_quiz()
    game.save()


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=25, max_msg_size=1 << 20)
    await ws.prepare(request)
    info = {"role": "anon", "pid": None}
    game.sockets[ws] = info
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                m = json.loads(msg.data)
            except ValueError:
                continue
            t = m.get("t")
            if t == "ping":
                await send(ws, {"t": "pong", "c": m.get("c"), "s": now()})
                continue
            if t == "hello":
                role = m.get("role")
                info["role"] = role if role in ("screen", "player", "host") else "player"
                if info["role"] == "player":
                    tok = m.get("token")
                    pid = next((p["id"] for p in game.players.values() if tok and p["token"] == tok), None)
                    info["pid"] = pid
                    if tok and not pid:
                        await send(ws, {"t": "forget"})
                await send(ws, game.view(info["role"], info["pid"]))
                if info["role"] == "player" and info["pid"]:
                    await broadcast_hosts()
                continue
            if t == "join":
                name = re.sub(r"\s+", " ", str(m.get("name", ""))).strip()[:40]
                S = game.S
                if not name:
                    await send(ws, {"t": "error", "message": f"Please enter your {S['playerLabel'].lower()}."})
                    continue
                if S["requireCode"] and str(m.get("code", "")).strip() != game.join_code:
                    await send(ws, {"t": "error", "message": "That join code is not right. Look at the big screen."})
                    continue
                table = None
                if S["askTable"]:
                    try:
                        table = int(m.get("table"))
                        assert 1 <= table <= int(S["maxTable"])
                    except Exception:
                        await send(ws, {"t": "error", "message": "Please pick your table number."})
                        continue
                if any(p["name"].casefold() == name.casefold() for p in game.players.values()):
                    await send(ws, {"t": "error", "message": "That name is taken. Try adding your last initial."})
                    continue
                pid = uid("p")
                tok = secrets.token_urlsafe(16)
                game.players[pid] = {"id": pid, "name": name, "table": table, "token": tok, "joined": now()}
                info["pid"] = pid
                await send(ws, {"t": "joined", "token": tok})
                game.save()
                await broadcast()
                continue
            if t == "answer" and info["role"] == "player":
                if not info["pid"] or info["pid"] not in game.players:
                    await send(ws, {"t": "error", "message": "Please join first."})
                    continue
                err = game.submit(info["pid"], m.get("value"))
                if err:
                    await send(ws, {"t": "error", "message": err})
                else:
                    await send(ws, {"t": "ok"})
                await broadcast()
                continue
            if t == "media_status" and info["role"] == "screen":
                game.screen_media = {"state": m.get("state"), "error": m.get("error"), "seq": m.get("seq")}
                if m.get("state") == "ended" and m.get("stepSeq") == game.step_seq:
                    md = game.step_media(game.cur())
                    if md and md["advance"] == "ended" and not game.overlay:
                        game.next()
                        await broadcast()
                        continue
                await broadcast_hosts()
                continue
            if t == "host" and info["role"] == "host":
                host_action(m)
                await broadcast()
    finally:
        game.sockets.pop(ws, None)
        if info.get("pid"):
            await broadcast_hosts()
    return ws


async def broadcast_hosts():
    data = None
    for ws, info in list(game.sockets.items()):
        if info["role"] == "host":
            data = data or game.view("host")
            await send(ws, data)


# ---------- REST API (admin)

async def api_quizzes(request):
    return web.json_response({"quizzes": list_quizzes(), "active": game.quiz["id"]})


async def api_quiz_create(request):
    body = await request.json() if request.can_read_body else {}
    src = body.get("copyFrom")
    if src:
        quiz = load_quiz(src)
        if not quiz:
            raise web.HTTPNotFound()
        quiz["settings"]["title"] = body.get("title") or quiz["settings"]["title"] + " (copy)"
    elif body.get("quiz"):
        quiz = normalize_quiz(body["quiz"])
        if body.get("title"):
            quiz["settings"]["title"] = body["title"]
    elif body.get("sample"):
        quiz = sample_quiz()
    else:
        quiz = normalize_quiz({"settings": {"title": body.get("title") or "New wedding trivia"}, "questions": []})
    base = slug(quiz["settings"]["title"])
    qid = base
    while quiz_path(qid).exists():
        qid = f"{base}-{secrets.token_hex(2)}"
    quiz["id"] = qid
    quiz = save_quiz(quiz)
    return web.json_response(quiz)


async def api_quiz_get(request):
    quiz = load_quiz(request.match_info["id"])
    if not quiz:
        raise web.HTTPNotFound()
    return web.json_response(quiz)


async def api_quiz_put(request):
    qid = request.match_info["id"]
    body = await request.json()
    body["id"] = qid
    quiz = save_quiz(body)
    if game.quiz["id"] == qid:
        game.reload_quiz()
        await broadcast()
    return web.json_response({"ok": True, "quiz": quiz})


async def api_quiz_delete(request):
    qid = request.match_info["id"]
    if qid == game.quiz["id"]:
        return web.json_response({"error": "This quiz is live in the game. Switch the game to another quiz first."},
                                 status=400)
    p = quiz_path(qid)
    if p.exists():
        p.unlink()
    return web.json_response({"ok": True})


async def api_activate(request):
    qid = request.match_info["id"]
    body = await request.json() if request.can_read_body else {}
    if not load_quiz(qid):
        raise web.HTTPNotFound()
    host_action({"a": "reset", "quiz": qid, "keepPlayers": bool(body.get("keepPlayers", True))})
    await broadcast()
    return web.json_response({"ok": True})


def media_kind(name):
    ext = Path(name).suffix.lower()
    for k, exts in MEDIA_KINDS.items():
        if ext in exts:
            return k
    return "file"


def media_usage():
    used = {}
    for p in QUIZ_DIR.glob("*.json"):
        try:
            txt = p.read_text("utf-8")
        except Exception:
            continue
        for mt in re.finditer(r'/media/([^"\\?#]+)', txt):
            used.setdefault(mt.group(1), set()).add(p.stem)
    return used


async def api_media_list(request):
    used = media_usage()
    files = []
    for p in sorted(MEDIA_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if p.is_file() and not p.name.startswith("."):
            files.append({"name": p.name, "url": f"/media/{p.name}", "kind": media_kind(p.name),
                          "size": p.stat().st_size, "modified": p.stat().st_mtime,
                          "usedBy": sorted(used.get(p.name, []))})
    return web.json_response({"files": files})


def safe_name(name):
    name = Path(normalize_ascii(name or "file")).name
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "-", Path(name).stem).strip("-.") or "file"
    ext = re.sub(r"[^A-Za-z0-9.]", "", Path(name).suffix.lower())[:10]
    cand = f"{stem[:60]}{ext}"
    i = 2
    while (MEDIA_DIR / cand).exists():
        cand = f"{stem[:60]}-{i}{ext}"
        i += 1
    return cand


async def api_media_upload(request):
    reader = await request.multipart()
    saved = []
    while True:
        part = await reader.next()
        if part is None:
            break
        if not part.filename:
            continue
        name = safe_name(part.filename)
        tmp = MEDIA_DIR / f".{name}.part"
        with open(tmp, "wb") as f:
            while True:
                chunk = await part.read_chunk(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
        tmp.replace(MEDIA_DIR / name)
        saved.append({"name": name, "url": f"/media/{name}", "kind": media_kind(name)})
    return web.json_response({"files": saved})


async def api_media_delete(request):
    name = Path(request.match_info["name"]).name
    p = MEDIA_DIR / name
    if p.exists() and p.is_file():
        p.unlink()
    return web.json_response({"ok": True})


async def api_media_rename(request):
    name = Path(request.match_info["name"]).name
    body = await request.json()
    src = MEDIA_DIR / name
    if not src.exists():
        raise web.HTTPNotFound()
    new = safe_name(body.get("name", name))
    if Path(new).suffix.lower() != src.suffix.lower():
        new = safe_name(Path(new).stem + src.suffix.lower())
    src.rename(MEDIA_DIR / new)
    # update references in quizzes
    for p in QUIZ_DIR.glob("*.json"):
        txt = p.read_text("utf-8")
        if f"/media/{name}\"" in txt:
            p.write_text(txt.replace(f"/media/{name}\"", f"/media/{new}\""), "utf-8")
    game.reload_quiz()
    await broadcast()
    return web.json_response({"name": new, "url": f"/media/{new}"})


async def api_info(request):
    return web.json_response({"joinUrl": game.join_url(), "lan": f"http://{local_ip()}:{game.args.port}",
                              "addresses": [f"http://{ip}:{game.args.port}" for ip in local_ips()],
                              "defaults": {"settings": DEFAULT_SETTINGS, "question": DEFAULT_QUESTION,
                                           "media": DEFAULT_MEDIA}})


def page(name):
    async def h(request):
        return web.FileResponse(STATIC / name, headers={"Cache-Control": "no-store"})
    return h


@web.middleware
async def no_cache(request, handler):
    resp = await handler(request)
    if request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


async def on_startup(app):
    app["ticker"] = asyncio.create_task(ticker())


async def on_cleanup(app):
    app["ticker"].cancel()
    if game._save_handle:
        game._save_handle.cancel()
    game.save_now()


def main():
    global game
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--public-url", default="")
    ap.add_argument("--fresh", action="store_true", help="ignore the saved game state")
    args = ap.parse_args()
    for d in (QUIZ_DIR, MEDIA_DIR):
        d.mkdir(parents=True, exist_ok=True)
    game = Game(args)
    game.load(fresh=args.fresh)

    app = web.Application(middlewares=[no_cache], client_max_size=1 << 22)
    app.router.add_get("/", page("index.html"))
    app.router.add_get("/screen", page("screen.html"))
    app.router.add_get("/play", page("play.html"))
    app.router.add_get("/host", page("host.html"))
    app.router.add_get("/admin", page("admin.html"))
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/favicon.ico", lambda r: web.FileResponse(STATIC / "favicon.svg", headers={"Content-Type": "image/svg+xml"}))
    app.router.add_get("/api/info", api_info)
    app.router.add_get("/api/quizzes", api_quizzes)
    app.router.add_post("/api/quizzes", api_quiz_create)
    app.router.add_get("/api/quizzes/{id}", api_quiz_get)
    app.router.add_put("/api/quizzes/{id}", api_quiz_put)
    app.router.add_delete("/api/quizzes/{id}", api_quiz_delete)
    app.router.add_post("/api/quizzes/{id}/activate", api_activate)
    app.router.add_get("/api/media", api_media_list)
    app.router.add_post("/api/media", api_media_upload)
    app.router.add_delete("/api/media/{name}", api_media_delete)
    app.router.add_post("/api/media/{name}/rename", api_media_rename)
    app.router.add_static("/static/", STATIC)
    app.router.add_static("/media/", MEDIA_DIR)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)

    lan = f"http://{local_ip()}:{args.port}"
    print("\n  Wedding Trivia is running")
    print(f"  Admin (build quiz):  {lan}/admin")
    print(f"  Host (run game):     {lan}/host")
    print(f"  Projector:           {lan}/screen")
    print(f"  Guests join:         {game.join_url()}\n")
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
