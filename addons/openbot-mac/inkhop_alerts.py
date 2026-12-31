#!/usr/bin/env python3
"""Inkhop OpenBot alerts for Mac: one call per new question, plus a quiet card until it is handled.

Reads the local OpenBot database (read only) and, if you name one, a local open.json file.
It opens no network connection of its own; only a `fetch` command that you name in settings.json can.
It never answers, approves or sends anything. The optional Kokoro voice runs
model files that you supply, on this Mac. The watcher itself uses only the standard library and runs on the Python that comes with the Mac developer tools (3.9 or newer).
"""
import argparse
import ctypes
import hashlib
import json
import math
import os
import plistlib
import re
import secrets
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.expanduser("~/Library/Application Support/OpenBot/openbot.db")
DEFAULT_STATE = os.path.expanduser("~/Library/Application Support/Inkhop Alerts")
SAMPLES = os.path.normpath(os.path.join(HERE, "..", "..", "samples"))

CHIMES = ("Ping", "Glass", "Tink")
ICONS = ("pencil", "clapper", "paper-plane", "headset-cube", "round-face")
PACK = os.path.normpath(os.path.join(HERE, "..", "..", "market", "mascots", "pack"))     # optional, see README
# The mascot names a card may use. cards.swift holds the same lists.
SENDERS = ("claude", "codex", "copilot", "deepseek", "dot", "gemini", "gemma", "glm", "gpt", "grok", "kimi",
           "llama", "local", "mistral", "perplexity", "qwen")
ACTIONS = ("approval", "question", "review", "completed")
# Words in a model name, and the mascot each one stands for.
FAMILIES = (("codex", "codex"), ("claude", "claude"), ("gemma", "gemma"), ("gemini", "gemini"), ("glm", "glm"),
            ("gpt", "gpt"), ("grok", "grok"), ("kimi", "kimi"), ("llama", "llama"), ("mistral", "mistral"),
            ("mixtral", "mistral"), ("deepseek", "deepseek"), ("qwen", "qwen"), ("perplexity", "perplexity"),
            ("sonar", "perplexity"))
NEEDS = ("approval", "review", "answer")
GENERIC_PROMPT = "A question card waits for you. Open that chat to read it."

WINDOW = timedelta(days=7)             # how far back the database is read
FEED_MAX_AGE = 20 * 60                 # seconds; an older feed starts no new call
FEED_MAX_BYTES = 2 * 1024 * 1024
SETTINGS_BYTES = 64 * 1024
LABEL = "io.github.varunmoka28.inkhop.cards"       # this add-on's login item
FULL_LABEL = "io.github.varunmoka28.inkhop.alerts"     # a fuller InkHop's login item, never touched
AGENTS = os.path.expanduser("~/Library/LaunchAgents")
FETCH_SECONDS = 25                     # how long your fetch command may run
KEEP = 7 * 86400                       # how long "already called" and "dismissed" are remembered
QUESTION_CHARS = 250
OWN_KEYS = ("local:", "prompt:", "feed:", "feed2:")   # question keys made here
SOUND_LIMIT = 29.0                     # seconds; macOS system sounds are meant to be 30 seconds or shorter
STOP_WAIT = 30                         # seconds that `stop` waits for the watcher to leave
ANSWER_TYPES = (None, "agentMessage", "final_answer")   # OpenBot's plain agent answers

SAFE_LINK = re.compile(
    r"openbot://chat/(?:local|[A-Za-z0-9-]{1,64})/[A-Za-z0-9][A-Za-z0-9_-]{0,126}"
    r"(?:\?thread=[A-Za-z0-9_-]{1,200})?")
ASK = re.compile(r"INKHOP ASK ([A-Za-z0-9][A-Za-z0-9._-]{0,63})(?: \[(approval|review|answer)\])?: (\S.*)")
DONE = re.compile(r"INKHOP DONE ([A-Za-z0-9][A-Za-z0-9._-]{0,63})\s*")
JOB_ID = r"[A-Za-z][A-Za-z0-9-]{0,63}"
COMPLETE = re.compile(r"INKHOP COMPLETE (" + JOB_ID + r"): (\S.*)")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")


class SourceError(Exception):
    """A source could not be read. The last good list stays."""


class Stop(BaseException):
    """Raised by SIGINT and SIGTERM so that cleanup runs."""


class LoginError(Exception):
    """The login item was not changed."""


class StateError(Exception):
    """state.json cannot be read. It stays as it is and nothing starts."""


class SettingsError(ValueError):
    """settings.json is wrong. Nothing starts with only half of it."""


def digest(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def clean(text, limit=QUESTION_CHARS):
    """One plain line. Removes speech commands such as [[volm 1]] and control characters."""
    if not isinstance(text, str):
        return ""
    text = re.sub(r"\[\[.*?\]\]", " ", text, flags=re.S).replace("[[", " ").replace("]]", " ")
    text = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(text.split())[:limit]


def safe_link(link):
    return link if isinstance(link, str) and SAFE_LINK.fullmatch(link) else ""


def completion_summary(value):
    """Check the original result before cleanup can shorten or flatten it."""
    if not isinstance(value, str) or not 1 <= len(value) <= 120 or not value.isprintable():
        return ""
    return clean(value)


def markers(text):
    """Only an unquoted, unindented final line outside a fence can report completion."""
    if not isinstance(text, str):
        return
    fence = ""
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    for index, line in enumerate(lines):
        found = FENCE.match(line)
        if fence:
            if found and found.group(1).startswith(fence) and not line[found.end():].strip():
                fence = ""
            continue
        if found:
            fence = found.group(1)
            continue
        ask = ASK.fullmatch(line.rstrip())
        if ask:
            yield ("ask", ask.group(1), ask.group(2) or "answer", ask.group(3))
            continue
        done = DONE.fullmatch(line)
        if done:
            yield ("done", done.group(1))
        elif index == len(lines) - 1:
            complete = COMPLETE.fullmatch(line)
            if complete:
                summary = completion_summary(complete.group(2))
                if summary:
                    yield ("complete", complete.group(1), summary)


def model_sender(agent):
    """The mascot for an agent's provider and model as OpenBot records them, or "" when neither says."""
    provider, model = (str(agent.get(field) or "").lower() for field in ("provider", "model"))
    if provider in ("codex", "copilot"):        # these apps have their own mascot, whatever model they run
        return provider
    for word, sender in FAMILIES:
        if word in model:
            return sender
    return provider if provider in SENDERS else ""


def mascot(i):
    """"sender/action" from the fixed lists for one card, or "" when the pack has no such picture."""
    sender = i.get("sender") or SENDERS[int(digest(i["caller"]), 16) % len(SENDERS)]
    action = "completed" if "summary" in i else {"approval": "approval", "review": "review"}.get(i["needs"], "question")
    return "%s/%s" % (sender, action) if os.path.isfile(os.path.join(PACK, sender, action + ".gif")) else ""


def item(key, caller, needs, question, link="", channel="", thread="", sender=""):
    result = {"key": key, "caller": clean(caller, 80) or "OpenBot", "needs": needs if needs in NEEDS else "answer",
              "question": clean(question), "link": safe_link(link), "channel": clean(channel, 120),
              "thread": clean(thread, 120)}
    if sender:
        result["sender"] = sender
    return result


def completion(source, place, author, job, summary, details):
    # Keep the Swift card body field. Only questions have a "needs" value.
    identity = json.dumps([source, place, author, job], separators=(",", ":"))
    key = "complete:" + hashlib.sha256(identity.encode()).hexdigest()
    caller, link, channel, thread, *sender = details
    result = {"key": key, "caller": clean(caller, 80) or "OpenBot", "summary": summary,
              "link": safe_link(link), "channel": clean(channel, 120), "thread": clean(thread, 120)}
    if sender and sender[0]:
        result["sender"] = sender[0]
    return result


def title(i):
    if "summary" in i:
        return "Completed: " + i["caller"]
    return "%s needs your %s" % (i["caller"], i["needs"])


def _object(text):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _dict(value):
    return value if isinstance(value, dict) else {}


def request_tag(request):
    """OpenBot request ids are numbers (0 included) or strings. Returns "" for anything else."""
    if type(request) is int:
        return "n%d" % request
    if isinstance(request, str) and request:
        return "s" + request
    return ""


def protected(value):
    """Privacy can be flagged on the envelope, the message, the prompt, a single question or a feed row."""
    pending = [value]
    while pending:
        part = pending.pop()
        if isinstance(part, dict):
            if any(part.get(flag) for flag in ("private", "isPrivate", "secret", "isSecret", "hidden", "isHidden",
                                               "sensitive", "isSensitive", "redacted", "isRedacted")):
                return True
            if part.get("visibility") in ("private", "secret", "hidden"):
                return True
            pending.extend(part.values())
        elif isinstance(part, list):
            pending.extend(part)
    return False


def redact(i):
    """Leave a card that names nothing: not the question, the caller or the place."""
    i.update(question=GENERIC_PROMPT, caller="OpenBot", link="", channel="", thread="")
    i.pop("body", None)
    i.pop("sender", None)
    return i


def question_identity(place, number=None, text="", at=None, local=False):
    """The key a fuller InkHop gives a question. Its saved crosses and private marks use it."""
    def field(value):
        if isinstance(value, str):
            return value.strip()
        return str(value) if type(value) is int or (type(value) is float and math.isfinite(value)) else ""

    request = field(number) if type(number) in (str, int) else ""
    event = ["request", request] if request else ["event", field(at), text.strip() if isinstance(text, str) else ""]
    encoded = json.dumps(["local" if local else "feed", field(place), event], separators=(",", ":"))
    return hashlib.sha256(encoded.encode("ascii")).hexdigest()


def local_key(kind, *parts):
    return kind + ":" + question_identity(json.dumps(parts, separators=(",", ":")), "native", local=True)


def question_text(questions):
    """The words of a prompt card. A private prompt is never shown or spoken."""
    if not isinstance(questions, list) or protected(questions):
        return GENERIC_PROMPT
    words = " ".join(filter(None, (clean(_dict(q).get("question")) for q in questions)))
    return words or GENERIC_PROMPT


def removed(message):
    return any(message.get(flag) for flag in ("deleted", "superseded", "archived"))


def normal_answer(message):
    return (not protected(message) and message.get("status") == "completed" and message.get("itemType") in ANSWER_TYPES
            and not message.get("questionPrompt") and not message.get("subagents") and not message.get("plan"))


def _read_db(db, since):
    channels = {c: _object(j) for c, j in db.execute("select channel_id, channel_json from projection_channels")}
    agents = {a: _object(j) for a, j in db.execute("select agent_id, agent_json from projection_agents")}
    names = {a: record.get("name") for a, record in agents.items()}
    senders = {a: model_sender(record) for a, record in agents.items()}
    titles = {t: (a, n) for t, a, n in db.execute("select thread_id, agent_id, title from projection_threads")}
    sidebar, archived = {}, set()
    for t, title, archived_at in db.execute("select thread_id, title, archived_at from projection_agent_threads"):
        sidebar[t] = title
        if archived_at is not None:
            archived.add(t)
    contexts, sessions = {}, {}             # internal channel thread <-> (channel, agent)
    for cid, agent, tid in db.execute("select channel_id, agent_id, thread_id from projection_channel_contexts"):
        contexts[tid] = (cid, agent)
        sessions[(cid, agent)] = tid

    def root(cid):
        parent = channels.get(cid, {}).get("parentChannelId")
        return channels.get(parent) if parent else None

    def closed_channel(cid):
        return cid not in channels or bool(channels[cid].get("archived") or (root(cid) or {}).get("archived"))

    def channel_place(cid, agent):
        """Caller name, link, channel name, channel sub-thread and mascot sender."""
        channel, parent = channels[cid], root(cid)
        top = parent or channel
        name = top.get("name")
        sub = (channel.get("name") or "") if parent else ""
        lead = top.get("leadAgentId")
        if not clean(name):
            name, lead = "unnamed channel", None
        caller = "%s in #%s%s" % (names.get(agent) or "an agent", name, " > " + sub if sub else "")
        return (caller, "openbot://chat/local/%s" % lead if lead else "", name, sub, senders.get(agent, ""))

    def thread_place(tid):
        agent = titles.get(tid, ("", ""))[0]
        bot = names.get(agent) or "an agent"
        main = tid == "openbot-thread-%s" % agent
        caller = "chat with %s" % bot if main else "%s (%s)" % (sidebar.get(tid) or titles.get(tid, ("", ""))[1]
                                                                 or "a thread", bot)
        link = "openbot://chat/local/%s%s" % (agent, "" if main else "?thread=" + tid) if agent else ""
        return (caller, link, "", "", senders.get(agent, ""))

    asked = {}          # (place, author, question id) -> (needs, question, place details); only DONE closes one
    found, done, pending = {}, set(), {}    # prompt cards, by (thread, turn, request)

    completed = {}

    def note(place, author, text, details, source, eligible):
        for marker in markers(text):
            key = (place, author, marker[1])
            if marker[0] == "ask":
                asked[key] = (marker[2], clean(marker[3]), details)
            elif marker[0] == "done":
                asked.pop(key, None)
            elif eligible and clean(author):
                result = completion(source, *key, marker[2], details)
                completed[result["key"]] = result

    # A removed copy is not an answer: a live replacement with the same request still asks.
    removed_prompts, shown_in_channel, removed_in_channel = set(), set(), set()
    private_prompts = set()     # one flagged copy hides every copy

    def card(tid, turn, message, details, gone, in_channel=False, envelope=None):
        prompt = _dict(message.get("questionPrompt"))
        tag = request_tag(prompt.get("requestId"))
        if not (tag and isinstance(turn, str) and turn):
            return
        key = (tid, turn, tag)
        if protected(message) or protected(envelope):
            private_prompts.add(key)
        if gone:
            removed_prompts.add(key)
            if in_channel:
                removed_in_channel.add(key)
            return
        if "resolution" not in prompt:
            return
        if in_channel:
            shown_in_channel.add(key)
        if prompt["resolution"] is not None:
            done.add(key)
        else:
            found.setdefault(key, (question_text(prompt.get("questions")), details))

    # Channel history. SQLite filters by time and content, so little reaches Python.
    for cid, raw in db.execute(
            "select channel_id, message_json from projection_channel_messages where "
            "case when json_valid(message_json) then json_extract(message_json,'$.message.createdAt') >= ? "
            "else 0 end and (instr(message_json,'INKHOP ')>0 or instr(message_json,'\"questionPrompt\"')>0) "
            "order by channel_id, sequence", (since,)):
        data = _object(raw)
        message, author = _dict(data.get("message")), _dict(data.get("author"))
        agent = author.get("id")
        if author.get("kind") != "agent" or not isinstance(agent, str) or closed_channel(cid):
            continue
        gone = removed(data) or removed(message)
        details = channel_place(cid, agent)
        if message.get("questionPrompt"):
            tid = sessions.get((cid, agent)) or "channel:%s:%s" % (cid, agent)
            if tid not in archived:
                card(tid, message.get("turnId"), message, details, gone, in_channel=True, envelope=data)
        elif not gone and not protected(data) and normal_answer(message):
            note(cid, agent, message.get("text"), details, "channel",
                 sessions.get((cid, agent)) not in archived)

    # Markers in agent threads. Internal channel threads only repeat the channel history.
    for tid, raw in db.execute(
            "select thread_id, message_json from projection_thread_messages where author='assistant' "
            "and status='completed' and (item_type is null or item_type in ('agentMessage','final_answer')) "
            "and created_at >= ? and instr(message_json,'INKHOP ')>0 order by created_at, ordinal", (since,)):
        if tid not in archived and tid not in contexts:
            message = _object(raw)
            if not removed(message) and normal_answer(dict(message, status="completed")):
                note(tid, titles.get(tid, ("", ""))[0], message.get("text"), thread_place(tid), "thread",
                     message.get("status", "completed") == "completed")

    def prompt_place(tid):
        """None when the thread or its channel is archived."""
        if tid in archived:
            return None
        if tid in contexts:
            cid, agent = contexts[tid]
            return None if closed_channel(cid) else channel_place(cid, agent)
        return thread_place(tid)

    for tid, turn, raw in db.execute(
            "select thread_id, turn_id, message_json from projection_thread_messages "
            "where item_type='question_prompt' and created_at >= ? order by created_at, ordinal", (since,)):
        details, message = prompt_place(tid), _object(raw)
        if details:
            card(tid, message.get("turnId") or turn, message, details, removed(message))

    # Activities carry only ids. They serve as a general fallback when no prompt message is stored.
    for tid, turn, kind, raw in db.execute(
            "select thread_id, turn_id, activity_type, payload_json from projection_thread_activities "
            "where activity_type in ('prompt.requested','prompt.resolved') and created_at >= ? "
            "order by last_event_sequence", (since,)):
        payload = _object(raw)
        tag, turn = request_tag(payload.get("requestId")), payload.get("turnId") or turn
        if not (tag and isinstance(turn, str) and turn):
            continue
        key = (tid, turn, tag)
        if protected(payload):
            private_prompts.add(key)
        if kind == "prompt.resolved":
            done.add(key)
        else:
            details = prompt_place(tid)
            if details:
                pending[key] = (GENERIC_PROMPT, details)

    result = []
    for (place, author, qid), (needs, question, details) in asked.items():
        row = item("local:%s:%s:%s" % (place, author, qid), details[0], needs, question, *details[1:])
        row["aliases"] = [local_key("ask", source, place, author, qid) for source in ("channel", "thread")]
        result.append(row)
    # A removed prompt silences its stale activity, and its thread copy unless the channel still shows one.
    for key in removed_prompts:
        pending.pop(key, None)
    for key in removed_in_channel - shown_in_channel:
        found.pop(key, None)
    for key, (question, details) in {**pending, **found}.items():
        if key in done:
            continue
        tid, turn, tag = key
        row = item("prompt:%s:%s:%s" % key, details[0], "answer", question, *details[1:])
        if tid.startswith("channel:"):
            scopes = [tuple(tid.split(":", 2))]
        else:
            scopes = [("channel", *contexts[tid])] if tid in contexts else []
            scopes.append(("thread", tid))
        row["aliases"] = [local_key("native", scope, turn, tag) for scope in scopes]
        row["probe"] = local_key("privacy", "any", turn, tag)     # a private copy a fuller InkHop saw elsewhere
        result.append(redact(row) if key in private_prompts else row)
    result.extend(completed.values())
    return result


class DatabaseSource:
    name = "database"

    def __init__(self, path=DEFAULT_DB):
        self.path = os.path.abspath(path)

    def read(self, now):
        if not os.path.isfile(self.path):
            raise SourceError("OpenBot database not found at %s" % self.path)
        since = (datetime.fromtimestamp(now, timezone.utc) - WINDOW).strftime("%Y-%m-%dT%H:%M:%S")
        uri = "file:%s?mode=ro" % self.path.replace("%", "%25").replace("?", "%3f").replace("#", "%23").replace(" ", "%20")
        try:
            db = sqlite3.connect(uri, uri=True, timeout=5)
            try:
                return _read_db(db, since)
            finally:
                db.close()
        except (sqlite3.Error, TypeError, AttributeError) as error:
            raise SourceError("Could not read the OpenBot database (%s). OpenBot may have changed its layout."
                              % type(error).__name__)


def _feed_time(value, *, completion=False):
    if not isinstance(value, str):
        raise ValueError("no time")
    text = value if completion else value.strip()
    if completion and not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?"
            r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?", text):
        raise ValueError("invalid completion timestamp")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # Older Python versions require three or six fractional digits.
    text = re.sub(r"(?<=:[0-9]{2}:[0-9]{2})\.([0-9]+)(?=[+-]|$)",
                  lambda m: "." + m[1][:6].ljust(6, "0"), text)
    stamp = datetime.fromisoformat(text)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def _missing_channel(entry):
    thread = entry.get("channelThread")
    name = entry.get("channelName")
    has_thread = bool(thread.strip() if isinstance(thread, str) else thread)
    return (has_thread or name not in (None, "")) and not clean(name)


def _feed_place(entry, by):
    where = entry["where"]
    channel = entry.get("channelName")
    link = entry.get("link")
    if _missing_channel(entry):
        link = ""
    elif clean(channel):
        link = safe_link(entry.get("switchLink")) or link
    return ("%s in %s" % (by, clean(where, 60)) if by else where, link, channel, entry.get("channelThread"))


def _feed_item(entry):
    if not isinstance(entry, dict) or "completionId" in entry:
        return None
    if any(clean(entry.get(field)).lower() in ("complete", "completed", "completion")
           for field in ("kind", "type", "needs")):
        return None
    where, place, question = entry.get("where"), entry.get("place"), entry.get("question")
    if not (clean(where) and clean(place) and clean(question)):
        return None
    number = entry.get("number")
    number = clean(str(number), None) if type(number) in (int, str) else ""
    by = clean(entry.get("by"), None)
    # Identity uses the whole text: cut to length, two questions could look the same.
    whole = (clean(place, None), by, number or clean(question, None))
    cut = any(len(field) >= limit for field, limit in zip(whole, (200, 40, 40 if number else QUESTION_CHARS)))
    # The card gets the whole wording and its terms; the spoken alert stays short.
    terms = []
    for field, label in (("for", "For"), ("purpose", "Purpose"), ("cost", "Cost"), ("advice", "Advice"),
                         ("options", "Options"), ("option", "Option"), ("yes", "Yes means"), ("no", "No means")):
        value = clean(entry.get(field), FEED_MAX_BYTES)
        if value:
            terms.append(label + ": " + value)
    # Without a number the terms are part of the identity: one question at two costs is two decisions.
    # Questions without terms keep their key, so saved dismissals still apply.
    if number:
        ident = "#" + number
    elif terms:
        ident = "t" + digest(json.dumps([whole[2]] + terms))
    else:
        ident = "q" + digest(whole[2])
    caller, link, channel, thread = _feed_place(entry, by[:40])
    fields = (whole[0], by, ident)
    if cut or any(":" in field for field in fields):
        # Joined with colons, two questions could share a key, and one cross would hide both.
        # The old reader cut long fields, so a saved key at a limit may belong to another question.
        # Keys below every limit and without colons stay as they were, so saved dismissals still apply.
        key = "feed2:" + hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).hexdigest()
    else:
        key = "feed:%s:%s:%s" % fields
    result = item(key, caller, entry.get("needs"), question, link, channel, thread)
    lines = [clean(question, FEED_MAX_BYTES)] + terms
    if lines != [result["question"]]:
        result["body"] = "\n".join(lines)
    result["aliases"] = _feed_aliases(entry)
    return redact(result) if protected(entry) else result


def _feed_aliases(entry):
    """The keys a fuller InkHop saves for this feed row."""
    found = []
    identity = entry.get("identity")
    if isinstance(identity, str) and re.fullmatch(r"request-v1:[0-9a-f]{64}", identity):
        found.append("feed-v2:" + identity)
    author, number = entry.get("by"), entry.get("number")
    if (author is None or isinstance(author, str)) and (number is None or type(number) in (int, str)):
        scope = json.dumps([entry["place"].strip(), (author or "").strip()], separators=(",", ":"))
        found.append("feed-v2:" + question_identity(scope, number, entry["question"], entry.get("at")))
    return found


def _feed_completion(entry):
    if not isinstance(entry, dict) or "question" in entry or "needs" in entry or _missing_channel(entry):
        return None
    job = entry.get("completionId")
    if not isinstance(job, str) or not re.fullmatch(JOB_ID, job):
        return None
    summary = completion_summary(entry.get("summary"))
    if not summary or not all(clean(entry.get(field)) for field in ("place", "where", "by")):
        return None
    try:
        _feed_time(entry.get("at"), completion=True)
    except (ValueError, OverflowError, OSError):
        return None
    return completion("feed", entry["place"], entry["by"], job, summary,
                      _feed_place(entry, clean(entry["by"], 40)))


class FeedSource:
    def __init__(self, path, name="feed"):
        self.path, self.name = path, name

    def read(self, now):
        try:
            if not os.path.isfile(self.path) or os.path.getsize(self.path) > FEED_MAX_BYTES:
                raise SourceError("The feed file is missing, not a normal file, or larger than 2 MiB.")
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            age = now - _feed_time(data["updated"])
            entries = data["items"]
            if not isinstance(entries, list):
                raise ValueError("items")
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            raise SourceError("The feed file is not valid open.json.")
        if age > FEED_MAX_AGE:
            raise SourceError("The feed is more than 20 minutes old.")
        if age < -300:
            raise SourceError("The feed time is in the future. Check the clock of the computer that writes it.")
        result = [i for i in map(_feed_item, entries) if i]
        completions = data.get("completions")
        if isinstance(completions, list):
            jobs = {}
            for entry in completions:
                job = None if protected(entry) else _feed_completion(entry)
                if job:
                    jobs[job["key"]] = job
            result.extend(jobs.values())
        return result


def _unique(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("an entry is there twice")
    return found


def read_settings(path, needed=False, log=None):
    """`fetch` (a program and its words) and `fetchEvery` (seconds) from your settings.json.
    Other entries are named once and ignored. Without the file there are no settings.
    """
    none = ((), 60)
    if not needed and not os.path.lexists(path):
        return none
    if not os.path.isfile(path):
        raise SettingsError("%s is missing or not a normal file." % path)
    try:
        with open(path, "rb") as handle:
            about = os.fstat(handle.fileno())
            raw = handle.read(SETTINGS_BYTES + 1)
    except OSError as error:
        raise SettingsError("Cannot read %s (%s)." % (path, type(error).__name__))
    if about.st_uid != os.getuid() or stat.S_IMODE(about.st_mode) & 0o022:
        raise SettingsError("%s can name programs that run as you. Make it yours alone: chmod 600." % path)
    if len(raw) > SETTINGS_BYTES:
        raise SettingsError("%s is larger than 64 KiB." % path)
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise SettingsError("%s is not valid JSON with each entry once." % path)
    if not isinstance(data, dict):
        raise SettingsError("%s has to be one JSON object." % path)
    fetch, every = data.get("fetch"), data.get("fetchEvery", 60)
    if "fetch" in data:
        if (not isinstance(fetch, list) or not 1 <= len(fetch) <= 64
                or any(not isinstance(word, str) or not word or "\0" in word for word in fetch)):
            raise SettingsError("settings.json: fetch has to be a list of words, the program first.")
        program = os.path.expanduser(fetch[0])
        if not os.path.isabs(program):
            raise SettingsError("settings.json: fetch has to name its program with the full path.")
        fetch = [program] + fetch[1:]
    if type(every) is not int or not 15 <= every <= 900:
        raise SettingsError("settings.json: fetchEvery has to be a number from 15 to 900.")
    unused = sorted(clean(name, 40) for name in data if name not in ("fetch", "fetchEvery"))
    if unused and log:
        log("settings.json: this version does not use %s." % ", ".join(unused))
    return tuple(fetch or ()), every


def keep_list(raw, path, now):
    """Keep a fetched list when it is whole and recent. Returns what is wrong with it, or nothing."""
    if len(raw) > FEED_MAX_BYTES:
        return "it is larger than 2 MiB"
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        entries, jobs = data["items"], data.get("completions", [])
        if not isinstance(entries, list) or not isinstance(jobs, list):
            raise ValueError("lists")
        if data.get("partial") or data.get("count", len(entries)) != len(entries):
            return "part of the list is missing"
        if not (all(map(_feed_item, entries)) and all(map(_feed_completion, jobs))):
            return "one of its entries is not valid"
        age = now - _feed_time(data["updated"])
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
        return "it is not a valid list"
    if not -300 <= age <= FEED_MAX_AGE:
        return "its time is more than 20 minutes old or in the future"
    try:
        private_dir(os.path.dirname(path))
        handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))      # mode 0600
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(raw)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    except OSError as error:
        return "it could not be saved (%s)" % type(error).__name__
    return ""


class Fetcher:
    """Runs your fetch command now and then, without a shell and without waiting for it."""

    def __init__(self, command, every, target, log, start=subprocess.Popen, clock=time.monotonic):
        self.command, self.every, self.target, self.log = list(command), every, target, log
        self.start, self.clock = start, clock
        self.process = self.output = None
        self.trouble = ""
        self._next = self._until = 0

    def tick(self):
        """Call this about once a second."""
        now = self.clock()
        if self.process is None:
            if now >= self._next:
                self._next, self._until = now + self.every, now + FETCH_SECONDS
                try:
                    self.output = tempfile.TemporaryFile()
                    self.process = self.start(self.command, stdin=subprocess.DEVNULL, stdout=self.output,
                                              stderr=subprocess.DEVNULL, start_new_session=True)
                except (OSError, ValueError) as error:
                    self.close()
                    self._say("the command did not start (%s)" % type(error).__name__)
            return
        code = self.process.poll()
        if code is None:
            if now >= self._until:
                trouble = "it took longer than %d seconds" % FETCH_SECONDS
            elif os.fstat(self.output.fileno()).st_size > FEED_MAX_BYTES:
                trouble = "it is larger than 2 MiB"
            else:
                return
        elif code:
            trouble = "the command failed (%d)" % code
        else:
            self.output.seek(0)
            trouble = keep_list(self.output.read(FEED_MAX_BYTES + 1), self.target, time.time())
        self.close()
        self._say(trouble)

    def _say(self, trouble):
        if trouble and trouble != self.trouble:
            self.log("Your list could not be fetched: %s. The last good one stays." % trouble)
        elif self.trouble and not trouble:
            self.log("Your list can be fetched again.")
        self.trouble = trouble

    def once(self, stopped=lambda: False):
        """One fetch, waited for unless `stopped` says to leave. Returns what was wrong with it, or nothing."""
        self.tick()
        while self.process is not None:
            if stopped():
                self.close()
                break
            time.sleep(0.2)
            self.tick()
        return self.trouble

    def close(self):
        if self.process is not None and self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)      # also what the command started
            except OSError:
                self.process.kill()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if self.output is not None:
            self.output.close()
        self.process = self.output = None


def private_dir(path):
    """Create a private folder. Permissions are changed only on the add-on's own folder."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if path == DEFAULT_STATE:
        os.chmod(path, 0o700)


def write_private(path, value):
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))      # mkstemp creates it with mode 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(value, out)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read_times(path):
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, (int, float))}


def read_state(path):
    """state.json: our two tables, plus whatever a fuller InkHop keeps in it."""
    try:
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
    except FileNotFoundError:
        return {"called": {}, "dismissed": {}}
    except (OSError, ValueError, RecursionError):
        saved = None
    try:
        tables = [saved["called"], saved["dismissed"], saved.get("private", {})]
        if all(isinstance(t, dict) and all(type(v) in (int, float) for v in t.values()) for t in tables):
            return saved
    except (KeyError, TypeError, AttributeError):
        pass
    raise StateError("Cannot read %s. It is left as it is, and alerts do not start. Keep a copy, then move it away."
                     % path)


def marked(table, i):
    return any(key in table for key in (i["key"], *i.get("aliases", ())))


def keep_private(items, private):
    """Apply the private marks a fuller InkHop saved."""
    for i in items:
        keys = (i["key"], *i.get("aliases", ()), i.get("probe"))
        if "needs" in i and any(k and (k in private or "shadow:%s" % k in private) for k in keys):
            redact(i)
    return items


class Watcher:
    """Decides what gets called and what stays on a card. `call` and `log` are passed in."""

    def __init__(self, sources, state_dir, call, log=None):
        self.sources, self.call = sources, call
        self.log = log or (lambda text: print(text, file=sys.stderr))
        private_dir(state_dir)
        self.state_file = os.path.join(state_dir, "state.json")
        self.dismissed_file = os.path.join(state_dir, "dismissed.json")
        self.cards_file = os.path.join(state_dir, "cards.json")
        saved = read_state(self.state_file)
        self.called, self.dismissed = dict(saved["called"]), dict(saved["dismissed"])
        self.kept = {name: value for name, value in saved.items() if name not in ("called", "dismissed")}
        self.good, self.previous, self.errors = {}, {}, {}
        self.cards = None

    def poll(self, now):
        """One pass. Returns the item that was called, or None."""
        ready, shown = [], []
        for source in self.sources:
            name = source.name
            try:
                items = source.read(now)
            except SourceError as error:
                if self.errors.get(name) != str(error):
                    self.errors[name] = str(error)
                    self.log(str(error))
                self.previous.pop(name, None)
                shown += [dict(i, stale=True) for i in self.good.get(name, [])]
                continue
            if self.errors.pop(name, None):
                self.log("The %s can be read again." % name)
            items = list({i["key"]: i for i in items}.values())      # ring and show the same record
            keep_private(items, self.kept.get("private", {}))
            questions = [i for i in items if "needs" in i]
            if name not in self.good:            # first good read in this run: show, never call
                for i in questions:
                    self.called[i["key"]] = now
            else:                                # call only what was the same on two reads in a row
                ready += [i for i in questions if i["key"] in self.previous.get(name, ())]
            self.good[name] = items
            self.previous[name] = {i["key"] for i in questions}
            shown += items

        for key, at in read_times(self.dismissed_file).items():
            self.dismissed.setdefault(key, at)
        for i in shown:                          # still open: keep remembering it
            for table in (self.called, self.dismissed):
                for key in (i["key"], *i.get("aliases", ())):
                    if key in table:
                        table[key] = now
        # Only our own kinds of key age out. Any other mark, such as a fuller InkHop's, is never deleted.
        self.called, self.dismissed = ({k: v for k, v in table.items() if not k.startswith(OWN_KEYS) or now - v < KEEP}
                                       for table in (self.called, self.dismissed))

        visible = [i for i in shown if not marked(self.dismissed, i)]
        self._write_cards(visible)
        next_call = next((i for i in ready if not marked(self.called, i) and not marked(self.dismissed, i)), None)
        if next_call:
            self.called[next_call["key"]] = now     # saved before playing, so it can never ring twice
        write_private(self.state_file, dict(self.kept, called=self.called, dismissed=self.dismissed))
        if next_call:
            try:
                self.call(next_call)
            except Exception as error:              # a sound failure must not end the watcher
                self.log("The call could not be played (%s). The card stays." % type(error).__name__)
        return next_call

    def _write_cards(self, visible):
        cards = [{"key": i["key"], "title": title(i) + (" (not refreshed)" if i.get("stale") else ""),
                  "question": i.get("summary") or i.get("body") or i["question"],
                  "link": i["link"], "channel": i["channel"], "thread": i["thread"],
                  "icon": ICONS[int(digest(i["caller"]), 16) % len(ICONS)], "mascot": mascot(i)} for i in visible]
        if cards != self.cards:
            write_private(self.cards_file, {"cards": cards})
            self.cards = cards


def play(path, seconds):
    """Play a sound file through AudioToolbox and wait for it."""
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    audio = ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")
    cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    audio.AudioServicesCreateSystemSoundID.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    audio.AudioServicesPlaySystemSound.argtypes = [ctypes.c_uint32]
    audio.AudioServicesDisposeSystemSoundID.argtypes = [ctypes.c_uint32]
    name = os.fsencode(path)
    url = cf.CFURLCreateFromFileSystemRepresentation(None, name, len(name), False)
    if not url:
        raise OSError("no sound URL")
    sound = ctypes.c_uint32(0)
    try:
        if audio.AudioServicesCreateSystemSoundID(url, ctypes.byref(sound)) != 0:
            raise OSError("sound not loaded")
    finally:
        cf.CFRelease(url)
    try:
        audio.AudioServicesPlaySystemSound(sound)
        time.sleep(seconds)
    finally:
        audio.AudioServicesDisposeSystemSoundID(sound)


def wave_seconds(path):
    with wave.open(path, "rb") as sound:
        return sound.getnframes() / float(sound.getframerate())


class Caller:
    """One chime, then the caller and the question. Text goes to the speech tool on standard input."""

    def __init__(self, silent=False, voice="mac", chime=None, kokoro_dir=None, kokoro_python=None, log=None):
        self.silent, self.voice, self.chime = silent, voice, chime
        self.kokoro_dir, self.kokoro_python = kokoro_dir, kokoro_python or sys.executable
        self.log = log or (lambda text: print(text, file=sys.stderr))

    def __call__(self, i):
        if self.silent:
            return
        text = clean("%s needs your %s: %s" % (i["caller"], i["needs"], i["question"]), 360)
        chime = self.chime or CHIMES[int(digest(i["caller"]), 16) % len(CHIMES)]
        try:
            play("/System/Library/Sounds/%s.aiff" % chime, 1.5)
        except OSError:
            self.log("The chime could not be played.")
        with tempfile.TemporaryDirectory() as folder:       # removed right after playing
            out = os.path.join(folder, "call.wav")
            seconds = self._speak(text, out)
            if seconds > SOUND_LIMIT:
                seconds = self._speak(clean("%s needs your %s. The question is long. Read it on the card."
                                            % (i["caller"], i["needs"]), 200), out)
            if seconds > SOUND_LIMIT:
                self.log("The speech was too long to play. Read the card.")
                return
            play(out, seconds + 0.3)

    def _speak(self, text, out):
        """Write the speech to `out` and return its length. Words go on standard input only."""
        if not (self.voice == "kokoro" and self._kokoro(text, out)):
            subprocess.run(["/usr/bin/say", "-o", out, "--data-format=LEI16@22050"],
                           input=text.encode("utf-8"), check=True, timeout=60)
        return wave_seconds(out)

    def _kokoro(self, text, out):
        try:
            subprocess.run([self.kokoro_python, "-I", os.path.join(HERE, "kokoro_say.py"), self.kokoro_dir or "", out],
                           input=text.encode("utf-8"), check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if wave_seconds(out) <= 0:
                raise OSError("empty")
            return True
        except (OSError, subprocess.SubprocessError, wave.Error, EOFError):
            self.log("Kokoro did not work, so the Mac voice is used. Check --kokoro-python and --kokoro-dir.")
            return False


class CardApp:
    """Starts the compiled card window and ends it with the watcher."""

    def __init__(self, binary, watcher, log):
        self.binary, self.watcher, self.log, self.process, self.warned = binary, watcher, log, None, False

    def keep(self):
        if not self.watcher.cards or (self.process and self.process.poll() is None):
            return
        if not os.access(self.binary, os.X_OK):
            if not self.warned:
                self.warned = True
                self.log("No cards: build cards.swift first (see README). Calls still work.")
            return
        self.process = subprocess.Popen([self.binary, self.watcher.cards_file, self.watcher.dismissed_file,
                                         SAMPLES, str(os.getpid())])

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()


def lock(state_dir):
    """Returns the open lock file, or None when another watcher holds it."""
    import fcntl
    private_dir(state_dir)
    handle = os.fdopen(os.open(os.path.join(state_dir, "watch.lock"), os.O_RDWR | os.O_CREAT, 0o600), "r+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def requested(state_dir, token):
    """True when `stop` asked this run, and no other, to end."""
    try:
        with open(os.path.join(state_dir, "stop.request"), encoding="utf-8") as handle:
            return json.load(handle).get("token") == token
    except (OSError, ValueError, AttributeError):
        return False


def forget_stop(state_dir):
    try:
        os.unlink(os.path.join(state_dir, "stop.request"))
    except OSError:
        pass


def stop(state_dir=DEFAULT_STATE, wait=STOP_WAIT):
    """Ask the running watcher to leave. No process is ever signalled."""
    handle = lock(state_dir)
    if handle:
        handle.close()
        print("Alerts are not running.")
        return 0
    until = time.monotonic() + wait
    while True:
        try:
            with open(os.path.join(state_dir, "watch.lock"), encoding="utf-8") as current:
                token = current.read().strip()
            if token:
                write_private(os.path.join(state_dir, "stop.request"), {"token": token})
        except (OSError, ValueError):
            print("Could not ask alerts to stop. Press Ctrl+C in their window.", file=sys.stderr)
            return 1
        handle = lock(state_dir)
        if handle:
            forget_stop(state_dir)
            handle.close()
            print("Alerts stopped.")
            return 0
        if time.monotonic() >= until:
            print("Stop requested, but alerts are still running. A call may be finishing. "
                  "Run stop again, or press Ctrl+C in their window.", file=sys.stderr)
            return 1
        time.sleep(0.5)


def parser():
    top = argparse.ArgumentParser(description="Inkhop OpenBot alerts for Mac")
    top.add_argument("command", choices=("run", "check", "stop", "login"))
    top.add_argument("value", nargs="?", help="login: on or off")
    top.add_argument("--silent", action="store_true", help="cards only, no chime and no speech")
    top.add_argument("--voice", choices=("mac", "kokoro"), default="mac")
    top.add_argument("--chime", choices=CHIMES)
    top.add_argument("--kokoro-dir", help="folder with kokoro-v1.0.onnx and voices-v1.0.bin")
    top.add_argument("--kokoro-python", help="Python that has kokoro-onnx installed")
    top.add_argument("--db", default=DEFAULT_DB)
    top.add_argument("--no-db", action="store_true")
    top.add_argument("--feed", help="path to a local open.json")
    top.add_argument("--no-cards", action="store_true")
    top.add_argument("--settings", help="your own settings.json; without it the one beside the saved state")
    return top


def fetched_file():
    return os.path.join(DEFAULT_STATE, "fetched.json")


def sources(args, fetch=()):
    found = [] if args.no_db else [DatabaseSource(args.db)]
    if args.feed:
        found.append(FeedSource(os.path.expanduser(args.feed)))
    if fetch:
        found.append(FeedSource(fetched_file(), "fetched list"))
    return found


def list_fetcher(fetch, every):
    """Fetches your list with the command from settings.json, if you named one."""
    return Fetcher(fetch, every, fetched_file(), lambda text: print(text, file=sys.stderr)) if fetch else None


def check(args, fetch=(), every=60):
    status = 0
    try:
        private = read_state(os.path.join(DEFAULT_STATE, "state.json")).get("private", {})
    except StateError as error:
        print(error, file=sys.stderr)
        return 1
    fetcher = list_fetcher(fetch, every)
    if fetcher and fetcher.once():
        status = 1
    for source in sources(args, fetch):
        try:
            items = keep_private(source.read(time.time()), private)
        except SourceError as error:
            print(error, file=sys.stderr)
            status = 1
            continue
        count = sum("summary" in i for i in items)
        print("%s: %d open questions, %d completed" % (source.name, len(items) - count, count))
        for i in items:
            print("  %s: %s" % (title(i), i.get("summary") or i["question"]))
    return status


def login_item(on, words, log, agents=AGENTS, run=subprocess.run, pause=time.sleep):
    """Start the alerts at login, or no longer. It touches one file with this add-on's own name, nothing else."""
    path, user = os.path.join(agents, LABEL + ".plist"), "gui/%d" % os.getuid()
    full = os.path.join(agents, FULL_LABEL + ".plist")
    if on and os.path.lexists(full):
        raise LoginError("A fuller InkHop already starts at login (%s). Turn that off first: two watchers must "
                         "not run. Nothing was changed." % full)
    before = None
    if os.path.lexists(path):
        try:
            with open(path, "rb") as handle:
                before = handle.read()
            own = not os.path.islink(path) and plistlib.loads(before).get("Label") == LABEL
        except Exception:                 # damaged: not proven to be ours
            own = False
        if not own:
            raise LoginError("%s is not InkHop's. It is left alone." % path)

    def launchctl(*command):
        return run(["/bin/launchctl", *command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=30).returncode

    def save(data):
        handle, temp = tempfile.mkstemp(dir=agents)
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(data)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def put_back():
        """A failed start leaves the file, and what was loaded from it, as before."""
        if before is None:
            if os.path.lexists(path):
                os.unlink(path)
            return
        save(before)
        launchctl("bootstrap", user, path)

    try:
        launchctl("bootout", "%s/%s" % (user, LABEL))      # fails when it was not loaded, and that is fine
        if not on:
            if os.path.lexists(path):
                os.unlink(path)
            return
        os.makedirs(agents, exist_ok=True)
        try:
            save(plistlib.dumps({"Label": LABEL, "ProgramArguments": list(words), "RunAtLoad": True,
                                 "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
                                 "EnvironmentVariables": {"PYTHONUNBUFFERED": "1"},
                                 "StandardOutPath": log, "StandardErrorPath": log}))
            if launchctl("bootstrap", user, path):
                pause(2)                  # right after a bootout macOS can need a moment
                if launchctl("bootstrap", user, path):
                    raise LoginError("macOS did not accept the login item. Look under System Settings, General, "
                                     "Login Items.")
        except (OSError, subprocess.SubprocessError, LoginError):
            put_back()
            raise
    except (OSError, subprocess.SubprocessError) as error:
        raise LoginError("The login item was not changed (%s)." % type(error).__name__)


def run_words(args):
    """`run` with the options that were typed, for the login item. Paths are written out in full."""
    words = ["run"] + ["--" + name.replace("_", "-") for name in ("silent", "no_db", "no_cards") if getattr(args, name)]
    for name in ("voice", "chime", "kokoro_dir", "kokoro_python", "db", "feed", "settings"):
        value = getattr(args, name)
        if value == parser().get_default(name):
            continue
        if name in ("kokoro_dir", "db", "feed", "settings") or (name == "kokoro_python" and os.sep in value):
            value = os.path.abspath(os.path.expanduser(value))
        words.append("--%s=%s" % (name.replace("_", "-"), value))
    return words


def login(args):
    """Start the alerts at login, or no longer."""
    on = args.value == "on"
    if on:
        handle = lock(DEFAULT_STATE)
        if not handle:
            print("Stop the alerts first. macOS then starts them itself.", file=sys.stderr)
            return 1
        handle.close()
        try:
            read_state(os.path.join(DEFAULT_STATE, "state.json"))
        except StateError as error:
            print(error, file=sys.stderr)
            return 1
    try:
        login_item(on, [sys.executable, os.path.abspath(__file__)] + run_words(args),
                   os.path.join(DEFAULT_STATE, "alerts.log"))
    except LoginError as error:
        print(error, file=sys.stderr)
        return 1
    print("Alerts start at login, and they are on now." if on
          else "Alerts no longer start at login. If that had started them, they have stopped.")
    return 0


def shorten(path, most=1024 * 1024):
    """The login item only adds to its log. Empty it when it has grown too large."""
    try:
        if os.path.getsize(path) > most:
            os.truncate(path, 0)
    except OSError:
        pass


def run(args, fetch=(), every=60):
    handle = lock(DEFAULT_STATE)
    if not handle:
        print("Alerts are already running.", file=sys.stderr)
        return 1
    forget_stop(DEFAULT_STATE)
    shorten(os.path.join(DEFAULT_STATE, "alerts.log"))
    token = secrets.token_hex(16)
    handle.seek(0)
    handle.truncate()
    handle.write(token)
    handle.flush()

    def on_signal(signum, frame):
        raise Stop()

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    caller = Caller(args.silent, args.voice, args.chime, args.kokoro_dir, args.kokoro_python)
    try:
        watcher = Watcher(sources(args, fetch), DEFAULT_STATE, caller)
    except StateError as error:
        print(error, file=sys.stderr)
        handle.close()
        return 1
    fetcher = list_fetcher(fetch, every)
    cards = None if args.no_cards else CardApp(os.path.join(HERE, "inkhop-cards"), watcher, watcher.log)
    print("Alerts are on%s. Press Ctrl+C to stop." % (" (silent)" if args.silent else ""))
    try:
        if fetcher:
            # The list first, so that no start calls it missing.
            fetcher.once(lambda: requested(DEFAULT_STATE, token))
        while not requested(DEFAULT_STATE, token):
            watcher.poll(time.time())
            if cards:
                cards.keep()
            for _ in range(5):
                if requested(DEFAULT_STATE, token):
                    break
                time.sleep(1)
                if fetcher:
                    fetcher.tick()
        return 0
    except Stop:
        return 0
    finally:
        if fetcher:
            fetcher.close()
        if cards:
            cards.close()
        try:
            os.unlink(watcher.cards_file)
        except OSError:
            pass
        forget_stop(DEFAULT_STATE)
        handle.close()


def main(argv=None):
    top = parser()
    args = top.parse_args(argv)
    if args.command == "login" and args.value not in ("on", "off"):
        top.error("login takes on or off")
    if args.command != "login" and args.value:
        top.error("%s takes no further word" % args.command)
    if args.command == "stop":
        return stop()
    if args.command == "login" and sys.platform != "darwin":
        print("Alerts run on macOS only.", file=sys.stderr)
        return 2
    if args.command == "login" and args.value == "off":
        return login(args)      # also when the settings are wrong
    try:
        fetch, every = read_settings(os.path.expanduser(args.settings or os.path.join(DEFAULT_STATE, "settings.json")),
                                     bool(args.settings), lambda text: print(text, file=sys.stderr))
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 2
    if not sources(args, fetch):
        print("Nothing to watch: remove --no-db, add --feed, or name fetch in settings.json.", file=sys.stderr)
        return 2
    if args.command == "check":
        return check(args, fetch, every)
    if sys.platform != "darwin":
        print("Alerts run on macOS only.", file=sys.stderr)
        return 2
    if args.command == "login":
        return login(args)
    return run(args, fetch, every)


if __name__ == "__main__":
    sys.exit(main())
