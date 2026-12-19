"""CitePilot Agent core engine. Author: Aryanmouli Cherupalli.

A Jarvis like research assistant. It understands plain language commands,
shows its plan, uses its tools, and reports back. Every answer is built
only from sources the user added, and every claim sentence carries a
citation like [S1]. When no source covers a question it says so plainly
instead of inventing an answer.

Gemini governing: when the GEMINI_API_KEY environment variable is set,
general synthesis questions can be answered by Gemini over REST. The key
is read from the environment only, never stored in code or logs. With no
key the agent runs in clearly labelled offline demo mode and every local
research tool still works. A key that fails falls back honestly.

Standard library only.
"""

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

APP_NAME = "CitePilot"
DEFAULT_STORE = Path(__file__).resolve().parent / "citepilot-state.json"
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
MAX_FETCH_BYTES = 600_000
FETCH_TIMEOUT = 12

STOPWORDS = set(
    "the a an and or of to in on for with is are was were be been being "
    "it its this that these those as at by from has have had will would "
    "can could should may might do does did what when where who whom why "
    "how which than then there their they them he she we you i me my our "
    "your his her not no yes if but so such into about over under more "
    "most other some any each per also one two down typical full see "
    "according gathered during".split()
)
STRONG_VERBS = set(
    "shows found proves proved increases increased decreases decreased "
    "grows grew falls fell rises rose costs cost saves saved causes "
    "caused leads led reaches reached reports reported found finds "
    "reveals revealed confirms confirmed warns warned".split()
)

HELP_TEXT = """Plain language commands I understand:
  add source <title>: <paste the text>
  add file <path to a .txt or .md file>
  add url <https://example.com/article>
  sample sources            (load three practice sources)
  list sources
  ask <your question>       (answered only from your sources, cited)
  summarize S1              (or: summarize all)
  brief                     (research brief across every source)
  claims S1                 (key claims in one source)
  compare S1 and S2
  credibility S1            (checklist score, not a truth verdict)
  follow up questions       (gaps worth researching next)
  remember question <text>  (save an open follow up)
  list follow ups
  close follow up <number>
  briefing                  (daily research briefing)
  set preference brief length short
  what do you remember      (view saved preferences)
  clear memory
  speak <text>              (voice output where the platform allows)
  help"""


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def words(text):
    return re.findall(r"[a-z][a-z0-9']+", text.lower())


def keywords(text, min_len=4):
    return [w for w in words(text) if len(w) >= min_len and w not in STOPWORDS]


def split_sentences(text):
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", clean)
    return [p.strip() for p in parts if len(p.strip()) >= 25]


def numbers_in(text):
    return re.findall(r"\$?\d[\d,]*(?:\.\d+)?%?", text)


class _TextExtractor(HTMLParser):
    """Crude but safe HTML to text: drop script/style, keep visible text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in ("p", "br", "li", "h1", "h2", "h3", "div"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg") and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._skip:
            return
        if self._in_title:
            self.title += data
        text = data.strip()
        if text:
            self.parts.append(text + " ")


def html_to_text(html):
    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        pass
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return parser.title.strip(), text


SAMPLE_SOURCES = [
    (
        "Solar Cost Report 2024",
        "By Priya Nair, published March 2024. The average installed cost of "
        "rooftop solar fell to $2.80 per watt in 2024, down from $3.10 per "
        "watt in 2022. Panel efficiency reached 22 percent for mainstream "
        "modules in 2024. Battery storage adds about $900 per kilowatt hour "
        "of capacity. The report found that solar payback periods shortened "
        "to 7 years in sunny states. See https://example.com/solar-costs "
        "for the full dataset. Installers reported that permitting delays "
        "added 45 days to typical projects in 2024.",
    ),
    (
        "Home Energy Study",
        "Author Daniel Osei, 2025. Rooftop solar systems cost $3.40 per watt "
        "installed according to installer invoices gathered in 2025. Panel "
        "efficiency for budget modules stayed near 20 percent. The study "
        "shows households saved $1,400 per year on electricity bills after "
        "installing solar. Battery storage prices fell 18 percent in one "
        "year. Homeowners said roof condition mattered more than panel "
        "brand when choosing a system.",
    ),
    (
        "Grid Storage Brief",
        "Grid scale batteries stored 26 gigawatt hours in 2024. Storage "
        "deployment grew 60 percent year over year. Solar farms paired with "
        "batteries delivered power during evening peaks. Analysts warn that "
        "interconnection queues delay new solar projects by 3 years on "
        "average. The brief reports that battery costs will decide how fast "
        "solar replaces evening gas generation.",
    ),
]


class CitePilot:
    """Research agent with a JSON store the caller can point anywhere."""

    def __init__(self, store_path=None, gemini_key=None):
        self.store_path = Path(store_path) if store_path else DEFAULT_STORE
        # Key comes from the environment only unless a test injects one.
        self.gemini_key = (
            gemini_key if gemini_key is not None
            else os.environ.get("GEMINI_API_KEY", "").strip()
        )
        self.state = self._load()

    # -- storage ---------------------------------------------------------
    def _blank(self):
        return {"sources": [], "preferences": {}, "followups": [], "next_id": 1}

    def _load(self):
        try:
            data = json.loads(self.store_path.read_text(encoding="utf-8"))
            blank = self._blank()
            blank.update({k: data[k] for k in blank if k in data})
            return blank
        except Exception:
            return self._blank()

    def _save(self):
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_path.write_text(
            json.dumps(self.state, indent=2), encoding="utf-8"
        )
        # Live verification: re-read from disk and compare.
        reread = json.loads(self.store_path.read_text(encoding="utf-8"))
        return reread == self.state

    @property
    def mode(self):
        if self.gemini_key:
            return "live (Gemini governing)"
        return "offline demo mode (no Gemini key set)"

    # -- sources ---------------------------------------------------------
    def add_source(self, title, text, origin="pasted text"):
        text = (text or "").strip()
        if len(text) < 40:
            return None, "That source text is too short to research from. Paste a fuller passage."
        sid = "S%d" % self.state["next_id"]
        self.state["next_id"] += 1
        source = {
            "id": sid,
            "title": (title or "Untitled source").strip()[:120],
            "text": text,
            "origin": origin,
            "added_at": _now_iso(),
            "added_on": date.today().isoformat(),
        }
        self.state["sources"].append(source)
        verified = self._save()
        count = len(split_sentences(text))
        reply = (
            "Added [%s] %s (%s, %d sentences). Ask me a question and I will "
            "answer only from your sources, with citations."
            % (sid, source["title"], origin, count)
        )
        return source, (reply, verified)

    def find_source(self, ref):
        ref = (ref or "").strip().upper()
        for source in self.state["sources"]:
            if source["id"] == ref:
                return source
        # Allow a title fragment as the reference.
        low = ref.lower()
        for source in self.state["sources"]:
            if low and low in source["title"].lower():
                return source
        return None

    def fetch_url(self, url):
        if not re.match(r"^https?://", url):
            return None, None, "Give me a full http or https address to fetch."
        request = urllib.request.Request(
            url, headers={"User-Agent": "CitePilot/1.0 (research assistant)"}
        )
        try:
            with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as resp:
                raw = resp.read(MAX_FETCH_BYTES + 1)
        except Exception as exc:
            return None, None, "I could not fetch that page (%s). Nothing was added." % type(exc).__name__
        if len(raw) > MAX_FETCH_BYTES:
            raw = raw[:MAX_FETCH_BYTES]
        html = raw.decode("utf-8", errors="replace")
        title, text = html_to_text(html)
        if len(text) < 40:
            return None, None, "That page gave me almost no readable text, so I added nothing."
        return title or url, text, None

    # -- research tools ----------------------------------------------------
    def _ranked_sentences(self, question, limit=5):
        q_terms = Counter(keywords(question, min_len=3))
        if not q_terms:
            return []
        scored = []
        for source in self.state["sources"]:
            doc_terms = Counter(keywords(source["text"], min_len=3))
            for sentence in split_sentences(source["text"]):
                s_terms = Counter(keywords(sentence, min_len=3))
                overlap = sum(min(q_terms[t], s_terms[t]) for t in q_terms if t in s_terms)
                if overlap == 0:
                    continue
                # TF style score: overlap weighted by how distinctive the
                # term is inside its own source.
                score = sum(
                    min(q_terms[t], s_terms[t]) / (1.0 + doc_terms[t] ** 0.5)
                    for t in q_terms if t in s_terms
                )
                if 'http' in sentence:
                    score *= 0.3
                scored.append((score, overlap, source, sentence))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        seen, picked = set(), []
        for score, overlap, source, sentence in scored:
            key = sentence.lower()[:80]
            if key in seen:
                continue
            seen.add(key)
            picked.append((source, sentence))
            if len(picked) >= limit:
                break
        return picked

    def ask(self, question):
        if not self.state["sources"]:
            return (
                "I have no sources yet, so I cannot answer from evidence. "
                "Add a source first, then ask again."
            )
        picked = self._ranked_sentences(question)
        if not picked:
            return (
                "None of your %d source(s) cover that, so I will not invent "
                "an answer. Add a source on this topic, or try follow up "
                "questions to see the gaps." % len(self.state["sources"])
            )
        lines = ["From your sources:"]
        for source, sentence in picked:
            lines.append("- %s [%s]" % (sentence, source["id"]))
        used = sorted({s["id"] for s, _ in picked})
        lines.append("Cited: %s." % ", ".join("[%s]" % u for u in used))
        return "\n".join(lines)

    def summarize_source(self, source, max_sentences=3):
        sentences = split_sentences(source["text"])
        if not sentences:
            return "[%s] %s has no full sentences to summarize." % (
                source["id"], source["title"])
        freq = Counter(keywords(source["text"]))
        pool = [s for s in sentences if "http" not in s] or sentences
        scored = sorted(
            enumerate(pool),
            key=lambda pair: sum(freq[w] for w in keywords(pair[1])),
            reverse=True,
        )[:max_sentences]
        top = [pool[i] for i, _ in sorted(scored)]
        lines = ["Summary of [%s] %s:" % (source["id"], source["title"])]
        lines += ["- %s [%s]" % (s, source["id"]) for s in top]
        return "\n".join(lines)

    def brief(self):
        if not self.state["sources"]:
            return "No sources yet, so there is nothing to brief. Add a source first."
        length = self.state["preferences"].get("brief length", "medium")
        per = {"short": 1, "medium": 2, "long": 4}.get(length, 2)
        lines = ["Research brief across %d source(s):" % len(self.state["sources"])]
        for source in self.state["sources"]:
            lines.append("")
            lines.append(self.summarize_source(source, per))
        return "\n".join(lines)

    def key_claims(self, source):
        claims = []
        for sentence in split_sentences(source["text"]):
            has_number = bool(numbers_in(sentence))
            has_date = bool(re.search(r"\b(19|20)\d{2}\b", sentence))
            has_verb = bool(set(words(sentence)) & STRONG_VERBS)
            if has_number or has_date or has_verb:
                claims.append(sentence)
        if not claims:
            return "[%s] %s: no numeric, dated, or strong verb claims found." % (
                source["id"], source["title"])
        lines = ["Key claims in [%s] %s:" % (source["id"], source["title"])]
        lines += ["- %s [%s]" % (c, source["id"]) for c in claims[:8]]
        return "\n".join(lines)

    def compare(self, first, second):
        def top_terms(source, n=12):
            return {w for w, _ in Counter(keywords(source["text"])).most_common(n)}

        a_terms, b_terms = top_terms(first), top_terms(second)
        shared = sorted(a_terms & b_terms)
        only_a = sorted(a_terms - b_terms)[:8]
        only_b = sorted(b_terms - a_terms)[:8]
        lines = [
            "Comparing [%s] %s with [%s] %s:"
            % (first["id"], first["title"], second["id"], second["title"]),
            "Shared topics: %s." % (", ".join(shared) if shared else "none obvious"),
            "Only in [%s]: %s." % (first["id"], ", ".join(only_a) or "nothing distinct"),
            "Only in [%s]: %s." % (second["id"], ", ".join(only_b) or "nothing distinct"),
        ]
        conflicts = self._numeric_conflicts(first, second)
        if conflicts:
            lines.append("Possible numeric conflicts (check the context, these may measure different things):")
            lines += ["- " + c for c in conflicts]
        else:
            lines.append("No possible numeric conflicts spotted on shared topics.")
        return "\n".join(lines)

    def _numeric_conflicts(self, first, second):
        def numbers_by_term(source):
            mapping = {}
            for sentence in split_sentences(source["text"]):
                nums = numbers_in(sentence)
                if not nums:
                    continue
                for term in set(keywords(sentence)):
                    mapping.setdefault(term, set()).update(
                        n.replace(",", "").lstrip("$") for n in nums
                    )
            return mapping

        a_map, b_map = numbers_by_term(first), numbers_by_term(second)
        conflicts = []
        for term in sorted(set(a_map) & set(b_map)):
            if a_map[term] != b_map[term]:
                conflicts.append(
                    "'%s' appears with %s in [%s] and %s in [%s]."
                    % (term, ", ".join(sorted(a_map[term])), first["id"],
                       ", ".join(sorted(b_map[term])), second["id"])
                )
            if len(conflicts) >= 5:
                break
        return conflicts

    def credibility(self, source):
        text = source["text"]
        checks = []
        checks.append(("names an author", bool(re.search(r"(?i:\b(?:by|author))\s+[A-Z][a-z]+", text))))
        checks.append(("carries a date or year", bool(re.search(r"\b(19|20)\d{2}\b", text))))
        checks.append(("gives concrete numbers", len(numbers_in(text)) >= 2))
        checks.append(("links to further evidence", "http" in text))
        checks.append(("has real length (400+ characters)", len(text) >= 400))
        checks.append(("multiple full sentences", len(split_sentences(text)) >= 4))
        score = sum(1 for _, ok in checks if ok)
        lines = [
            "Credibility checklist for [%s] %s: %d of %d signals present."
            % (source["id"], source["title"], score, len(checks)),
            "This is a checklist of signals, not a truth verdict.",
        ]
        for label, ok in checks:
            lines.append("- %s: %s" % (label, "yes" if ok else "no"))
        return "\n".join(lines)

    def follow_up_questions(self):
        if not self.state["sources"]:
            return "Add sources first, then I can spot the gaps between them."
        counts = Counter()
        for source in self.state["sources"]:
            counts.update(set(keywords(source["text"])))
        singletons = [w for w, c in counts.items() if c == 1]
        # Rank singleton topics by how often they appear overall.
        freq = Counter()
        for source in self.state["sources"]:
            freq.update(keywords(source["text"]))
        singletons.sort(key=lambda w: freq[w], reverse=True)
        lines = ["Follow up questions worth researching:"]
        for term in singletons[:5]:
            holder = next(
                s for s in self.state["sources"] if term in keywords(s["text"])
            )
            lines.append(
                "- Only [%s] mentions '%s'. What do other sources say about %s?"
                % (holder["id"], term, term)
            )
        open_qs = [f for f in self.state["followups"] if f["status"] == "open"]
        for item in open_qs:
            lines.append("- Still open: %s" % item["question"])
        if len(lines) == 1:
            lines.append("- No obvious gaps. Your sources overlap well.")
        return "\n".join(lines)

    def briefing(self):
        today = date.today().isoformat()
        added_today = [s for s in self.state["sources"] if s.get("added_on") == today]
        open_qs = [f for f in self.state["followups"] if f["status"] == "open"]
        lines = [
            "Daily research briefing for %s." % today,
            "Sources in your library: %d (%d added today)."
            % (len(self.state["sources"]), len(added_today)),
        ]
        for source in added_today:
            lines.append("- Added [%s] %s" % (source["id"], source["title"]))
        lines.append("Open follow ups: %d." % len(open_qs))
        for item in open_qs:
            lines.append("- %s" % item["question"])
        if self.state["sources"]:
            lines.append("Top claims right now:")
            shown = 0
            for source in self.state["sources"]:
                for sentence in split_sentences(source["text"]):
                    if numbers_in(sentence) and shown < 3:
                        lines.append("- %s [%s]" % (sentence, source["id"]))
                        shown += 1
                if shown >= 3:
                    break
        return "\n".join(lines)

    # -- Gemini ------------------------------------------------------------
    def gemini_answer(self, question):
        """Returns (text or None, plain note). Never raises, never logs key."""
        if not self.gemini_key:
            return None, "offline demo mode (no Gemini key set)"
        prompt = (
            "You are CitePilot, a research assistant built by Aryanmouli "
            "Cherupalli. Answer in plain words, never invent facts, and say "
            "clearly when you are unsure. User preferences: %s.\n\nUser: %s"
            % (json.dumps(self.state["preferences"]), question)
        )
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
            % GEMINI_MODEL
        )
        request = urllib.request.Request(
            url,
            data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.gemini_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            return text.strip(), "live (Gemini governing)"
        except Exception:
            return None, (
                "Your Gemini key could not be used, so I stayed in offline "
                "demo mode. Local source tools still work."
            )

    # -- command loop --------------------------------------------------------
    def handle(self, command):
        text = (command or "").strip()
        lower = text.lower()
        plan = self._plan(lower)
        tool, reply, verified = self._dispatch(text, lower)
        return {
            "plan": plan,
            "tool": tool,
            "reply": reply,
            "verified": verified,
            "mode": self.mode,
        }

    def _plan(self, lower):
        if lower.startswith(("add source", "add file", "add url", "sample")):
            return "Plan: store the source, then verify it saved."
        if lower.startswith(("remember question", "list follow", "close follow")):
            return "Plan: update your open follow up list and verify it saved."
        if lower.startswith("claims"):
            return "Plan: extract numeric, dated, and strong verb claims from that source."
        if lower in ("briefing", "daily briefing"):
            return "Plan: gather today's sources, open follow ups, and top claims."
        if lower.startswith("ask") or lower.endswith("?"):
            return "Plan: search your sources, rank matching sentences, cite each claim."
        if "summar" in lower or lower.startswith("brief"):
            return "Plan: pull the strongest sentences from your sources, with citations."
        if "compare" in lower:
            return "Plan: line up shared topics, unique points, and possible numeric conflicts."
        if "credib" in lower:
            return "Plan: run the credibility checklist on that source."
        if "follow" in lower:
            return "Plan: check open follow ups and gaps between sources."
        return "Plan: understand the request, use the right tool, report back."

    def _dispatch(self, text, lower):
        if not text or lower in ("help", "commands"):
            return "help", HELP_TEXT, True

        if lower.startswith("sample sources"):
            added = []
            for title, body in SAMPLE_SOURCES:
                source, outcome = self.add_source(title, body, "sample")
                if source:
                    added.append("[%s] %s" % (source["id"], title))
            return "add_source", "Loaded sample sources: %s. Try: ask what does solar cost per watt?" % ", ".join(added), True

        if lower.startswith("add source"):
            rest = text[len("add source"):].strip()
            if ":" in rest:
                title, body = rest.split(":", 1)
            else:
                title, body = "Pasted source", rest
            source, outcome = self.add_source(title, body)
            if source is None:
                return "add_source", outcome, False
            reply, verified = outcome
            return "add_source", reply, verified

        if lower.startswith("add file"):
            path = text[len("add file"):].strip().strip('"')
            try:
                body = Path(path).read_text(encoding="utf-8", errors="replace")
            except Exception:
                return "add_source", "I could not read that file. Check the path and try again.", False
            source, outcome = self.add_source(Path(path).stem, body, "file %s" % path)
            if source is None:
                return "add_source", outcome, False
            reply, verified = outcome
            return "add_source", reply, verified

        if lower.startswith("add url"):
            url = text[len("add url"):].strip()
            title, body, error = self.fetch_url(url)
            if error:
                return "add_source", error, False
            source, outcome = self.add_source(title, body, "url %s" % url)
            if source is None:
                return "add_source", outcome, False
            reply, verified = outcome
            return "add_source", reply, verified

        if lower in ("list sources", "sources"):
            if not self.state["sources"]:
                return "list_sources", "No sources yet. Say sample sources, or add source with a title and text.", True
            lines = ["Your sources:"]
            for s in self.state["sources"]:
                lines.append("- [%s] %s (%s)" % (s["id"], s["title"], s["origin"]))
            return "list_sources", "\n".join(lines), True

        if lower.startswith("ask "):
            return "ask", self.ask(text[4:].strip()), True

        if lower.startswith("summarize") or lower.startswith("summarise"):
            rest = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else "all"
            if rest.lower() == "all":
                return "summarize", self.brief(), True
            source = self.find_source(rest)
            if not source:
                return "summarize", "I cannot find that source. Say list sources to see the ids.", False
            return "summarize", self.summarize_source(source), True

        if lower in ("brief", "research brief"):
            return "brief", self.brief(), True

        if lower.startswith("claims"):
            ref = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
            source = self.find_source(ref)
            if not source:
                return "claims", "Tell me which source, like claims S1.", False
            return "claims", self.key_claims(source), True

        if lower.startswith("compare"):
            refs = re.findall(r"\bS\d+\b", text, flags=re.IGNORECASE)
            if len(refs) < 2:
                return "compare", "Name two sources, like compare S1 and S2.", False
            first, second = self.find_source(refs[0]), self.find_source(refs[1])
            if not first or not second:
                return "compare", "One of those source ids is not in your library.", False
            return "compare", self.compare(first, second), True

        if lower.startswith("credibility"):
            ref = text.split(None, 1)[1].strip() if len(text.split(None, 1)) > 1 else ""
            source = self.find_source(ref)
            if not source:
                return "credibility", "Tell me which source, like credibility S1.", False
            return "credibility", self.credibility(source), True

        if lower.startswith("remember question"):
            question = text[len("remember question"):].strip()
            if not question:
                return "followup", "Give me the question to remember.", False
            self.state["followups"].append(
                {"question": question, "status": "open", "created_at": _now_iso()}
            )
            verified = self._save()
            return "followup", "Saved as an open follow up: %s" % question, verified

        if lower in ("list follow ups", "follow ups", "open follow ups"):
            open_qs = [f for f in self.state["followups"] if f["status"] == "open"]
            if not open_qs:
                return "followup", "No open follow ups. Say remember question to save one.", True
            lines = ["Open follow ups:"]
            for i, item in enumerate(open_qs, 1):
                lines.append("%d. %s" % (i, item["question"]))
            return "followup", "\n".join(lines), True

        if lower.startswith("close follow up"):
            match = re.search(r"(\d+)", lower)
            open_qs = [f for f in self.state["followups"] if f["status"] == "open"]
            if not match or not (1 <= int(match.group(1)) <= len(open_qs)):
                return "followup", "Say close follow up with the number from list follow ups.", False
            item = open_qs[int(match.group(1)) - 1]
            item["status"] = "closed"
            verified = self._save()
            return "followup", "Closed follow up: %s" % item["question"], verified

        if lower.startswith("follow up questions") or lower.startswith("followup questions"):
            return "followup", self.follow_up_questions(), True

        if lower in ("briefing", "daily briefing"):
            return "briefing", self.briefing(), True

        if lower.startswith("set preference"):
            rest = text[len("set preference"):].strip()
            match = re.match(r"(.+?)\s+(?:to|=)\s+(.+)$", rest) or re.match(r"(.+?)\s+(\S+)$", rest)
            if not match:
                return "memory", "Say it like: set preference brief length short.", False
            key, value = match.group(1).strip().lower(), match.group(2).strip()
            self.state["preferences"][key] = value
            verified = self._save()
            return "memory", "Remembered: %s is %s." % (key, value), verified

        if lower in ("what do you remember", "memory", "preferences", "show preferences"):
            if not self.state["preferences"]:
                return "memory", "No saved preferences yet. Say set preference brief length short.", True
            lines = ["Saved preferences:"]
            for key in sorted(self.state["preferences"]):
                lines.append("- %s: %s" % (key, self.state["preferences"][key]))
            return "memory", "\n".join(lines), True

        if lower in ("clear memory", "forget preferences"):
            self.state["preferences"] = {}
            verified = self._save()
            return "memory", "Preferences cleared. Your sources and follow ups are untouched.", verified

        if lower.startswith("speak"):
            spoken = text[len("speak"):].strip()
            return "voice", speak(spoken or "CitePilot is ready."), True

        # Anything else: try sources first, then Gemini synthesis, then honesty.
        if self.state["sources"] and self._ranked_sentences(text):
            return "ask", self.ask(text), True
        answer, note = self.gemini_answer(text)
        if answer:
            return "answer", answer, True
        if self.gemini_key:
            return "answer", note + "\n" + self.ask(text), False
        return (
            "answer",
            "Offline demo mode: no Gemini key is set, so I only answer from "
            "your sources.\n" + self.ask(text),
            True,
        )


def speak(text):
    """Voice output where the platform allows; honest typed fallback."""
    text = (text or "").strip()
    if not text:
        return "Nothing to speak."
    for engine, args in (
        ("say", ["say", text]),
        ("espeak", ["espeak", text]),
        ("spd-say", ["spd-say", text]),
    ):
        if shutil.which(engine):
            try:
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return "Speaking aloud with %s." % engine
            except Exception:
                break
    if os.name == "nt":
        try:
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('%s')"
                % text.replace("'", "''")
            )
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", script],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return "Speaking aloud with Windows speech."
        except Exception:
            pass
    return (
        "Voice output is not available on this device, so here is the text "
        "instead: %s" % text
    )
