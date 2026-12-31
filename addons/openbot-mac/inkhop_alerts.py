#!/usr/bin/env python3
"""Inkhop OpenBot alerts for Mac: one call per new question, plus quiet cards for open requests and results.

Reads the local OpenBot database (read only) and, if you name one, a local open.json file. The database
also records how far you have read: a result leaves once you have read it, and a question that you opened
in OpenBot can appear under "Seen, still open". A successful card click clears only its notification revision.
It opens no network connection of its own, and it never answers, approves or sends anything. Only a command that
you name in settings.json can fetch a list for it. The optional Kokoro voice runs model files that you supply, on
this Mac. The watcher itself uses only the standard library and runs on the Python that comes with the Mac
developer tools (3.9 or newer).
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
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import wave
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from inkhop_identity import question_identity
from inkhop_local import (Fetcher, LoginError, Settings, SettingsError, calls_wait, coloured_questions, login_item,
                          need, own_place, quieter, read_control, read_settings, spoken)
try:
    import inkhop_pictures
    from inkhop_pictures import draw as draw_picture, VERSION as PICTURE_VERSION
except Exception:                      # without it the card window draws its own simple picture
    inkhop_pictures, draw_picture, PICTURE_VERSION = None, None, 0

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.expanduser("~/Library/Application Support/OpenBot/openbot.db")
DEFAULT_STATE = os.path.expanduser("~/Library/Application Support/Inkhop Alerts")
SAMPLES = os.path.normpath(os.path.join(HERE, "..", "..", "samples"))
# The card window is one app with one ID in one place, so that macOS keeps its permission across updates.
APP_PATH = os.path.expanduser("~/Applications/InkHop Cards.app")
APP_ID = "io.github.varunmoka28.inkhop.cards"
APP_BINARY = "inkhop-cards"
CERT_NAME = "InkHop Local Signing"     # your own certificate in Keychain Access; see the guide
LOCAL_SERVER = "Local"                 # OpenBot's fixed name for the server on this Mac

CHIMES = ("Ping", "Glass", "Tink")
ICONS = ("pencil", "clapper", "paper-plane", "headset-cube", "round-face")
PACK = os.path.normpath(os.path.join(HERE, "..", "..", "market", "mascots", "pack"))     # optional, see README
# The mascot names a card may use. cards.swift holds the same lists.
SENDERS = ("claude", "codex", "copilot", "deepseek", "dot", "gemini", "gemma", "glm", "gpt", "grok", "kimi",
           "llama", "local", "mistral", "perplexity", "qwen")
ACTIONS = ("approval", "question", "review", "completed")
ACTION_FOR = {"approval": "approval", "review": "review", "answer": "question"}
# Words in a model name, and the mascot each one stands for.
MODEL_WORDS = (
    ("claude", "claude"), ("sonnet", "claude"), ("opus", "claude"), ("haiku", "claude"),
    ("gemini", "gemini"), ("gemma", "gemma"), ("deepseek", "deepseek"), ("mistral", "mistral"),
    ("mixtral", "mistral"), ("pixtral", "mistral"), ("codestral", "mistral"),
    ("qwen", "qwen"), ("llama", "llama"), ("grok", "grok"), ("kimi", "kimi"), ("moonshot", "kimi"),
    ("glm", "glm"), ("perplexity", "perplexity"), ("sonar", "perplexity"), ("gpt", "gpt"),
)
NEEDS = ("approval", "review", "answer")
PICTURE = re.compile(r"g-[0-9a-f]{20}\.html")   # a picture that the watcher drew; no other file is ever removed
PICTURE_BYTES = 1024 * 1024            # the card window shows no larger page
PEOPLE = ("user", "member", "person", "human")       # how OpenBot marks a message that a person wrote
GENERIC_PROMPT = "A question card waits for you. Open that chat to read it."

WINDOW = timedelta(days=7)             # how far back the database is read
FEED_MAX_AGE = 20 * 60                 # seconds; an older feed starts no new call
FEED_MAX_BYTES = 2 * 1024 * 1024
FEED_MAX_ROWS = 512                    # per list
CARD_HEARTBEAT = 5                     # seconds between unchanged snapshots; Swift expires them at 15
ALIVE_EVERY = 2                        # seconds between signs of life for the card window; Swift waits 60
LAUNCH_GRACE = 15                      # seconds for macOS to start the card window
CLOSE_WAIT = 5                         # seconds that the card window gets to leave
KEEP = 7 * 86400                       # how long "already called", "dismissed" and "opened" are remembered
QUESTION_CHARS = 250
SOUND_LIMIT = 29.0                     # seconds; macOS system sounds are meant to be 30 seconds or shorter
NOT_STARTED = object()                 # explicit preflight cancellation, never an uncertain attempt
NO_OUTPUT = object()                   # loading failed before any sound dispatch
SOUND_RETRY = 30                       # seconds between failed attempts for the same reminder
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
FEED_NAME = re.compile(r"feed|list-[a-z0-9][a-z0-9-]{0,31}")


class SourceError(Exception):
    """A source could not be read. The last good list stays."""


class Stop(BaseException):
    """Raised by SIGINT and SIGTERM so that cleanup runs."""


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


def route_name(name):
    # Display as literal text only. Never truncate a routing label or collapse
    # significant spaces. Escape non-printable characters instead of hiding them.
    if not clean(name):
        return ""
    return json.dumps(name, ensure_ascii=False)[1:-1] if name.isprintable() else json.dumps(name)[1:-1]


def item(key, caller, needs, question, link="", channel="", thread=""):
    return {"key": key, "caller": clean(caller, 80) or "OpenBot", "needs": needs if needs in NEEDS else "answer",
            "question": clean(question), "link": safe_link(link), "channel": route_name(channel),
            "thread": route_name(thread), "recovery": "" if clean(channel) else route_name(caller)}


def completion(source, place, author, job, summary, details):
    # Keep the Swift card body field. Only questions have a "needs" value.
    identity = json.dumps([source, place, author, job], separators=(",", ":"))
    key = "complete:" + hashlib.sha256(identity.encode()).hexdigest()
    caller, link, channel, thread = details
    return {"key": key, "caller": clean(caller, 80) or "OpenBot", "summary": summary,
            "link": safe_link(link), "channel": route_name(channel), "thread": route_name(thread),
            "recovery": "" if clean(channel) else route_name(caller)}

def title(i):
    if "summary" in i:
        return "Completed: " + i["caller"]
    return "%s needs your %s" % (i["caller"], i["needs"])


def model_sender(agent):
    """The mascot for an agent's provider and model as OpenBot records them, or "" when neither says."""
    provider, model = (str(agent.get(field) or "").lower() for field in ("provider", "model"))
    if provider in ("codex", "copilot"):        # these apps have their own mascot, whatever model they run
        return provider
    for word, sender in MODEL_WORDS:
        if word in model:
            return sender
    return provider if provider in SENDERS else ""


def mascot(i):
    sender = i.get("sender") if i.get("sender") in SENDERS else SENDERS[int(digest(i["caller"]), 16) % len(SENDERS)]
    action = "completed" if "summary" in i else ACTION_FOR.get(i.get("needs"), "question")
    return sender + "/" + action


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
    if isinstance(request, str) and request.strip() and request.isprintable():
        return "s" + request
    return ""


def protected(value):
    """Privacy can be declared on the envelope, payload, prompt or a single field."""
    pending = [value]
    while pending:
        part = pending.pop()
        if isinstance(part, dict):
            if any(part.get(flag) for flag in ("private", "isPrivate", "secret", "isSecret", "hidden",
                                               "isHidden", "sensitive", "isSensitive", "redacted", "isRedacted")):
                return True
            if part.get("visibility") in ("private", "secret", "hidden"):
                return True
            pending.extend(part.values())
        elif isinstance(part, list):
            pending.extend(part)
    return False


def question_text(questions):
    """The words of a prompt card. A secret prompt is never shown or spoken."""
    if (not isinstance(questions, list) or protected(questions)
            or any(not clean(_dict(q).get("question")) for q in questions)):
        return GENERIC_PROMPT
    words = " ".join(filter(None, (clean(_dict(q).get("question")) for q in questions)))
    return words or GENERIC_PROMPT


def removed(message):
    return any(message.get(flag) for flag in ("deleted", "superseded", "archived", "isDeleted",
                                               "isSuperseded", "isArchived", "deletedAt", "supersededAt",
                                               "archivedAt", "edited", "isEdited", "editedAt", "editedBy",
                                               "altered", "isAltered", "alteredAt"))


def valid_turn(turn):
    return isinstance(turn, str) and bool(turn.strip()) and turn.isprintable()


def consistent_turn(turn, *parts):
    return valid_turn(turn) and all(part.get("turnId", turn) == turn for part in parts)


TERMINAL = ("answered", "cancelled", "expired")


def terminal(part, turn, tag):
    return (isinstance(part, dict) and part.get("status") in TERMINAL and not removed(part)
            and consistent_turn(turn, part)
            and ("requestId" not in part or request_tag(part["requestId"]) == tag))


def normal_answer(message):
    return (not protected(message) and not removed(message) and message.get("status") == "completed"
            and ("turnId" not in message or valid_turn(message["turnId"]))
            and message.get("itemType") in ANSWER_TYPES and message.get("questionPrompt") is None
            and not message.get("subagents") and not message.get("plan"))


def sender_matches(message, author):
    sender = message.get("author", "assistant")
    return sender == "assistant" or (isinstance(sender, dict) and sender.get("kind") == "agent"
                                     and sender.get("id") == author)


def local_key(kind, *parts):
    encoded = json.dumps(parts, separators=(",", ":"))
    return kind + ":" + question_identity(encoded, "native", "", None, local=True)


def uncertain(row):
    row.update(ambiguous=True, question=GENERIC_PROMPT, link="")


def redact_prompt(row):
    # Protected requests also hide their origin, route, full terms, agent facts and face/mascot hints.
    row.update(question=GENERIC_PROMPT, caller="OpenBot", recovery="OpenBot",
               channel="", thread="", link="", place="", sender="",
               serverName="", folders=[], pinned=False, channelUnique=False, threadUnique=False, asker="")
    row.pop("body", None)
    row.pop("agentAsk", None)
    row.pop("extraFacts", None)


def _read_marks(db):
    """How far the user has read, as OpenBot records it: one mark per channel and per chat.

    Both are empty when OpenBot does not say, or when it holds the marks of more than one identity.
    "local" is the user while signed out of OpenBot. Nothing shows that "local" and a signed-in member are
    the same reader, so marks under both are left unapplied.
    A chat mark is the read message's place in the thread's order: (created_at, ordinal). A mark whose
    message or place is not the only one in its thread proves nothing.
    """
    channels, chats = {}, {}
    try:
        people = {who for who, in db.execute("select member_id from projection_channel_reads "
                                             "union select member_id from projection_thread_reads")}
        if len(people) != 1:
            return {}, {}
        for place, mark in db.execute("select channel_id, through_sequence from projection_channel_reads"):
            if type(mark) is int:
                channels[place] = max(mark, channels.get(place, mark))
        for place, at, ordinal in db.execute(
                "select r.thread_id, m.created_at, m.ordinal from projection_thread_reads r "
                "join projection_thread_messages m "
                "on m.thread_id = r.thread_id and m.message_id = r.through_message_id "
                "where (select count(*) from projection_thread_messages x "
                "where x.thread_id = m.thread_id and x.message_id = m.message_id) = 1 "
                "and (select count(*) from projection_thread_messages y where y.thread_id = m.thread_id "
                "and y.created_at = m.created_at and y.ordinal = m.ordinal) = 1"):
            if isinstance(at, str) and type(ordinal) is int:
                chats[place] = max((at, ordinal), chats.get(place, (at, ordinal)))
    except sqlite3.OperationalError:
        return {}, {}  # an OpenBot without read marks: a card then stays until it is clicked or closed
    return channels, chats


def _title_key(name):
    # OpenBot draws a run of spaces as one, and the card app holds two Unicode spellings of a letter equal.
    return unicodedata.normalize("NFC", " ".join(name.split()))


FOLDER_LEVELS = 3                      # OpenBot nests sidebar folders no deeper


def _folder_names(value):
    """The folders around a channel as route names, or none when any of it cannot be used."""
    if not isinstance(value, list) or len(value) > FOLDER_LEVELS or not all(isinstance(n, str) for n in value):
        return []
    names = [route_name(n) for n in value]
    return names if all(names) else []


def _sidebar_ways(folder):
    """Channel ID -> (folder names, pinned), from what OpenBot saves beside its database. Only a hint for the
    click: a missing or unexpected file gives nothing, and the card app then looks for the row itself."""
    def read(name):
        try:
            with open(os.path.join(folder, name), "rb") as handle:
                data = json.loads(handle.read(4 * 1024 * 1024))
        except (OSError, ValueError, RecursionError):
            return {}
        return data if isinstance(data, dict) else {}

    ways = {}
    try:
        layout = read("openbot-sidebar-layout-v1.json")
        sections = {s["id"]: s for s in layout.get("sections", [])}
        for cid, here in layout.get("agentAssignments", {}).items():
            path = []
            while here in sections and len(path) <= FOLDER_LEVELS:
                path.insert(0, sections[here]["name"])
                here = sections[here].get("parentId")
            ways[cid] = (_folder_names(path), False)
    except (AttributeError, KeyError, TypeError):
        ways = {}
    try:
        for pin in read("openbot-sidebar-pins-v1.json").get("members", {}).get("owner", {}).get("items", []):
            if pin.get("kind") == "channel":
                ways[pin["id"]] = (ways.get(pin["id"], ([], False))[0], True)
    except (AttributeError, KeyError, TypeError):
        pass
    return ways


def _read_db(db, since, include_closed=False, history=None, now=None, colour="", ways=None):
    channels = {c: _object(j) for c, j in db.execute("select channel_id, channel_json from projection_channels")}
    agents = {a: _object(j) for a, j in db.execute("select agent_id, agent_json from projection_agents")}
    names = {a: record.get("name") for a, record in agents.items()}
    senders = {a: model_sender(record) for a, record in agents.items()}
    # Either title can echo a different, private prompt outside our read window.
    # Only the issuing agent, sidebar membership and archive state are needed.
    thread_agents = dict(db.execute("select thread_id, agent_id from projection_threads"))
    sidebar, archived = set(), set()
    for t, archived_at in db.execute("select thread_id, archived_at from projection_agent_threads"):
        sidebar.add(t)
        if archived_at is not None:
            archived.add(t)
    contexts, sessions = {}, {}             # internal channel thread <-> (channel, agent)
    for cid, agent, tid in db.execute("select channel_id, agent_id, thread_id from projection_channel_contexts"):
        contexts.setdefault(tid, set()).add((cid, agent))
        sessions.setdefault((cid, agent), set()).add(tid)
    read_channels, read_chats = _read_marks(db)

    def reached(marks, place, position):
        """True when the user has read this place up to this message or beyond."""
        return place in marks and type(position) is type(marks[place]) and position <= marks[place]

    def chat_reached(tid, at, ordinal=None):
        """The same for a thread. Without an ordinal, a message that ties with the mark is not proven read."""
        if tid not in read_chats or not isinstance(at, str):
            return False
        if ordinal is None:
            return at < read_chats[tid][0]
        return type(ordinal) is int and (at, ordinal) <= read_chats[tid]

    def root(cid):
        parent = channels.get(cid, {}).get("parentChannelId")
        return channels.get(parent) if parent else None

    def closed_channel(cid):
        return cid not in channels or bool(channels[cid].get("archived") or (root(cid) or {}).get("archived"))

    def channel_place(cid, agent):
        """Caller name, link, channel name and channel sub-thread."""
        channel, parent = channels[cid], root(cid)
        top = parent or channel
        name = top.get("name")
        sub = (channel.get("name") or "") if parent else ""
        lead = top.get("leadAgentId")
        bot = names.get(agent) or "an agent"
        # Without the parent, or without a needed title, the card only says what is safe to say: no link and
        # no names to press, so that it never leads to another place.
        if channel.get("parentChannelId") and not parent:
            title = channel.get("name")
            where = "a thread %s of a missing channel" % title if clean(title) else "a thread of a missing channel"
            return ("%s in %s" % (bot, where), "", "", "")
        if parent and not clean(sub):
            return ("%s in a thread without a title in #%s" % (bot, name if clean(name) else "unnamed channel"),
                    "", "", "")
        if not clean(name):
            return ("%s in #unnamed channel%s" % (bot, " > " + sub if sub else ""), "", "", "")
        caller = "%s in #%s%s" % (bot, name, " > " + sub if sub else "")
        return (caller, "openbot://chat/local/%s" % lead if lead else "", name, sub)

    def thread_place(tid):
        agent = thread_agents.get(tid, "")
        bot = names.get(agent) or "an agent"
        main = tid == "openbot-thread-%s" % agent
        caller = "%s with %s" % ("chat" if main else "thread", bot)
        link = "openbot://chat/local/%s%s" % (agent, "" if main else "?thread=" + tid) if agent else ""
        return (caller, link, "", "")

    asked, completed = {}, {}
    prompts = {}
    history = history or {}
    private_copies = set()

    def routed(details):
        return bool(details[1] or details[2])      # a card for a manual choice is never marked as visited

    def note(place, author, message, details, source, opened):
        if not clean(author) or not normal_answer(message) or not sender_matches(message, author):
            return
        for marker in markers(message.get("text")):
            key = (source, place, author, marker[1])
            if marker[0] == "ask":
                first = asked.get(key, {}).get("at", message.get("createdAt"))
                asked[key] = dict(item(local_key("ask", *key), details[0], marker[2], marker[3], *details[1:]),
                                  at=first, legacy="local:%s:%s:%s" % key[1:],
                                  askId=marker[1], askedLast=message.get("createdAt"),
                                  opened=opened and routed(details), sender=senders.get(author, ""))
            elif marker[0] == "done":
                asked.pop(key, None)
            else:
                result = dict(completion(*key, marker[2], details), opened=opened and routed(details),
                              sender=senders.get(author, ""))
                completed[result["key"]] = result

    def native(scope, turn, tag, details, at):
        # First collect independent endpoints. No context or similarity can
        # change the scope of a resolution, dismissal or secret at this stage.
        endpoint = scope, turn, tag
        if endpoint not in prompts:
            key = local_key("native", *endpoint)
            if scope[0] == "channel":
                old = "prompt:channel:%s:%s:%s:%s" % (*scope[1:], turn, tag)
                agent = scope[2]
            else:
                old = "prompt:%s:%s:%s" % (scope[1], turn, tag)
                agent = thread_agents.get(scope[1], "")
            prompts[endpoint] = dict(item(key, details[0], "answer", GENERIC_PROMPT, *details[1:]),
                                     at=at, aliases=[], legacy_origins=[(old, key)], closed=False,
                                     private=False, live=False, priority=0, opened=False,
                                     sender=senders.get(agent, ""))
        record = prompts[endpoint]
        if record["at"] is None:
            record["at"] = at
        return record

    def protect(scope, turn, tag, *parts):
        # A conflicting turn can require protection on both sides. It can
        # never supply an alternative identity for a request or a resolution.
        tags = {tag, *(request_tag(part.get("requestId")) for part in parts)}
        for candidate in (turn, *(part.get("turnId") for part in parts)):
            if valid_turn(candidate):
                private_copies.update((scope, candidate, value) for value in tags if value)

    def card(scope, turn, message, details, envelope=None, eligible=True, opened=False):
        prompt = _dict(message.get("questionPrompt"))
        tag = request_tag(prompt.get("requestId"))
        parts = (envelope or {}, message, prompt)
        words = question_text(prompt.get("questions"))
        if protected(parts[0] or message) or (tag and words == GENERIC_PROMPT and not any(removed(p) for p in parts)):
            protect(scope, turn, tag, *parts, _dict(prompt.get("resolution")))
        if not (tag and valid_turn(turn) and details):
            return
        record = native(scope, turn, tag, details, message.get("createdAt"))
        if any(removed(part) for part in parts):
            record["removed"] = True
            return
        if (not eligible or not consistent_turn(turn, *parts)
                or message.get("status") != "completed" or message.get("itemType") != "question_prompt"
                or parts[0].get("status", "completed") != "completed"
                or parts[0].get("itemType", "question_prompt") != "question_prompt"
                or any("requestId" in part and request_tag(part["requestId"]) != tag for part in parts)):
            record["unclear"] = True
            return
        if "resolution" not in prompt or any(part.get("resolution") is not None for part in parts):
            resolution = prompt.get("resolution")
            if (terminal(resolution, turn, tag) and prompt.get("status", resolution["status"]) == resolution["status"]
                    and all(part.get("resolution", resolution) == resolution for part in parts)):
                record["closed"] = True
            else:
                record.update(unclear=True, unconfirmed=True)
            return
        priority = 2 if envelope is not None else 1
        if priority >= record["priority"]:
            record.update(question=words, priority=priority, live=True, unclear=False,
                          opened=opened and routed(details))

    # Channel history. SQLite filters by time and content, so little reaches Python.
    for cid, sequence, raw in db.execute(
            "select channel_id, sequence, message_json from projection_channel_messages where "
            "case when json_valid(message_json) then json_extract(message_json,'$.message.createdAt') >= ? "
            "else 0 end and (instr(message_json,'INKHOP ')>0 or instr(message_json,'\"questionPrompt\"')>0) "
            "order by channel_id, sequence", (since,)):
        data = _object(raw)
        message, author = _dict(data.get("message")), _dict(data.get("author"))
        agent = author.get("id")
        if author.get("kind") != "agent" or not clean(agent):
            if message.get("questionPrompt") and protected(data):
                # An unusable sender cannot establish a request or a resolution.
                card(("channel", cid, agent if clean(agent) else None), message.get("turnId"),
                     message, None, data)
            continue
        tids = sessions.get((cid, agent), set())
        details = None if closed_channel(cid) or (tids and tids <= archived) else channel_place(cid, agent)
        if message.get("questionPrompt"):
            card(("channel", cid, agent), message.get("turnId"), message, details, data,
                 eligible=sender_matches(message, agent), opened=reached(read_channels, cid, sequence))
        elif (details and normal_answer(dict(data, status=data.get("status", "completed")))
              and ("turnId" not in data or consistent_turn(data["turnId"], message))):
            note(cid, agent, message, details, "channel", reached(read_channels, cid, sequence))

    # Markers in agent threads. Internal channel threads only repeat the channel history.
    for tid, turn, at, ordinal, raw in db.execute(
            "select thread_id, turn_id, created_at, ordinal, message_json from projection_thread_messages "
            "where author='assistant' "
            "and status='completed' and (item_type is null or item_type in ('agentMessage','final_answer')) "
            "and created_at >= ? and instr(message_json,'INKHOP ')>0 order by created_at, ordinal", (since,)):
        if tid not in archived and tid not in contexts:
            message = _object(raw)
            if (turn is not None or "turnId" in message) and not consistent_turn(turn, message):
                continue
            message.setdefault("status", "completed")
            note(tid, thread_agents.get(tid, ""), message, thread_place(tid), "thread",
                 chat_reached(tid, at, ordinal))

    def person_wrote(tid, kind, message):
        """Messages of teammates and routines also arrive as "user". They answer nothing."""
        if message.get("source") != "user" or kind not in (None, "channel_resume"):
            return False
        if clean(_dict(message.get("senderMember")).get("id")):
            return True
        main = tid == "openbot-thread-%s" % thread_agents.get(tid, "")
        return not main and not str(message.get("text")).startswith("Request from OpenBot teammate")

    def person_in_channel(author):
        return author.get("kind") in PEOPLE or str(author.get("id")).startswith("local-user:")

    # Only DONE closes an ASK, and agents forget it. Say where a person wrote after the question, for `check`.
    # It is a hint and closes nothing: people also write there while a question is still open.
    for (source, place, *_), row in asked.items():
        if source == "channel":
            later = (at for at, raw in db.execute(
                "select json_extract(message_json,'$.message.createdAt'), message_json from projection_channel_messages "
                "where channel_id=? and json_valid(message_json) "
                "and coalesce(json_extract(message_json,'$.author.kind'),'') <> 'agent'",
                (place,)) if person_in_channel(_dict(_object(raw).get("author"))))
        else:
            later = (at for at, kind, raw in db.execute(
                "select created_at, item_type, message_json from projection_thread_messages "
                "where thread_id=? and author='user' and created_at >= ?", (place, since))
                if person_wrote(place, kind, _object(raw)))
        row["wroteSince"] = any(isinstance(at, str) and at > str(row["askedLast"]) for at in later)

    # Questions that agents set in the colour named in settings.json. The newest such message of an agent in one
    # place counts, until a person writes there.
    coloured = []
    if colour:
        hint = "textcolor{%s}" % colour.lower()
        written, asking = {}, {}

        def asks(place, agent, position, at, message, details, opened):
            words = list(dict.fromkeys(coloured_questions(message.get("text"), colour)))
            if (words and isinstance(at, str) and message.get("status", "completed") == "completed"
                    and not protected(message) and not removed(message) and message.get("questionPrompt") is None
                    and sender_matches(message, agent)):
                asking[place, agent] = position, at, words, details, opened and routed(details)

        for position, (cid, sequence, raw) in enumerate(db.execute(
                "select channel_id, sequence, message_json from projection_channel_messages where "
                "case when json_valid(message_json) then json_extract(message_json,'$.message.createdAt') >= ? "
                "and (coalesce(json_extract(message_json,'$.author.kind'),'') <> 'agent' "
                "or instr(lower(message_json), ?)>0) else 0 end order by channel_id, sequence", (since, hint))):
            data = _object(raw)
            message, author = _dict(data.get("message")), _dict(data.get("author"))
            agent, at = author.get("id"), message.get("createdAt")
            if author.get("kind") != "agent":
                if isinstance(at, str) and person_in_channel(author):
                    written["channel", cid] = position, at
                continue
            tids = sessions.get((cid, agent), set())
            if (clean(agent) and not protected(data) and not removed(data) and not closed_channel(cid)
                    and not (tids and tids <= archived)):
                asks(("channel", cid), agent, position, at, message, channel_place(cid, agent),
                     reached(read_channels, cid, sequence))

        for position, (tid, author, kind, at, ordinal, raw) in enumerate(db.execute(
                "select thread_id, author, item_type, created_at, ordinal, message_json "
                "from projection_thread_messages where created_at >= ? and (author='user' or (author='assistant' "
                "and status='completed' and instr(lower(message_json), ?)>0)) order by created_at, ordinal",
                (since, hint))):
            if tid in archived or tid in contexts:
                continue
            message = _object(raw)
            if author == "user":
                if isinstance(at, str) and person_wrote(tid, kind, message):
                    written["thread", tid] = position, at
            else:
                asks(("thread", tid), thread_agents.get(tid, ""), position, at, message, thread_place(tid),
                     chat_reached(tid, at, ordinal))

        answered = {}                      # the same words somewhere else are answered too
        for (place, agent), (position, at, words, details, opened) in asking.items():
            if position < written.get(place, (-1, ""))[0]:
                for one in words:
                    answered[one] = max(written[place][1], answered.get(one, ""))
        in_colour = {}
        for (place, agent), (position, at, words, details, opened) in sorted(asking.items(), key=lambda e: e[1][1]):
            if position < written.get(place, (-1, ""))[0]:
                continue
            for one in words:
                if at < answered.get(one, ""):
                    continue
                key = local_key("ask", "colour", place, agent, one)
                if one in in_colour:
                    in_colour[one]["aliases"].append(key)      # one question in several places is one card
                else:
                    in_colour[one] = dict(item(key, details[0], need(one), one, *details[1:]), at=at, aliases=[],
                                          opened=opened, sender=senders.get(agent, ""))
        coloured = list(in_colour.values())

    def prompt_place(tid):
        mappings = contexts.get(tid, set())
        if tid in archived or (mappings and all(closed_channel(cid) for cid, _ in mappings)):
            return None
        details = thread_place(tid)
        if len(mappings) == 1:
            details = channel_place(*next(iter(mappings)))
        return details

    for tid, turn, author, status, kind, at, ordinal, raw in db.execute(
            "select thread_id, turn_id, author, status, item_type, created_at, ordinal, message_json "
            "from projection_thread_messages "
            "where (item_type='question_prompt' or instr(message_json,'\"questionPrompt\"')>0) "
            "and created_at >= ? order by created_at, ordinal", (since,)):
        message = _object(raw)
        card(("thread", tid), turn, message, prompt_place(tid),
             eligible=(author == "assistant" and status == "completed" and kind == "question_prompt"
                       and message.get("author", author) == author),
             opened=chat_reached(tid, at, ordinal))

    for tid, turn, kind, raw, at in db.execute(
            "select thread_id, turn_id, activity_type, payload_json, created_at from projection_thread_activities "
            "where activity_type in ('prompt.requested','prompt.resolved') and created_at >= ? "
            "order by last_event_sequence", (since,)):
        payload = _object(raw)
        tag = request_tag(payload.get("requestId"))
        scope = ("thread", tid)
        nested = _dict(payload.get("questionPrompt"))
        resolution = _dict(payload.get("resolution"))
        if protected(payload):
            protect(scope, turn, tag, payload, nested, resolution, _dict(nested.get("resolution")))
        details = prompt_place(tid)
        if not (tag and valid_turn(turn) and details):
            continue
        record = native(scope, turn, tag, details, at)
        if removed(payload) or removed(nested):
            record["removed"] = True
            continue
        if (not consistent_turn(turn, payload, nested, resolution)
                or ("questionPrompt" in payload and not isinstance(payload["questionPrompt"], dict))
                or ("requestId" in nested and request_tag(nested["requestId"]) != tag)
                or payload.get("activityType", kind) != kind):
            record["unclear"] = True
            continue
        if kind == "prompt.requested":
            record["requested"] = True
            if not record["live"]:
                record["opened"] = chat_reached(tid, at)
            if payload.get("resolution") is not None or nested.get("resolution") is not None:
                record["unclear"] = True
            continue
        # A plain prompt.resolved event is itself terminal in the fixtures.
        # Any additional resolution evidence must agree with that event.
        evidence = [part["resolution"] for part in (payload, nested) if "resolution" in part]
        statuses = [part["status"] for part in (payload, nested) if "status" in part]
        if (all(terminal(value, turn, tag) for value in evidence)
                and all(status in TERMINAL for status in statuses)
                and len({value["status"] for value in evidence} | set(statuses)) <= 1):
            record["closed"] = True
        else:
            record["unclear"] = True

    # Resolve each side once, after collecting messages AND activity-only IDs.
    # An explicit mapping has to be bijective too. Never expand a many-to-many
    # group into a cartesian product of possible aliases.
    bound, conflicts = {}, set()
    for tid, mappings in contexts.items():
        if len(mappings) != 1:
            conflicts.add(("thread", tid))
            conflicts.update(("channel", *m) for m in mappings)
            continue
        mapping = next(iter(mappings))
        channel, thread = ("channel", *mapping), ("thread", tid)
        issuer = thread_agents.get(tid)
        if len(sessions[mapping]) != 1 or (issuer and issuer != mapping[1]):
            conflicts.update((channel, thread))
        else:
            bound[channel], bound[thread] = thread, channel

    # Privacy evidence has a wider reach than identity. A sidebar entry or a
    # conventional thread name does not prove that the words are public.
    # An unbound copy could belong to any matching channel. Two known channel
    # origins, on the other hand, cannot taint each other through this index.
    private = history.get("private", {})
    marks = set()

    def origin(scope):
        if scope[0] == "channel":
            return scope[2], bool(scope[2])
        if scope in bound:
            return bound[scope][2], True
        return thread_agents.get(scope[1]) or None, False

    for endpoint, record in prompts.items():
        if record["key"] in private and "shadow:" + record["key"] not in private:
            private_copies.add(endpoint)
    for scope, turn, tag in private_copies:
        issuer, known = origin(scope)
        marks.add(local_key("native", scope, turn, tag))
        if scope in bound:
            marks.add(local_key("native", bound[scope], turn, tag))
        marks.add(local_key("privacy", "any", turn, tag))
        marks.add(local_key("privacy", "issuer", issuer, turn, tag))
        if not known:
            marks.add(local_key("privacy", "unbound", issuer, turn, tag))

    for (scope, turn, tag), record in prompts.items():
        issuer, known = origin(scope)
        key = record["key"]
        probes = {local_key("privacy", "unbound", None, turn, tag),
                  local_key("privacy", "unbound" if known else "issuer", issuer, turn, tag)}
        if not issuer:
            probes.add(local_key("privacy", "any", turn, tag))
        # Keep only hashes for checking cached cards during a database outage.
        record["privacy_probes"] = tuple(sorted(probes))
        if key in marks or (key in private and "shadow:" + key not in private):
            record["private"] = True
        if "shadow:" + key in private or (not record["private"] and
                                           any(p in marks or p in private for p in probes)):
            record["shadow"] = True

    pairs, groups, ambiguous = {}, {}, set()
    unpaired = set()
    for endpoint in prompts:
        scope, turn, tag = endpoint
        if scope in conflicts:
            ambiguous.add(endpoint)
        elif scope in bound:
            other = bound[scope], turn, tag
            pairs[endpoint], pairs[other] = other, endpoint
        elif not any(prompts[endpoint].get(k) for k in ("live", "requested", "closed")):
            continue  # invalid evidence cannot establish a delayed match
        # Count even already-bound and conflicted candidates. Otherwise an
        # orphan can appear unique simply because its rival was filtered out.
        if scope[0] == "channel":
            groups.setdefault((scope[2], turn, tag), ([], []))[0].append(endpoint)
        elif scope[1] in contexts or (scope[1] not in sidebar and not scope[1].startswith("openbot-thread-")):
            issuer = thread_agents.get(scope[1])
            groups.setdefault((issuer, turn, tag), ([], []))[1].append(endpoint)
        else:
            unpaired.add((origin(scope)[0], turn, tag))

    # A missing issuer cannot prove a match. It may still be a private copy.
    unknown = {(turn, tag) for (issuer, turn, tag), (_, threads) in groups.items() if not issuer and threads}
    for (issuer, turn, tag), (public, internal) in groups.items():
        if (turn, tag) in unknown:
            ambiguous.update(public + internal)
        elif public and internal:
            candidates = public + internal
            if all(e in pairs for e in candidates):
                continue  # explicit disjoint mappings are authoritative
            if (len(public) == len(internal) == 1 and not any(e in pairs or e in ambiguous for e in candidates)
                    and (issuer, turn, tag) not in unpaired and (None, turn, tag) not in unpaired):
                pairs[public[0]], pairs[internal[0]] = internal[0], public[0]
            else:
                ambiguous.update(candidates)

    # A new one-to-one snapshot is insufficient if a previous snapshot had
    # a different partner. Both directions must agree across the retention window.
    partners = {}
    for pair in history.get("pairs", {}):
        left, right = pair.split("|")
        partners[left], partners[right] = right, left
    held = history.get("quarantine", {})
    # Include the abandoned endpoint even when it no longer has a candidate
    # in this snapshot. It may now contain the only private projection.
    for endpoint, record in prompts.items():
        key = record["key"]
        if key in held or (key in partners and endpoint not in pairs):
            ambiguous.add(endpoint)
    for endpoint, other in pairs.items():
        left, right = local_key("native", *endpoint), local_key("native", *other)
        if (partners.get(left, right) != right or partners.get(right, left) != left
                or left in held or right in held or endpoint in ambiguous or other in ambiguous):
            ambiguous.update((endpoint, other))

    result = list(asked.values()) + coloured
    consumed = set()
    for endpoint in list(prompts):
        if endpoint in consumed:
            continue
        record = prompts[endpoint]
        if endpoint in ambiguous:
            uncertain(record)
            # A context can nominate a partner that has no message in this
            # read. Remember the conflict even if only one side was visible.
            # These keys may block a match but never transfer a receipt.
            affected = [record["key"]]
            if endpoint in pairs:
                affected.append(local_key("native", *pairs[endpoint]))
            record["quarantine_keys"] = affected + [partners[k] for k in affected if k in partners]
        elif endpoint in pairs:
            other = pairs[endpoint]
            consumed.add(other)
            public, internal = (endpoint, other) if endpoint[0][0] == "channel" else (other, endpoint)
            channel = native(*public, channel_place(*public[0][1:]), record["at"])
            thread = native(*internal, thread_place(internal[0][1]), record["at"])
            channel["aliases"] = [thread["key"]]
            channel["privacy_probes"] = channel.get("privacy_probes", ()) + thread.get("privacy_probes", ())
            channel["pair"] = channel["key"] + "|" + thread["key"]
            channel["closed_here"] = [r["key"] for r in (channel, thread) if r["closed"]]
            channel["legacy_origins"].extend(thread["legacy_origins"])
            if channel.get("removed") and not channel["live"]:
                # An internal projection can outlast the public channel card.
                thread["live"] = False
            if not channel["live"] and thread["live"]:
                channel["question"] = thread["question"]
            for field in ("live", "private", "closed", "requested", "removed", "unclear", "shadow", "unconfirmed",
                          "opened"):
                channel[field] = bool(channel.get(field) or thread.get(field))
            if not (channel["link"] or channel["channel"]):
                channel["opened"] = False      # read in its internal thread, but the card has no route
            record = channel
        keys = identities(record)
        if record.get("shadow") and not record["private"]:
            # Only redaction flows through a tentative privacy match. Never
            # turn a redacted sibling into evidence for another origin.
            record["private"] = True
            marks.update("shadow:" + key for key in keys)
            uncertain(record)
            record.setdefault("quarantine_keys", [])
        live = record["live"] or record.get("requested")
        if record.get("removed") and not record["live"]:
            live = False  # a stale activity alone cannot re-open a removed projection
        if record.get("unclear") or (record.get("removed") and not record["live"]):
            # A missing or retired projection is not a terminal event. Retain
            # confirmed work without quarantining a later valid replacement.
            review = ["review:" + key for key in keys]
            live = (live or record.get("unconfirmed") or any(k in held for k in review)
                    or any(k in history.get(table, {}) for k in keys
                           for table in ("pending", "attempting", "called", "dismissed", "quarantine")))
            uncertain(record)
            record.setdefault("quarantine_keys", []).extend(review if live else [])
        if record.get("ambiguous") or record["private"] or any(k in private for k in keys):
            redact_prompt(record)
        if (live and not record["closed"]) or include_closed:
            record["live"] = bool(live)
            result.append(record)
    if now is not None and "private" in history:
        private.update(dict.fromkeys(marks, now))
    result.extend(completed.values())
    # Every row here is from this Mac. A thread title counts as unique only when no other thread of the channel
    # has it, closed and archived ones included.
    titles = {}
    for cid, fields in channels.items():
        parent = root(cid)
        if parent:
            named = _title_key(route_name(parent.get("name"))), _title_key(route_name(fields.get("name")))
            titles[named] = titles.get(named, 0) + 1
    channel_names = [_title_key(route_name(fields.get("name"))) for fields in channels.values()
                     if not fields.get("parentChannelId")]
    # By name, so only for a name that one channel has.
    named_ways = {_title_key(route_name(fields.get("name"))): (ways or {}).get(cid, ([], False))
                  for cid, fields in channels.items() if not fields.get("parentChannelId")}
    for row in result:
        named = _title_key(row["channel"]), _title_key(row["thread"])
        main = re.fullmatch(r"openbot://chat/local/([^?]+)", row["link"])
        # The name that settings.json uses for this place: the channel, or the agent of a main chat.
        place = row["channel"] or (route_name(names.get(main[1])) if main else "") or row["caller"]
        row.update(asker=(route_name(names.get(main[1])) if main else "") or row["caller"])
        row.update(own=True, serverName=LOCAL_SERVER, threadUnique=bool(row["thread"]) and titles.get(named) == 1,
                   channelUnique=bool(row["channel"]) and channel_names.count(named[0]) == 1, place=place)
        folders, pinned = named_ways.get(named[0], ([], False)) if row["channelUnique"] else ([], False)
        row.update(folders=list(folders), pinned=pinned)
    return result


class DatabaseSource:
    name = "database"

    def __init__(self, path=DEFAULT_DB, colour=""):
        self.path, self.colour = os.path.abspath(path), colour

    def read(self, now, *, include_closed=False, history=None):
        if not os.path.isfile(self.path):
            raise SourceError("OpenBot database not found at %s" % self.path)
        since = (datetime.fromtimestamp(now, timezone.utc) - WINDOW).strftime("%Y-%m-%dT%H:%M:%S")
        uri = "file:%s?mode=ro" % self.path.replace("%", "%25").replace("?", "%3f").replace("#", "%23").replace(" ", "%20")
        try:
            db = sqlite3.connect(uri, uri=True, timeout=5)
            try:
                db.execute("begin")  # all projections must describe the same snapshot
                return _read_db(db, since, include_closed, history, now, self.colour,
                                _sidebar_ways(os.path.dirname(self.path)))
            finally:
                db.close()
        except (sqlite3.Error, TypeError, AttributeError, ValueError, RecursionError) as error:
            raise SourceError("Could not read the OpenBot database (%s). OpenBot may have changed its layout."
                              % type(error).__name__)


def _feed_datetime(value, *, completion=False):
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
    return stamp


def _feed_time(value, *, completion=False):
    return _feed_datetime(value, completion=completion).timestamp()


def _feed_order(value):
    # Compare fixed-width UTC seconds with the original decimal fraction.
    # A float or datetime alone would collapse distinct sub-microsecond edits.
    stamp = _feed_datetime(value, completion=True).astimezone(timezone.utc)
    whole = stamp.replace(tzinfo=None, microsecond=0).isoformat()
    fraction = re.search(r"\.[0-9]+", value)
    return whole + (fraction[0].rstrip("0").rstrip(".") if fraction else "")


def _missing_channel(entry):
    thread = entry.get("channelThread")
    name = entry.get("channelName")
    has_thread = bool(thread.strip() if isinstance(thread, str) else thread)
    return (has_thread or name not in (None, "")) and not clean(name)


def _missing_route(entry):
    """A channel card whose channel, or whose named thread, has no usable name."""
    thread = entry.get("channelThread")
    return _missing_channel(entry) or (thread not in (None, "") and not clean(thread))


def _feed_place(entry, by):
    where = entry["where"]
    channel = entry.get("channelName")
    thread = entry.get("channelThread")
    link = entry.get("link")
    if _missing_route(entry):
        link = channel = thread = ""      # words for a manual choice only: nothing to open or press
    elif clean(channel):
        link = safe_link(entry.get("switchLink")) or link
    return ("%s in %s" % (by, where) if by else where, link, channel, thread)


# The one question whose card shows facts: a new task agent, in the fixed shape of the team's question.
# The name is a task number or a board key, an underscore and two or three words without punctuation.
AGENT_QUESTION = re.compile(r"May I create the agent ((?:[0-9]+|[A-Z]{2,5})_[^\W_]+(?: [^\W_]+){1,2})\?")
LIST_LINE_CUT = 300                    # the list cuts its "Yes means" line here
NAMES_A_MODEL = re.compile(r"\b(model|chatgpt|gpt|gemini|claude|sonnet|opus|haiku|fable)\b", re.I)
# Only words that say what it costs: a line about prices does not. When unsure, the card says "not seen".
NAMES_A_COST = re.compile(r"\b(?:no|without) (?:(?:extra|added|additional) )?(?:costs?|charge|credits)\b|"
                          r"\bcosts? ?(?::|nothing\b|(?:about )?[$\u20ac]?[0-9])|\b(?:for free|free of charge)\b|"
                          r"(?:^|[,;] ?)free(?= ?(?:$|[,;.]))|"
                          r"\b(?:on|uses?|within) (?:(?:the|our|your) )?(?:[^\W_]+ )?plan limits?\b|"
                          r"[$\u20ac] ?[0-9]|[0-9] ?(?:[$\u20ac]|(?:usd|eur|pln|z\u0142|credits?)\b)", re.I)


def agent_facts(ask):
    """The lines of that card. Nothing is split out of the free text or filled in: what is not there is said."""
    line = ask["yes"]
    facts = ["Channel: " + (ask["channel"] or "missing"), "Asked by: " + (ask["by"] or "missing")]
    facts.append("Yes means: " + line + ("\u2026" if ask["cut"] else "") if line else "Purpose, model, cost: missing")
    if ask["cut"]:
        facts.append("Cut at 300 characters. Read the rest in the channel.")
    if line:
        for word, found in (("Model", NAMES_A_MODEL), ("Cost", NAMES_A_COST)):
            if not found.search(line):
                facts.append(word + ": not seen " + ("before the cut" if ask["cut"] else "in that line"))
    return "\n".join(facts)


def _feed_visit(row, entry):
    """Where a click on this row goes, by its own name, and whether the user has already been there."""
    if row["recovery"]:
        row["recovery"] = route_name(entry["where"])
    row["opened"] = entry.get("opened") is True and not _missing_route(entry)
    place = route_name(entry.get("channelName")) or ("" if "?thread=" in row["link"] else clean(entry.get("by"), 40))
    row.update(own=False, # A channel card with no usable name stays without a picture, not with the agent's.
               asker="" if _missing_route(entry) else route_name(clean(entry.get("by"), 40)),
               serverName=route_name(entry.get("serverName")),
               threadUnique=entry.get("threadUnique") is True, channelUnique=entry.get("channelUnique") is True,
               folders=_folder_names(entry.get("folders")), pinned=entry.get("pinned") is True,
               place=place or route_name(entry["where"]))
    if AGENT_QUESTION.fullmatch(row.get("question", "")):
        line = entry.get("yes")
        # Shown only, so plain: route_name() above keeps its escapes for the click.
        row["agentAsk"] = {"channel": clean(entry.get("channelName")), "by": clean(entry.get("by")),
                           "yes": clean(line, LIST_LINE_CUT),
                           "cut": isinstance(line, str) and len(line) >= LIST_LINE_CUT}
        # The card says every other term too, and all of a "Yes means" line that was cut above.
        full = clean(line, FEED_MAX_BYTES)
        extra = [term for term in _feed_terms(entry) if not term.startswith("Yes means: ")]
        if len(full) > LIST_LINE_CUT:
            extra.append("Full Yes means: " + full)
        row["extraFacts"] = "\n".join(extra)
    return row


def _feed_terms(entry):
    terms = []
    for field, label in (("for", "For"), ("purpose", "Purpose"), ("cost", "Cost"), ("advice", "Advice"),
                         ("options", "Options"), ("option", "Option"), ("yes", "Yes means"), ("no", "No means")):
        value = clean(entry.get(field), FEED_MAX_BYTES)
        if value:
            terms.append(label + ": " + value)
    return terms


def _feed_item(entry, *, strict=False):
    if not isinstance(entry, dict) or "completionId" in entry:
        return None
    if any(clean(entry.get(field)).lower() in ("complete", "completed", "completion")
           for field in ("kind", "type", "needs")):
        return None
    where, place, question = entry.get("where"), entry.get("place"), entry.get("question")
    if not (clean(where) and clean(place) and clean(question)):
        return None
    number = entry.get("number")
    if number is not None and type(number) not in (int, str):
        return None
    if isinstance(number, str) and number.strip() and not number.isprintable():
        return None
    author = entry.get("by")
    if author is not None and not isinstance(author, str):
        return None
    by = clean(entry.get("by"), 40)
    caller, link, channel, thread = _feed_place(entry, by)
    terms = _feed_terms(entry)
    card_words = "\n".join([clean(question, FEED_MAX_BYTES)] + terms)
    if strict:
        identity = entry.get("identity")
        if not isinstance(identity, str) or not re.fullmatch(r"request-v1:[0-9a-f]{64}", identity):
            return None
        # A publisher ID is distinct from every legacy digest. Display names
        # cannot establish an alias or import an old call or dismissal.
        row = _feed_visit(dict(item("feed-v2:" + identity, caller, entry.get("needs"), question, link, channel,
                                    thread), at=entry.get("at"), historical=entry.get("historical", False)), entry)
        if "agentAsk" not in row and (terms or len(clean(question, FEED_MAX_BYTES)) > QUESTION_CHARS):
            row["body"] = card_words
        return row
    scope = json.dumps([place.strip(), (author or "").strip()], separators=(",", ":"))
    identity_text = question if (number is not None or not terms) else json.dumps([question] + terms)
    identity = question_identity(scope, number, identity_text, entry.get("at"))
    result = item("feed-v2:" + identity, caller, entry.get("needs"), question, link, channel, thread)
    old_number = clean(str(number), 40) if number is not None else ""
    if old_number:
        ident = "#" + old_number
    elif terms:
        ident = "t" + digest(json.dumps([clean(question, FEED_MAX_BYTES)] + terms))
    else:
        ident = "q" + digest(clean(question))
    result["at"] = entry.get("at")
    result["legacy"] = "feed:%s:%s:%s" % (clean(place, 200), by, ident)
    result = _feed_visit(result, entry)
    if protected(entry):
        result["private"] = True
        redact_prompt(result)
        return result
    if "agentAsk" not in result and (terms or len(clean(question, FEED_MAX_BYTES)) > QUESTION_CHARS):
        result["body"] = card_words
    return result


def _feed_completion(entry, *, strict=False):
    if not isinstance(entry, dict) or "question" in entry or "needs" in entry or _missing_channel(entry):
        return None
    if not strict and protected(entry):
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
    source, author = "feed", entry["by"]
    if strict and "agentId" in entry:
        # A label, even one identical to an ID, cannot prove a prior dismissal.
        source, author = "feed-agent-v1", entry["agentId"]
        if not isinstance(author, str) or not author.strip() or not author.isprintable():
            return None
    return _feed_visit(completion(source, entry["place"], author, job, summary,
                                  _feed_place(entry, clean(entry["by"], 40))), entry)


def _feed_warning(data):
    hidden, review = data.get("hiddenCount", 0), data.get("reviewCount", 0)
    parts = []
    if hidden:
        parts.append("%d hidden open questions" % hidden)
    if review:
        parts.append("%d awaiting review" % review)
    return "Feed: " + ", ".join(parts) + ". Check OpenBot." if parts else ""


def _feed_rows(entries, *, strict, jobs=False, reject_invalid=False):
    rows = {}
    identified_jobs = {}
    for entry in entries:
        if strict:
            if not isinstance(entry, dict):
                raise ValueError("row")
            for field in ("by", "link", "switchLink", "channelName", "channelThread", "serverName", "kind", "type"):
                if field in entry and not isinstance(entry[field], str):
                    raise ValueError("row field")
            if "needs" in entry and entry["needs"] not in NEEDS:
                raise ValueError("needs")
            if "folders" in entry and (not isinstance(entry["folders"], list) or len(entry["folders"]) > FOLDER_LEVELS
                                       or not all(isinstance(name, str) for name in entry["folders"])):
                raise ValueError("folders")
            for flag in ("historical", "opened", "threadUnique", "channelUnique", "pinned"):
                if flag in entry and type(entry[flag]) is not bool:
                    raise ValueError(flag)
            if "at" in entry:
                _feed_time(entry["at"], completion=True)
            if protected(entry):
                raise ValueError("nonpublic row")
            for value in [*entry.values(), *entry.get("folders", [])]:
                if isinstance(value, str):
                    value.encode("utf-8")  # reject escaped, unpaired surrogates
        if not strict and jobs and isinstance(entry, dict) and protected(entry):
            continue
        row = _feed_completion(entry, strict=strict) if jobs else _feed_item(entry, strict=strict)
        if row is None:
            if strict or reject_invalid:
                raise ValueError("invalid row")
            continue
        key = row["key"]
        if strict and key in rows:
            # Only a display rename of the same identified job can coexist
            # in one snapshot. Never let a conflicting result replace it.
            previous = identified_jobs.get(key)
            if (previous is None or previous["by"] == entry["by"]
                    or dict(previous, by=entry["by"]) != entry):
                raise ValueError("duplicate row")
        if strict and jobs and "agentId" in entry:
            identified_jobs[key] = entry
        rows[key] = row  # legacy corrections keep the last valid copy
    return list(rows.values())


def _feed_snapshot(data, now, *, status=None, accept=None, reject_invalid=False):
    if not isinstance(data, dict):
        raise ValueError("feed")
    strict = "schemaVersion" in data
    if strict and (type(data["schemaVersion"]) is not int or data["schemaVersion"] != 1):
        raise SourceError("Unknown feed schema. Feed updates paused. Check OpenBot.")
    for field in ("count", "hiddenCount", "openCount", "reviewCount"):
        if field in data and (type(data[field]) is not int or data[field] < 0):
            raise ValueError("count")
    partial = data.get("partial", False)
    if type(partial) is not bool:
        raise ValueError("partial")
    warning = _feed_warning(data)
    def report_counts():
        if status is not None:
            # Only positive counts are displayed. Swift labels the cap as 999999+.
            status.update(feedPartial=partial, hiddenCount=min(data.get("hiddenCount", 0), 999999),
                          reviewCount=min(data.get("reviewCount", 0), 999999))

    if partial:
        report_counts()  # explicit partial signal, even without usable rows
        raise SourceError("Incomplete feed. Feed updates paused. " + (warning or "Check OpenBot."))
    if strict and not {"partial", "count", "completions", "hiddenCount", "openCount", "reviewCount"} <= data.keys():
        raise ValueError("missing snapshot fields")
    entries, jobs = data["items"], data.get("completions", [])
    if not isinstance(entries, list) or not isinstance(jobs, list):
        raise ValueError("lists")
    if len(entries) > FEED_MAX_ROWS or len(jobs) > FEED_MAX_ROWS:
        raise SourceError("Feed exceeds 512 questions or completions. Feed updates paused. Check OpenBot.")
    if data.get("count", len(entries)) != len(entries):
        raise ValueError("visible count")
    if "openCount" in data and data["openCount"] != len(entries) + data.get("hiddenCount", 0):
        raise ValueError("open count")
    updated = _feed_time(data["updated"], completion=strict)
    age = now - updated
    if age > FEED_MAX_AGE:
        raise SourceError("The feed is more than 20 minutes old.")
    if age < -300:
        raise SourceError("The feed time is in the future. Check the clock of the computer that writes it.")
    # Validate both lists before releasing even one row or changing any marks.
    rows = _feed_rows(entries, strict=strict, reject_invalid=reject_invalid)
    rows.extend(_feed_rows(jobs, strict=strict, jobs=True, reject_invalid=reject_invalid))
    if accept is not None:
        accept(_feed_order(data["updated"]) if strict else None)
    report_counts()
    return rows, warning


def _invalid_constant(_):
    raise ValueError("non-JSON number")


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value


def _feed_data(raw):
    if len(raw) > FEED_MAX_BYTES:
        raise SourceError("Feed exceeds 2 MiB. Feed updates paused. Check OpenBot.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                      parse_constant=_invalid_constant, parse_float=_finite_float)


def keep_list(raw, path):
    """Keep a fetched list when it is whole and recent. Returns what is wrong with it, or nothing."""
    try:
        data = _feed_data(raw)
        _feed_snapshot(data, time.time(), reject_invalid=True)
    except SourceError as error:
        return str(error).rstrip(".")
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return "it is not a valid list"
    try:
        private_dir(os.path.dirname(path))
        write_private(path, data)
    except OSError as error:
        return "it could not be saved (%s)" % type(error).__name__
    return ""


class FeedSource:
    name, prefix = "feed", "feed-v2:"

    def __init__(self, path, name=""):
        self.path = path
        if name:
            self.name, self.prefix = "list-" + name, "list-%s:" % name
        self._lock = threading.Lock()
        self._latest = ""

    def _own(self, row):
        """A further list keeps its own marks: the same number in two lists is two questions."""
        if self.name == FeedSource.name:
            return row
        row.pop("legacy", None)
        if "summary" in row:
            row["key"] = "complete:" + hashlib.sha256(json.dumps([self.name, row["key"]]).encode()).hexdigest()
        else:
            row["key"] = self.prefix + row["key"].partition(":")[2]
        return row

    def _accept(self, updated, order):
        # A playback read can finish after a poll that started later. Compare
        # at acceptance, after validation, against both disk and this reader.
        with self._lock:
            floor = max(order.get(self.name, ""), self._latest)
            if updated is None:
                if floor:
                    raise SourceError("Expected a version 1 feed. Unversioned feed updates paused.")
                return
            if updated < floor:
                raise SourceError("Stale feed. Its timestamp precedes the last accepted version 1 snapshot.")
            self._latest = order[self.name] = updated

    def merge_order(self, order):
        # Only the poller writes state. Include a later playback observation
        # even when this poll had to reject the file or sound was cancelled.
        with self._lock:
            if self._latest > order.get(self.name, ""):
                order[self.name] = self._latest
                return True
            return False

    def read(self, now, *, report=None, status=None, order=None):
        if order is None:
            order = {}
        try:
            if not os.path.isfile(self.path):
                raise SourceError("The feed file is missing or not a normal file. Check OpenBot.")
            with open(self.path, "rb") as handle:
                raw = handle.read(FEED_MAX_BYTES + 1)
            data = _feed_data(raw)
            rows, warning = _feed_snapshot(data, now, status=status,
                                           accept=lambda stamp: self._accept(stamp, order))
        except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
            raise SourceError("Invalid or inconsistent open.json. Feed updates paused. Check OpenBot.") from None
        if report is not None:
            report(warning)
        return [self._own(row) for row in rows]


def private_dir(path):
    """Create a private folder. Permissions are changed only on the add-on's own folder."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if path == DEFAULT_STATE:
        os.chmod(path, 0o700)


def write_private(path, value):
    write_private_bytes(path, json.dumps(value, allow_nan=False).encode("utf-8"))


def write_private_bytes(path, data):
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))      # mkstemp creates it with mode 0600
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


MAX_MARKS = 50000
STATE_BYTES = 32 * 1024 * 1024
STATE_SPARE = 1024 * 1024  # room that visit marks must leave free in the state
VISIT_KEY_CHARS = 512
TABLES = ("called", "dismissed", "imported", "pending", "attempting", "closed", "private", "outages",
          "pairs", "quarantine", "feed_v1", "opened", "consumed")


class StateError(Exception):
    """Stop instead of replacing information that cannot be trusted."""


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _marks(data):
    if not isinstance(data, dict) or len(data) > MAX_MARKS:
        raise StateError("Invalid or full reminder table. Keep the files for recovery.")
    for key, stamp in data.items():
        if not key or type(stamp) not in (int, float) or not 0 <= stamp < 253402300800:
            raise StateError("Invalid saved timestamp. Keep the files for recovery.")
    return data


def _state_table(name, table):
    if name != "feed_v1":
        return _marks(table)
    if isinstance(table, dict) and all(FEED_NAME.fullmatch(source) for source in table):
        try:
            if all(_feed_order(value) == value for value in table.values()):
                return table
        except (ValueError, OverflowError):
            pass
    raise StateError("Invalid feed history. Preserve it for recovery.")


def _load(path, default):
    try:
        with open(path, "rb") as handle:
            raw = handle.read(STATE_BYTES + 1)
        if len(raw) > STATE_BYTES:
            raise ValueError("oversized")
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except FileNotFoundError:
        if not os.path.lexists(path):
            return default
    except (OSError, ValueError, RecursionError):
        pass
    raise StateError("Cannot read %s. Preserve it and recover before restarting." % os.path.basename(path))


def read_times(path):
    return _marks(_load(path, {}))


def read_state(path):
    saved = _load(path, {"called": {}, "dismissed": {}})
    if (not isinstance(saved, dict) or not {"called", "dismissed"} <= saved.keys()
            or saved.keys() - set(TABLES)):
        raise StateError("Unrecognized state.json. Keep it and check the installed version.")
    tables = {name: _state_table(name, saved.get(name, {})) for name in TABLES}
    # Older watchers already accept namespaced receipts in opened. Keep click
    # receipts separate in memory so they never imply arrival or manual dismissal.
    for key in list(tables["opened"]):
        if key.startswith(CLICK_PREFIX):
            mark = key[len(CLICK_PREFIX):]
            stamp = tables["opened"].pop(key)
            tables["consumed"][mark] = max(tables["consumed"].get(mark, 0), stamp)
    endpoints = set()
    for pair in tables["pairs"]:
        if not re.fullmatch(r"native:[0-9a-f]{64}\|native:[0-9a-f]{64}", pair):
            raise StateError("Invalid session history. Preserve it for recovery.")
        endpoints.update(pair.split("|"))
    if len(endpoints) != 2 * len(tables["pairs"]):
        raise StateError("Conflicting session history. Preserve it for recovery.")
    return tables


def identities(i):
    return (i["key"], *i.get("aliases", ()))


# A cross or a visit belongs to the words that were on the card: it is kept as "key@revision". The key, which
# says which question this is and whether it has rung, does not change with the words. A mark with no
# revision comes from an older version. It goes to the words that are listed when it is first read here.
REVISED = re.compile(r"(.*)@[0-9a-f]{16}", re.DOTALL)


def shown_facts(row):
    """The facts that the card of an agent question shows, or "". They are part of what the card says."""
    if "agentAsk" in row and AGENT_QUESTION.fullmatch(row.get("question", "")):
        return "\n".join(filter(None, (agent_facts(row["agentAsk"]), row.get("extraFacts"))))
    return row.get("body", "") if not masked(row) else ""


def mark_of(row, key=None):
    """What a cross or a visit on this row's card is saved as. A completed card does not change: its key."""
    key = key or row["key"]
    if "summary" in row:
        return key
    facts = shown_facts(row)        # other cost or purpose under the same words is another card
    return "%s@%s" % (key, digest(row["question"] + ("\n" + facts if facts else "")))


def marks_of(row):
    """Every mark that counts for the card as it reads now."""
    keys = identities(row)
    return keys if "summary" in row else (*keys, *(mark_of(row, key) for key in keys))


def by_key(marks):
    """The saved marks of each key, whatever the words were."""
    found = {}
    for mark in marks:
        revised = REVISED.fullmatch(mark)
        found.setdefault(revised.group(1) if revised else mark, []).append(mark)
    return found


def masked(row):
    """Its words are withheld: that is not a changed question."""
    return "summary" not in row and row["question"] == GENERIC_PROMPT


def has_mark(row, table):
    if any(mark in table for mark in marks_of(row)):
        return True
    return masked(row) and not by_key(table).keys().isdisjoint(identities(row))


def is_dismissed(row, dismissed):
    # Only the current row supplies aliases. Historical pairs cannot hide a split request.
    return has_mark(row, dismissed)


def is_opened(row, opened):
    """The user has been where this row comes from. This is never an answer to a question."""
    return bool(row.get("opened")) or has_mark(row, opened)


def snapshot(source, now, tables, feed_report=None, feed_status=None):
    if isinstance(source, DatabaseSource):
        return source.read(now, include_closed=True, history=tables)
    if isinstance(source, FeedSource):
        return source.read(now, report=feed_report, status=feed_status, order=tables["feed_v1"])
    return source.read(now)


CLICK_PREFIX = "notification-click:"


def disk_tables(tables):
    saved = {k: v for k, v in tables.items() if k != "consumed"}
    if tables.get("consumed"):
        saved["opened"] = dict(saved["opened"])
        saved["opened"].update((CLICK_PREFIX + k, v) for k, v in tables["consumed"].items())
    return saved


def fits_visits(tables):
    return (len(tables["opened"]) + len(tables.get("consumed", {})) <= MAX_MARKS
            and len(json.dumps(disk_tables(tables))) <= STATE_BYTES - STATE_SPARE)


def import_consumed(tables, file, now):
    """Validate the complete receipt batch before replacing the trusted view."""
    merged = tables["consumed"].copy()
    for mark, stamp in read_times(file).items():
        if len(mark) > VISIT_KEY_CHARS or not (mark.startswith("complete:") or REVISED.fullmatch(mark)):
            raise StateError("Invalid click history. Preserve consumed.json for recovery.")
        if mark.startswith("complete:") or now - stamp < KEEP:
            merged[mark] = max(merged.get(mark, 0), stamp)
    if merged != tables["consumed"]:
        if not fits_visits(dict(tables, consumed=merged)):
            raise StateError("Click history does not fit. Preserve consumed.json for recovery.")
        tables["consumed"] = merged


def suppressed(row, tables):
    return is_dismissed(row, tables["dismissed"]) or has_mark(row, tables["consumed"])


def restore_marks(tables, ui, now, visited=None):
    """False: the visits would not fit the saved state, so none of them was taken over."""
    for name, table in tables.items():
        if name == "feed_v1":
            continue  # publisher time and version are not expiring receipts
        for key, stamp in list(table.items()):
            if name in ("dismissed", "opened", "consumed") and key.startswith("complete:"):
                continue
            if now - stamp >= KEEP:
                del table[key]
    for key, at in ui.items():
        if tables["imported"].get(key) == at:
            continue
        if key.startswith("complete:") or now - at < KEEP:
            tables["dismissed"][key] = max(at, tables["dismissed"].get(key, 0))
    adopted = by_key(tables["opened"])
    # A visit from an older version that already has its words is not given to later words too.
    visits = {key: at for key, at in (visited or {}).items()
              if (key.startswith("complete:") or now - at < KEEP)
              and tables["opened"].get("old-visit:" + key) != at
              and not any(mark != key for mark in adopted.get(key, ()))}
    merged = dict(tables["opened"])
    for key, at in visits.items():
        merged[key] = max(at, merged.get(key, 0))
    if merged == tables["opened"]:
        return True
    # Both limits of the state, checked before anything changes. A visit mark is never worth a stopped watcher.
    if (any(len(key) > VISIT_KEY_CHARS for key in visits) or not fits_visits(dict(tables, opened=merged))):
        return False
    tables["opened"].update(merged)
    return True


def reconcile(source, now, tables, ui, log=None, *, feed_report=None, feed_status=None):
    """Use the same disclosure rules in the poller, terminal and playback guard.
    Only the poller persists the updated tables.
    """
    items = list({i["key"]: i for i in snapshot(source, now, tables, feed_report, feed_status)}.values())
    held = tables["quarantine"]
    matched = {}
    observed = set()
    for row in items:
        keys = identities(row)
        observed.update(keys)
        if row.get("ambiguous"):
            held.update(dict.fromkeys(row.get("quarantine_keys", keys), now))
        if "pair" in row:
            tables["pairs"][row["pair"]] = now
        origins = ((row["legacy"], row["key"]),) if "legacy" in row else row.get("legacy_origins", ())
        for old, origin in origins:
            token = local_key("legacy", old)
            if token in held or old in tables["called"] or old in tables["dismissed"]:
                matched.setdefault(old, []).append((row, origin))
    for pair in tables["pairs"]:
        if observed.intersection(pair.split("|")):
            tables["pairs"][pair] = now

    # Never fan a lossy receipt out to every possible target. Remember the
    # collision even if the next snapshot has only one of its original rows.
    collisions = {old for old, matches in matched.items()
                  if len(matches) != 1 or matches[0][0].get("ambiguous") or local_key("legacy", old) in held}
    for old in collisions:
        for row, _ in matched[old]:
            uncertain(row)
    for old, matches in matched.items():
        token = local_key("legacy", old)
        row, origin = matches[0]
        if old in collisions or row.get("ambiguous"):
            if token not in held and log:
                log("Ambiguous historical reminder. Check the quiet cards in OpenBot.")
            held[token] = now
        else:
            if old in tables["called"]:
                tables["called"][row["key"]] = now
            if old in tables["dismissed"]:
                tables["dismissed"][origin] = now
        for name in ("called", "dismissed"):
            tables[name].pop(old, None)
        if old in ui:
            tables["imported"][old] = ui[old]

    saved = {name: by_key(tables[name]) for name in ("dismissed", "opened")}
    consumed = by_key(tables["consumed"])
    for row in items:
        keys = identities(row)
        for k in keys:
            for mark in consumed.get(k, ()):
                tables["consumed"][mark] = now
        if row.get("historical"):
            # Use the quiet startup baseline for this ID only. The final sound
            # check also reconciles a fresh snapshot before chime and speech.
            tables["called"][row["key"]] = now
            tables["pending"].pop(row["key"], None)
        # Retain resolution at its original endpoint. It closes the other
        # projection only while the current match still proves equivalence.
        closed = tables["closed"]
        for k in row.get("closed_here", keys if row.get("closed") else ()):
            closed[k] = now
        for k in keys:
            if k in closed:
                closed[k] = now
                row["closed"] = True
        for name in ("called", "pending", "attempting", "private"):
            table = tables[name]
            if any(k in table for k in keys) or (name == "private" and row.get(name)):
                table.update(dict.fromkeys(keys, now))
        if row["key"] in tables["private"]:
            redact_prompt(row)
        # Only now are the words final.
        for k in keys:
            for name in ("dismissed", "opened"):
                table = tables[name]
                marks = saved[name].get(k, [])
                if k in table and shown_facts(row):
                    # A bare cross or visit cannot identify the terms that were shown.
                    stamp = table.pop(k)
                    marks = saved[name][k] = [mark for mark in marks if mark != k]
                    if name == "opened":
                        # Keep the visit within its own size limit. A visit never cancels a call.
                        table["old-visit:" + k] = stamp
                        continue
                    if k in ui:
                        tables["imported"][k] = ui[k]
                    for key in keys:
                        tables["called"][key] = now
                        tables["pending"].pop(key, None)
                elif "summary" not in row and not masked(row) and k in table:   # saved by an older version
                    revised = mark_of(row, k)
                    table[revised] = table.pop(k)
                    marks = [revised if mark == k else mark for mark in marks]
                    saved[name][k] = marks
                    if name == "dismissed" and k in ui:
                        tables["imported"][k] = ui[k]
                # Refresh only the actual cross or visit, never a mark on its current partner.
                for mark in marks:
                    if mark in table:
                        table[mark] = now
    return [i for i in items if i.get("live", True) and not i.get("closed")]


def merge_private(target, observations):
    for key, stamp in observations.items():
        target[key] = max(stamp, target.get(key, 0))


def inspect_source(source, now, folder, *, feed_report=None, playback_private=None):
    tables = read_state(os.path.join(folder, "state.json"))
    ui = read_times(os.path.join(folder, "dismissed.json"))
    if playback_private is not None:
        # A second check after the chime can precede the next state write.
        merge_private(tables["private"], playback_private)
        before = tables["private"].copy()
    restore_marks(tables, ui, now)
    import_consumed(tables, os.path.join(folder, "consumed.json"), now)
    rows = reconcile(source, now, tables, ui, feed_report=feed_report)
    if playback_private is not None:
        # Include activity-only and shadow identifiers, even on cancellation.
        merge_private(playback_private, {k: t for k, t in tables["private"].items() if t > before.get(k, -1)})
    return rows, tables


def after_outage(i, start, now):
    try:
        return start <= _feed_time(i.get("at")) <= now + 300
    except (ValueError, OverflowError, OSError):
        return False


def add_counts(status, counts):
    """What the lists say about themselves, taken together."""
    status["feedPartial"] = status["feedPartial"] or counts.get("feedPartial", False)
    for name in ("hiddenCount", "reviewCount"):
        status[name] = min(status[name] + counts.get(name, 0), 999999)


class Watcher:
    """Only the poller writes state. Playback can return hashed privacy marks under the lock."""

    def __init__(self, sources, state_dir, call, log=None, audio=None, settings=Settings(), waits=None):
        self.sources, self.call, self.audio = sources, call, audio
        self.settings, self.waits, self.held = settings, waits, False
        self.log = log or (lambda text: print(text, file=sys.stderr))
        private_dir(state_dir)
        self.state_file = os.path.join(state_dir, "state.json")
        self.dismissed_file = os.path.join(state_dir, "dismissed.json")
        self.opened_file = os.path.join(state_dir, "opened.json")
        self.consumed_file = os.path.join(state_dir, "consumed.json")
        self.cards_file = os.path.join(state_dir, "cards.json")
        self.restore_file = os.path.join(state_dir, "restore.json")            # written by the card window
        self.pending_file = os.path.join(state_dir, "restore.pending.json")    # taken over, not yet done
        self.saved = os.stat(self.state_file) if os.path.lexists(self.state_file) else None
        self.tables = read_state(self.state_file)
        self.called, self.dismissed = self.tables["called"], self.tables["dismissed"]
        self.opened = self.tables["opened"]
        self.pending = self.tables["pending"]
        self.attempting = self.tables["attempting"]
        if self.attempting:
            self.log("A previous sound attempt was interrupted. It will not be replayed.")
            self.called.update(self.attempting)
            self.attempting.clear()
        self.good, self.previous, self.errors = {}, {}, {}
        self.retry_after = {}  # process-local, keyed only by pending identities
        self.feed_warning = {}
        self.cards = None
        self.card_status = {}
        self.cards_at = None
        self._privacy_lock = threading.Lock()
        self._late_private = {}

    def inspect_playback(self, source):
        folder = os.path.dirname(self.state_file)
        if not isinstance(source, DatabaseSource):
            return inspect_source(source, time.time(), folder)
        # Serialize the database check with refresh through card publication.
        # Never hold this lock while playing sound or waiting for the worker.
        with self._privacy_lock:
            return inspect_source(source, time.time(), folder, playback_private=self._late_private)

    def _save(self):
        # Called under the refresh lock, before audio starts or after it has stopped.
        merge_private(self.tables["private"], self._late_private)
        for source in self.sources:
            if isinstance(source, FeedSource):
                source.merge_order(self.tables["feed_v1"])
        for name, table in self.tables.items():
            _state_table(name, table)
        saved = disk_tables(self.tables)
        _marks(saved["opened"])
        if len(json.dumps(saved)) > STATE_BYTES:
            raise StateError("Reminder storage is full. Preserve the files before recovery.")
        if self.saved is None:
            if os.path.lexists(self.state_file):
                raise StateError("Unexpected state.json. Stopping without replacing it.")
        else:
            current = os.stat(self.state_file)
            if (not os.path.samestat(current, self.saved) or current.st_mtime_ns != self.saved.st_mtime_ns
                    or current.st_size != self.saved.st_size):
                raise StateError("state.json changed outside the watcher. Stopping without replacing it.")
        # Do not change the on-disk schema before these tables are needed.
        saved = {k: v for k, v in saved.items() if k not in ("feed_v1", "opened") or v}
        write_private(self.state_file, saved)
        self.saved = os.stat(self.state_file)
        self._late_private.clear()

    def _read(self, now, ui):
        shown, ready, current, fresh = [], [], {}, {}
        status = dict(feedPartial=False, feedUnavailable=False, databaseUnavailable=False,
                      hiddenCount=0, reviewCount=0, localHiddenCount=0)
        outages = self.tables["outages"]
        self.all_read = True
        for source in self.sources:
            name = source.name
            reports, counts = [], {}
            try:
                items = reconcile(source, now, self.tables, ui, self.log,
                                  feed_report=reports.append, feed_status=counts)
            except SourceError as error:
                self.all_read = False
                add_counts(status, counts)
                if name == "database":
                    status["databaseUnavailable"] = True
                elif not counts.get("feedPartial"):
                    status["feedUnavailable"] = True
                if self.errors.get(name) != str(error):
                    self.errors[name] = str(error)
                    self.log(str(error))
                self.previous.pop(name, None)
                outages.setdefault(name, now)
                for i in self.good.get(name, []):
                    if suppressed(i, self.tables):
                        continue
                    if "privacy_probes" in i:
                        probes = (*identities(i), *i["privacy_probes"])
                        if any(k in self.tables["private"] for k in probes):
                            redact_prompt(i)
                    shown.append(dict(i, stale=True))
                continue
            add_counts(status, counts)
            recovered = self.errors.pop(name, None)
            if recovered:
                self.log("The %s can be read again." % name)
            if reports:
                warning = reports[0]
                if warning and (recovered or warning != self.feed_warning.get(name, "")):
                    self.log(warning)
                self.feed_warning[name] = warning
            outage = outages.pop(name, None)

            crossed = by_key(self.dismissed).keys() | by_key(self.tables["consumed"]).keys()
            previous = self.previous.get(name, set())
            seen = set()
            for i in items:
                key = i["key"]
                if "needs" not in i:
                    continue
                keys = identities(i)
                seen.update(keys)
                if not suppressed(i, self.tables) and any(k in crossed for k in keys):
                    self.called.update(dict.fromkeys(keys, now))    # crossed with other words: shows, silently
                if i.get("ambiguous") or suppressed(i, self.tables) or key in self.called:
                    for k in keys:
                        self.pending.pop(k, None)
                    continue
                # A restart is quiet except for work already seen but not attempted,
                # or a timestamped arrival during an initial read failure.
                if (name not in self.good and key not in self.pending
                        and not (outage is not None and after_outage(i, outage, now))):
                    self.called.update(dict.fromkeys(keys, now))
                    continue
                self.pending.update(dict.fromkeys(keys, now))
                if previous.intersection(keys):
                    ready.append(i)
                    current[key] = source
            prefixes = source.prefix if isinstance(source, FeedSource) else ("ask:", "native:")
            for key in list(self.pending):
                if key.startswith(prefixes) and key not in seen:
                    del self.pending[key]
            self.previous[name] = seen
            fresh[name] = items
            shown.extend(items)
        self._restore(now, shown, ui)
        if status["feedPartial"]:
            self.all_read = False
        for name, items in fresh.items():      # what a failed read may still show later
            self.good[name] = [i for i in items if not suppressed(i, self.tables)]
        # Count only confirmed open questions in this read. No historical
        # receipts, aliases, stale cards or silent jobs contribute a second count.
        status["localHiddenCount"] = len({i["key"] for i in shown if "needs" in i
                                          and not i.get("stale") and is_dismissed(i, self.dismissed)
                                          and not has_mark(i, self.tables["consumed"])})
        if not self.all_read and any(not k.startswith("complete:") for k in self.dismissed):
            status["manualRecoveryPending"] = True
        return shown, ready, current, status

    def _defer(self, keys, now, delay):
        for seen in self.previous.values():
            seen.difference_update(keys)
        # Even a zero-delay cancellation must sort behind untried work.
        # Keep the first retry available after two fresh reads, then back off
        # only this request, including any aliases of the attempted card.
        if any(k in self.retry_after for k in keys):
            delay = SOUND_RETRY
        self.retry_after.update(dict.fromkeys(keys, now + delay))

    def _settle_playback(self, result, now, retry_delay=0):
        # A failed load is retryable only when neither sound reached dispatch.
        if result is NOT_STARTED or result is NO_OUTPUT:
            self._defer(self.attempting, now, SOUND_RETRY if result is NO_OUTPUT else retry_delay)
        else:
            for key in self.attempting:
                self.pending.pop(key, None)
                self.called[key] = now
            self.held = False
        self.attempting.clear()
        self._save()  # a failed next read must not undo a confirmed cancellation

    def _claim_restore(self):
        """Take over a click on "Show hidden questions". This comes before dismissed.json is read, so every cross
        that was made before the click is in that read. A click made later waits in restore.json for the next poll."""
        try:
            os.replace(self.restore_file, self.pending_file)
        except FileNotFoundError:
            pass

    def _drop_restore(self):
        try:
            os.unlink(self.pending_file)
        except FileNotFoundError:
            pass

    def _restore(self, now, shown, ui):
        """Crosses made before the click no longer hide an open question. Nothing rings for it again, and nothing
        is answered. A completed card stays closed. The request is kept until _refresh has saved the result of a
        read in which every list was fresh, or until it is seven days old."""
        try:
            at = read_times(self.pending_file).get("all")
        except StateError as error:
            self.log(str(error))
            at = None
        if at is None or now - at >= KEEP:
            self._drop_restore()
            return
        kept, written = by_key(self.dismissed), by_key(ui)
        for i in shown:
            if "needs" not in i or i.get("stale") or i["key"].startswith("complete:"):
                continue
            keys = identities(i)
            crosses = [mark for k in keys for mark in written.get(k, ())]
            if any(ui[mark] > at for mark in crosses):
                continue
            hidden = is_dismissed(i, self.dismissed)
            for mark in [mark for k in keys for mark in kept.get(k, ())]:    # of earlier words too
                self.dismissed.pop(mark, None)
            for mark in crosses:
                self.tables["imported"][mark] = ui[mark]     # this cross is used up
            if hidden:
                for key in keys:
                    self.pending.pop(key, None)
                    self.called[key] = now

    def _visited(self):
        """The cards that were opened with a click. A damaged file costs only these marks, never a call."""
        try:
            marks = read_times(self.opened_file)
        except StateError as error:
            if self.errors.get("opened") != str(error):
                self.errors["opened"] = str(error)
                self.log(str(error))
            return {}
        self.errors.pop("opened", None)
        return marks

    def _read_clicks(self, now):
        try:
            import_consumed(self.tables, self.consumed_file, now)
        except StateError:
            if "clicks" not in self.errors:
                self.errors["clicks"] = "Cannot trust consumed.json. Calls paused; cards continue. Preserve the file."
                self.log(self.errors["clicks"])
            return False
        self.errors.pop("clicks", None)
        return True

    def _refresh(self, now):
        if self.audio and self.audio.playing and self.audio.future.done():
            self._settle_playback(self.audio.finish(), now)
        self._claim_restore()       # before the crosses are read
        ui = read_times(self.dismissed_file)
        merge_private(self.tables["private"], self._late_private)
        # A long pause cannot settle a still-running attempt. Only its
        # result can tell us whether another call would be safe.
        if self.audio and self.audio.playing:
            for key in self.attempting:
                self.attempting[key] = now
        if restore_marks(self.tables, ui, now, self._visited()):
            self.errors.pop("visits", None)
        elif "visits" not in self.errors:
            self.errors["visits"] = "Visit history does not fit the saved state. It is ignored and kept as it is."
            self.log(self.errors["visits"])
        clicks_ok = self._read_clicks(now)
        # Forget expired retry history before a fresh row can reuse the ID.
        for key in self.retry_after.keys() - self.pending.keys():
            del self.retry_after[key]
            for seen in self.previous.values():
                seen.discard(key)
        shown, ready, current, status = self._read(now, ui)
        self._save()  # even if card presentation fails or the process stops between reads
        if self.all_read and not any(i.get("stale") for i in shown):
            self._drop_restore()      # done and saved; until then every poll applies it again
        try:
            self._write_cards([i for i in shown if not suppressed(i, self.tables)
                               and not ("summary" in i and is_opened(i, self.opened))], status, now)
        except OSError as error:
            self.log("Could not update cards (%s). Retrying on the next poll." % type(error).__name__)
            self.cards = None
        return ready if clicks_ok else [], current

    def poll(self, now):
        with self._privacy_lock:
            ready, current = self._refresh(now)
        if ready and self.waits and self.waits(now):
            self.held = True               # the cards are there; one call speaks for all of them later
            if self.audio:
                self.audio.rest()
            return None
        self.held = self.held and bool(self.pending)
        if self.retry_after:
            self.retry_after = {k: t for k, t in self.retry_after.items() if k in self.pending}

            def deadline(row):
                return max(self.retry_after.get(k, -1) for k in identities(row))

            # Keep source order within a group. Give untried siblings first
            # choice even if preparation took longer than the retry delay.
            ready = sorted((i for i in ready if deadline(i) <= now), key=deadline)
        if self.held and ready:
            ready = [dict(ready[0], more=ready[1:])]
        if self.audio:
            candidate = self.audio.select(ready, lambda row: self._defer(identities(row), now, SOUND_RETRY))
        else:
            candidate = next(iter(ready), None)
        if candidate is None:
            return None
        keys = [key for row in (candidate, *candidate.get("more", ())) for key in identities(row)]
        # The UI can dismiss a card during a slow database read.
        recent = read_times(self.dismissed_file)
        group = (candidate, *candidate.get("more", ()))
        if any(mark in recent and now - recent[mark] < KEEP for row in group for mark in marks_of(row)):
            return None
        if not self._read_clicks(now) or any(has_mark(row, self.tables["consumed"]) for row in group):
            return None
        self.attempting.update(dict.fromkeys(keys, now))
        self._save()  # the only transition to attempted, before any audible output
        if self.audio:
            if self.audio.start(candidate, current[candidate["key"]], self) is NOT_STARTED:
                self._settle_playback(NOT_STARTED, now, retry_delay=2)
                self.audio.discard()
                self.log("Sound could not start. Rechecking the request before retrying.")
                return None
            return candidate
        try:
            result = self.call(candidate)
        except Exception as error:
            self.log("Sound attempt failed (%s). No replay. Check the card." % type(error).__name__)
            result = None
        self._settle_playback(result, now)
        return candidate

    def shutdown(self):
        if not self.audio:
            return
        result = self.audio.close()
        cancelled = (result is NOT_STARTED or result is NO_OUTPUT) and bool(self.attempting)
        feeds = [s for s in self.sources if isinstance(s, FeedSource)]
        if cancelled or self._late_private or (feeds and self.attempting):
            # Start from disk, never a partially processed failed poll.
            saved = read_state(self.state_file)
            changed = any(s.merge_order(saved["feed_v1"]) for s in feeds)
            if cancelled and set(saved["attempting"]) == set(self.attempting):
                saved["attempting"].clear()
                changed = True
            if changed or self._late_private:
                self.tables = saved
                self.attempting = saved["attempting"]
                self._save()

    def _write_cards(self, visible, status, now):
        cards = [{"key": i["key"], "mark": mark_of(i), "title": ("(not refreshed) " if i.get("stale") else "") + title(i),
                  "completion": "summary" in i,
                  "recovery": i.get("recovery") or i["caller"],
                  "question": i.get("summary") or (i.get("body") if not masked(i) and "agentAsk" not in i else "") or i["question"],
                  "opened": is_opened(i, self.opened),
                  "stale": bool(i.get("stale")), "link": i["link"], "channel": i["channel"], "thread": i["thread"],
                  "serverName": i.get("serverName", ""), "own": bool(i.get("own")),
                  "threadUnique": bool(i.get("threadUnique")),
                  "channelUnique": bool(i.get("channelUnique")),
                  "folders": list(i.get("folders") or []), "pinned": bool(i.get("pinned")),
                  "icon": ICONS[int(digest(i["caller"]), 16) % len(ICONS)],
                  "mascot": mascot(i),
                  "art": own_place(self.settings.places, i.get("place", "")).get("drawing", "")} for i in visible]
        for card, i in zip(cards, visible):
            # Asked of the question as it is now: a question that was made private has other words, and no facts.
            asked = AGENT_QUESTION.fullmatch(i["question"]) if "agentAsk" in i else None
            if asked:
                card.update(agentName=asked.group(1), agentFacts=shown_facts(i))
        faces = None
        for card, i in zip(cards, visible):             # no drawing of your own: one is made for this card
            if not card["art"]:
                if faces is None:               # read once for all new cards of this poll
                    faces = self._faces()
                card["art"] = self._picture(i, faces)
        if (cards != self.cards or status != self.card_status or self.cards_at is None
                or not 0 <= now - self.cards_at < CARD_HEARTBEAT or not os.path.isfile(self.cards_file)):
            # Timestamp the start of the read. A blocked poll must not renew old data.
            write_private(self.cards_file, {"cards": cards, "status": status, "checkedAt": now})
            self.cards, self.card_status, self.cards_at = cards, status, now
        self._drop_pictures({card["art"] for card in cards})       # only after the list no longer names them

    def _faces(self):
        """The pictures of this Mac's channels and agents, and those saved from another computer."""
        try:
            own = {"channels": {}, "agents": {}}
            for source in self.sources:
                if isinstance(source, DatabaseSource):
                    own = inkhop_pictures.openbot_faces(os.path.dirname(source.path))
            saved = inkhop_pictures.saved_faces(os.path.join(os.path.dirname(self.cards_file), "faces"))
            return own, saved
        except Exception:               # without them a card gets a drawn character
            return None

    def _picture(self, i, faces=None):
        """The name of the picture drawn for this card, or "" when none could be made."""
        try:
            action = "done" if "summary" in i else {"approval": "approve"}.get(i["needs"], i["needs"])
            inputs = (i["key"], i.get("place", ""), action, i.get("summary") or i["question"],
                      dict(self.settings.teams))
            face = None
            if faces:                   # a channel card shows the channel, any other card the agent who asks
                group, whose = ("channels", i["channel"]) if i.get("channel") else ("agents", i.get("asker", ""))
                face = faces[0 if i.get("own") else 1][group].get(whose.casefold())
            picked = inkhop_pictures.face_bytes(face) if face else None
            seed = (PICTURE_VERSION,) + inputs + ((os.path.basename(face),) if picked else ())
            name = "g-" + hashlib.sha256(json.dumps(seed, sort_keys=True).encode("utf-8")).hexdigest()[:20]
            folder = os.path.join(os.path.dirname(self.cards_file), "art")
            path = os.path.join(folder, name + ".html")
            if not os.path.isfile(path):
                page = (inkhop_pictures.draw_face(i["key"], picked[0], picked[1], action, inputs[3]) if picked
                        else draw_picture(*inputs))
                if (len(page.encode("utf-8")) > PICTURE_BYTES or page.count("<head>") != 1
                        or "http-equiv" in page.lower()):
                    return ""
                os.makedirs(folder, mode=0o700, exist_ok=True)
                write_private_bytes(path, page.encode("utf-8"))
            return name
        except Exception:               # a picture is never a reason to lose a card
            return ""

    def _drop_pictures(self, used):
        folder = os.path.join(os.path.dirname(self.cards_file), "art")
        # A name that settings.json gives to a place is yours, whatever it looks like.
        used = used | {look.get("drawing") for look in self.settings.places.values()}
        try:
            for name in os.listdir(folder):
                if PICTURE.fullmatch(name) and name[:-5] not in used:
                    os.unlink(os.path.join(folder, name))
        except OSError:
            pass                        # no folder yet, or a file that stays until the next poll


def _load_sound(path):
    """Create the sound ID without dispatching playback."""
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
    return audio, sound


def play(path, seconds):
    """Only setup errors prove that the system never received a play request."""
    try:
        audio, sound = _load_sound(path)
    except Exception:
        return NO_OUTPUT
    # Dispatch, waiting and disposal failures are all uncertain.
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

    def __init__(self, silent=False, voice="mac", chime=None, kokoro_dir=None, kokoro_python=None, log=None,
                 settings=Settings(), speaks=lambda: True):
        self.silent, self.voice, self.chime = silent, voice, chime
        self.settings, self.speaks = settings, speaks
        self.kokoro_dir, self.kokoro_python = kokoro_dir, kokoro_python or sys.executable
        self.log = log or (lambda text: print(text, file=sys.stderr))

    def __call__(self, i):
        if self.silent:
            return
        with tempfile.TemporaryDirectory() as folder:
            out = os.path.join(folder, "call.wav")
            try:
                seconds = self.prepare(i, out)
            except Exception as error:
                self.log("Speech preparation failed (%s). Chime only." % type(error).__name__)
                seconds = None
            return self.present(i, out, seconds, lambda: True)

    def _look(self, i):
        return own_place(self.settings.places, i.get("place", ""))

    def _chime(self, i):
        name = self.chime or self._look(i).get("chime") or CHIMES[int(digest(i["caller"]), 16) % len(CHIMES)]
        return "/System/Library/Sounds/%s.aiff" % name

    def _soften(self, source, target):
        """Write `target` at your volume. When that fails, the sound stays as loud as the Mac is set."""
        if self.settings.volume < 1:
            try:
                quieter(source, target, self.settings.volume)
            except (OSError, EOFError, ValueError, subprocess.SubprocessError, wave.Error) as error:
                self.log("A sound could not be made quieter (%s)." % type(error).__name__)

    def prepare(self, i, out):
        self._soften(self._chime(i), os.path.join(os.path.dirname(out), "chime.wav"))
        if not self.speaks():
            return None
        voice, count = self._look(i).get("voice", ""), len(i.get("more", ()))
        more = " One more waits on the cards." if count == 1 else " %d more wait on the cards." % count if count else ""
        text = clean("%s needs your %s: %s" % (i["caller"], i["needs"], i["question"]), 360) + more
        seconds = self._speak(text, out, voice)
        if seconds > SOUND_LIMIT:
            seconds = self._speak(clean("%s needs your %s. The question is long. Read it on the card."
                                        % (i["caller"], i["needs"]), 200) + more, out, voice)
        if not 0 < seconds <= SOUND_LIMIT:
            raise ValueError("invalid speech duration")
        return seconds

    def present(self, i, out, seconds, current):
        chime = os.path.join(os.path.dirname(out), "chime.wav")      # there when it was made quieter
        if not os.path.isfile(chime):
            chime = self._chime(i)
        try:
            valid = current()
        except SourceError:
            valid = False
        if not valid:
            self.log("Request changed or unavailable before chime. Rechecking before any call.")
            return NOT_STARTED
        chime_missing = False
        try:
            chime_missing = play(chime, 1.5) is NO_OUTPUT
        except OSError:
            self.log("The chime may have started. It will not be repeated.")
        if chime_missing:
            self.log("The chime could not be loaded.")
        try:
            speak = seconds and current()
        except SourceError:
            speak = False
        if speak:
            if play(out, seconds + 0.3) is not NO_OUTPUT:
                return
            self.log("Speech could not be loaded.")
        elif seconds:
            self.log("Request changed or unavailable before speech. Speech cancelled.")
        if chime_missing:
            self.log("No sound started. Keeping the reminder pending for a later check.")
            return NO_OUTPUT

    def _speak(self, text, out, voice=""):
        """Write the speech to `out` and return its length. Words go on standard input only."""
        if not (self._own_voice(text, out) or (self.voice == "kokoro" and self._kokoro(text, out))):
            self._mac_voice(text, out, voice)
        self._soften(out, out)
        return wave_seconds(out)

    def _own_voice(self, text, out):
        if not self.settings.voice_command:
            return False
        if spoken(self.settings.voice_command, text, out):
            return True
        self.log("Your voice command did not work, so another voice is used.")
        return False

    def _mac_voice(self, text, out, voice):
        command = ["/usr/bin/say", "-o", out, "--data-format=LEI16@22050"]
        if self.settings.speech_rate:
            command += ["-r", str(self.settings.speech_rate)]
        if voice:
            try:
                subprocess.run([*command, "-v", voice], input=text.encode("utf-8"), check=True, timeout=60)
                return
            except subprocess.CalledProcessError:
                self.log("The voice %s did not work, so the normal voice of this Mac is used." % voice)
        subprocess.run(command, input=text.encode("utf-8"), check=True, timeout=60)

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


def presentation(i):
    return i["key"], i["caller"], i["needs"], i["question"], len(i.get("more", ()))


class AudioSlot:
    """One preparation or playback, no queue. Polling owns the durable transitions."""

    def __init__(self, caller, stopping):
        self.caller, self.stopping = caller, stopping
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = self.folder = self.prepared = None
        self.playing = self.stopped = False

    def discard(self):
        if self.folder:
            self.folder.cleanup()
        self.folder = self.prepared = self.future = None

    def finish(self):
        try:
            return self.future.result()
        except Exception as error:
            self.caller.log("Playback failed (%s). No replay. Check the card." % type(error).__name__)
        finally:
            self.playing = False
            self.discard()

    def select(self, ready, defer):
        if self.playing:
            return None
        if self.future:
            if not self.future.done():
                return None
            try:
                self.seconds = self.future.result()
            except Exception as error:
                self.caller.log("Speech preparation failed (%s). Chime only." % type(error).__name__)
                self.seconds = None
            for i in ready:
                if presentation(i) == self.prepared:
                    return i
            # Repeated corrections to one question must not starve other callers.
            ready = sorted(ready, key=lambda i: i["key"] == self.prepared[0])
            self.discard()
        if ready and not self.stopping():
            try:
                self.folder = tempfile.TemporaryDirectory()
            except OSError:
                defer(ready[0])
                self.caller.log("Could not create the speech folder. Rechecking this reminder later.")
                return None
            self.path = os.path.join(self.folder.name, "call.wav")
            self.prepared = presentation(ready[0])
            self.future = self._submit_once(self.caller.prepare, ready[0], self.path)
            if self.future is NOT_STARTED:
                self.discard()
                defer(ready[0])
                self.caller.log("Could not start speech preparation. Rechecking this reminder later.")
        return None

    def rest(self):
        """No call may start now. One that is only prepared is not kept for later."""
        if not self.playing and self.future and self.future.done():
            self.discard()

    def start(self, candidate, source, watcher):
        def current():
            if self.stopped or self.stopping():
                return False
            try:
                rows, state = watcher.inspect_playback(source)
            except (SourceError, StateError, OSError):
                return False
            now = time.time()
            key = candidate["key"]
            if key not in state["attempting"] or key not in state["pending"]:
                return False
            for row in rows:
                if row["key"] != key or row.get("ambiguous"):
                    continue
                if suppressed(row, state) or key in state["called"]:
                    return False
                # The UI may have written either projection's receipt during
                # the source read. Check again immediately before each sound.
                try:
                    for file in (watcher.dismissed_file, watcher.consumed_file):
                        recent = read_times(file)
                        if any(k in recent and now - recent[k] < KEEP
                               for k in (*marks_of(candidate), *marks_of(row))):
                            return False
                except StateError:
                    return False
                same = presentation(dict(row, more=candidate.get("more", ()))) == self.prepared
                return same and not self.stopped and not self.stopping()
            return False

        future = self._submit_once(self.caller.present, candidate, self.path, self.seconds, current)
        if future is NOT_STARTED:
            return NOT_STARTED
        self.future = future
        self.playing = True

    def _submit_once(self, operation, *args):
        # submit() can raise after enqueueing, even after work has begun.
        # A fresh gate per attempt lets exactly one side claim it. Never hold
        # the lock across submission, source checks or playback.
        gate = threading.Lock()
        claimed = False
        outcome = Future()

        def claim():
            nonlocal claimed
            with gate:
                if claimed:
                    return False
                claimed = True
                return True

        def run_once(fn, *inputs):
            if not claim():
                return NOT_STARTED
            try:
                result = fn(*inputs)
            except BaseException as error:
                outcome.set_exception(error)
                raise
            outcome.set_result(result)
            return result

        try:
            return self.pool.submit(run_once, operation, *args)
        except Exception as error:
            if claim():
                return NOT_STARTED  # even a queued callback is now inert
            # The callback owns the slot and its files. Track its actual
            # completion even though submit did not return a future.
            self.caller.log("Audio work started despite an error (%s). Checking the result." % type(error).__name__)
            return outcome

    def close(self):
        self.stopped = True
        self.pool.shutdown(wait=True, cancel_futures=True)
        if self.playing and self.future:
            if self.future.cancelled():
                self.playing = False
                self.discard()
                return NOT_STARTED
            return self.finish()
        self.discard()


class CardApp:
    """Has macOS start InkHop Cards.app, and ends it with the watcher.

    macOS starts the window, not this program, so the permission belongs to the app. The window stays only while
    alive.json is renewed here, and it holds cards.lock while it runs. No process is ever signalled.
    """

    @classmethod
    def for_watcher(cls, watcher, installed):
        return cls(APP_PATH, watcher, watcher.log, "" if installed else SAMPLES)

    def __init__(self, app, watcher, log, samples=SAMPLES):
        self.app, self.watcher, self.log, self.samples = app, watcher, log, samples
        self.binary = os.path.join(app, "Contents", "MacOS", APP_BINARY)
        self.started = time.time()
        self.beating = self.launched = None
        self.up = self.warned = False

    def _file(self, name):
        return os.path.join(os.path.dirname(self.watcher.cards_file), name)

    def _beat(self):
        write_private(self._file("alive.json"), {"pid": os.getpid(), "started": self.started, "at": time.time()})

    def _start_beating(self):
        self._beat()
        if self.beating:
            return
        quiet = threading.Event()

        def renew():
            while not quiet.wait(ALIVE_EVERY):
                try:
                    self._beat()
                except OSError:
                    pass       # without it the window leaves after a minute, and keep() starts it again

        thread = threading.Thread(target=renew, daemon=True)
        thread.start()
        self.beating = quiet, thread

    def running(self):
        return card_window_runs(self._file("cards.lock"))

    def _warn(self, words):
        if not self.warned:
            self.warned = True
            self.log(words)

    def keep(self):
        if self.watcher.cards is None and self.launched is not None:
            self.close()
            return
        if self.watcher.cards is None or (not self.watcher.cards and not any(self.watcher.card_status.values())):
            return
        try:
            if self.running():
                self.up = self.launched is not None
                return
            if self.launched is not None:
                if not self.up and time.monotonic() - self.launched < LAUNCH_GRACE:
                    return
                self.log("The card window exited unexpectedly. Retrying.")
                self.launched, self.up = None, False
                self.watcher.cards = None  # regenerate cards.json before retrying
                return
            if not os.path.isfile(self.binary) or not os.access(self.binary, os.X_OK):
                self._warn("No cards: run build-app first (see README). Calls still work.")
                return
            self._start_beating()
            subprocess.run(["/usr/bin/open", "-n", "-g", self.app, "--args", self.watcher.cards_file,
                            self.watcher.dismissed_file, self.samples or "-", self._file("alive.json"),
                            self.watcher.opened_file],
                           check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.launched, self.warned = time.monotonic(), False
        except (OSError, subprocess.SubprocessError) as error:
            self._warn("Card window failed (%s). Retrying. Check OpenBot." % type(error).__name__)

    def close(self):
        if self.beating:
            quiet, thread = self.beating
            quiet.set()
            thread.join(CLOSE_WAIT)
            self.beating = None
        try:
            os.unlink(self._file("alive.json"))     # the window leaves when this is gone
        except FileNotFoundError:
            pass
        except OSError:
            self.log("Could not remove the card window's sign of life.")
        if self.launched is None:
            return
        until = time.monotonic() + CLOSE_WAIT
        try:
            while self.running():
                if time.monotonic() >= until:
                    self.log("The card window did not confirm shutdown.")
                    return
                time.sleep(0.2)
        except OSError:
            self.log("The card window did not confirm shutdown.")
            return
        self.launched, self.up = None, False


def card_window_runs(path):
    """True while a card window holds its lock."""
    import fcntl
    handle = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(handle)
    return False


class BuildError(Exception):
    """The card app was not replaced."""


def _tool(command, what):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as error:
        raise BuildError("%s failed (%s)." % (what, type(error).__name__))
    if done.returncode:
        raise BuildError("%s failed. %s" % (what, done.stderr.strip()))
    return done.stdout


def _rule(app):
    """The rule by which macOS knows the installed app again (its designated requirement)."""
    for line in _tool(["/usr/bin/codesign", "-d", "-r-", app], "Reading the installed app's signature").splitlines():
        head, found, rule = line.partition("designated => ")
        if found and head.strip() in ("", "#"):
            return rule.strip()
    raise BuildError("The installed app has no readable signing rule.")


def _bundle_id(app):
    try:
        with open(os.path.join(app, "Contents", "Info.plist"), "rb") as handle:
            return plistlib.load(handle).get("CFBundleIdentifier")
    except Exception:               # missing or damaged: not proven to be InkHop's
        return None


def _build(source, app, work):
    """Build and sign a whole new app beside the installed one, then swap them. Returns True when signed."""
    new, old = os.path.join(work, "new.app"), os.path.join(work, "old.app")
    os.makedirs(os.path.join(new, "Contents", "MacOS"))
    with open(os.path.join(new, "Contents", "Info.plist"), "wb") as out:
        plistlib.dump({"CFBundleIdentifier": APP_ID, "CFBundleName": "InkHop Cards",
                       "CFBundleExecutable": APP_BINARY, "CFBundlePackageType": "APPL",
                       "CFBundleVersion": "1", "CFBundleShortVersionString": "1.0", "LSUIElement": True}, out)
    _tool(["/usr/bin/swiftc", source, "-o", os.path.join(new, "Contents", "MacOS", APP_BINARY)], "The Swift compiler")
    found = _tool(["/usr/bin/security", "find-identity", "-p", "codesigning"], "Looking for your certificate")
    signed = '"%s"' % CERT_NAME in found
    # A certificate that is there but cannot sign stops the build. It never falls back to an unsigned one.
    _tool(["/usr/bin/codesign", "--force", "--sign", CERT_NAME if signed else "-", "--identifier", APP_ID, new],
          "Signing")
    if os.path.lexists(app):
        if _bundle_id(app) != APP_ID:
            raise BuildError("%s is not InkHop's app. It is left alone." % app)
        rule = _rule(app)
        if rule.startswith("cdhash"):           # built without a certificate: no rule that a new build could keep
            if signed:
                raise BuildError("The installed app was built without a certificate, so the new signed build cannot "
                                 "be checked against it. Move %s to the Trash yourself, then build again. macOS then "
                                 "asks for the Accessibility permission once more." % app)
        else:
            try:
                _tool(["/usr/bin/codesign", "--verify", "-R=" + rule, new], "The check against the installed app")
            except BuildError as error:
                raise BuildError("The new build does not match the installed app's signature. %s" % error)
        os.rename(app, old)
    try:
        os.rename(new, app)
    except OSError:
        if os.path.lexists(old):
            os.rename(old, app)
        raise
    return signed


def build_app(source, app=APP_PATH, state_dir=DEFAULT_STATE):
    """Make or update InkHop Cards.app. The installed app is replaced whole or left as it is."""
    handle = lock(state_dir)
    if not handle:
        print("Stop the alerts first, then build again.", file=sys.stderr)
        return 1
    try:
        if card_window_runs(os.path.join(state_dir, "cards.lock")):
            raise BuildError("A card window is still running. Wait a minute and build again.")
        if os.path.islink(app):
            raise BuildError("%s is a link. Move it away first." % app)
        folder = os.path.dirname(app)
        os.makedirs(folder, exist_ok=True)
        if not os.path.lexists(app):
            for name in sorted(os.listdir(folder)):
                kept = os.path.join(folder, name, "old.app")
                if name.startswith(".InkHop Cards.build") and os.path.lexists(kept):
                    raise BuildError("An earlier update stopped half way. Move %s back to %s, then build again."
                                     % (kept, app))
        work = tempfile.mkdtemp(prefix=".InkHop Cards.build-", dir=folder)     # this build's own, no other is touched
        try:
            signed = _build(source, app, work)
        finally:
            # Never remove the only copy: an old app that could not be put back stays in this folder.
            if os.path.lexists(app) or not os.path.lexists(os.path.join(work, "old.app")):
                shutil.rmtree(work, ignore_errors=True)
    except (BuildError, OSError) as error:
        print("InkHop Cards was not changed. %s" % error, file=sys.stderr)
        return 1
    finally:
        handle.close()
    print("Built %s" % app)
    if signed:
        print("Signed with your certificate. macOS keeps the permission for later builds signed with it.")
    else:
        print("Built without a certificate. Each update asks for the Accessibility permission again.")
    return 0


def card_source(installed):
    if installed:
        return os.path.join(sys.prefix, "share", "inkhop-notifications", "cards.swift")
    return os.path.join(HERE, "cards.swift")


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
    top.add_argument("command", choices=("run", "check", "stop", "build-app", "pause", "off", "on", "skip", "voice",
                                         "login"))
    top.add_argument("value", nargs="?", help="pause: minutes, 60 without a number. voice and login: on or off")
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
    top.add_argument("--replace-login", action="store_true",
                     help="for login on or off: replace or remove an existing InkHop login item for another copy")
    return top


def sources(args, settings=Settings()):
    found = [] if args.no_db else [DatabaseSource(args.db, settings.question_colour)]
    if args.feed:
        found.append(FeedSource(os.path.expanduser(args.feed)))
    elif settings.fetch:
        found.append(FeedSource(os.path.join(DEFAULT_STATE, "fetched.json")))
    found.extend(FeedSource(path, name) for name, path in settings.lists)
    return found


def list_fetcher(settings):
    """Fetches your list with the command from settings.json, if you named one."""
    if not settings.fetch:
        return None
    target = os.path.join(DEFAULT_STATE, "fetched.json")
    return Fetcher(settings.fetch, settings.fetch_every, lambda raw: keep_list(raw, target),
                   lambda words: print(words, file=sys.stderr))


def check(args, settings=Settings()):
    status = 0
    fetcher = list_fetcher(settings)
    if fetcher:
        try:
            if fetcher.once():
                status = 1
        finally:
            fetcher.close()
    for source in sources(args, settings):
        try:
            now = time.time()
            reports = []
            items, _ = inspect_source(source, now, DEFAULT_STATE, feed_report=reports.append)
        except (SourceError, StateError) as error:
            print(error, file=sys.stderr)
            status = 1
            continue
        count = sum("summary" in i for i in items)
        if reports and reports[0]:
            print("%s: %d visible questions, %d completed. %s" % (source.name, len(items) - count, count, reports[0]))
            status = 1
        else:
            print("%s: %d open questions, %d completed" % (source.name, len(items) - count, count))
        for i in items:
            print("  %s: %s" % (title(i), i.get("summary") or i["question"]))
            if i.get("wroteSince") and not masked(i):
                print("    You wrote there since. If this is answered or over, its agent still has to write: INKHOP DONE %s"
                      % i["askId"])
    return status


def shorten(path, most=1024 * 1024):
    """The login item only adds to its log. Empty it when it has grown too large."""
    try:
        if os.path.getsize(path) > most:
            os.truncate(path, 0)
    except OSError:
        pass


def run(args, *, installed=False, settings=Settings()):
    handle = lock(DEFAULT_STATE)
    if not handle:
        print("Alerts are already running.", file=sys.stderr)
        return 1
    forget_stop(DEFAULT_STATE)
    token = secrets.token_hex(16)
    handle.seek(0)
    handle.truncate()
    handle.write(token)
    handle.flush()

    stopping = False

    def on_signal(signum, frame):
        nonlocal stopping
        stopping = True

    def stop_requested():
        return stopping or requested(DEFAULT_STATE, token)

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, on_signal)
    control_file = os.path.join(DEFAULT_STATE, "control.json")
    caller = Caller(args.silent, args.voice, args.chime, args.kokoro_dir, args.kokoro_python, settings=settings,
                    speaks=lambda: read_control(control_file, time.time())[1])
    fetcher = list_fetcher(settings)
    watcher = cards = audio = None
    try:
        if not args.silent:
            audio = AudioSlot(caller, stop_requested)
        watcher = Watcher(sources(args, settings), DEFAULT_STATE, caller, audio=audio, settings=settings,
                          waits=None if args.silent else lambda now: calls_wait(settings, control_file, now))
        cards = None if args.no_cards else CardApp.for_watcher(watcher, installed)
        print("Alerts are on%s. Press Ctrl+C to stop." % (" (silent)" if args.silent else ""))
        if fetcher:
            fetcher.once(stop_requested)   # the list first, so that no card calls it missing at every start
        while not stop_requested():
            if fetcher:
                fetcher.tick()
            watcher.poll(time.time())
            if cards and not stop_requested():
                cards.keep()
            for _ in range(5):
                if stop_requested():
                    break
                time.sleep(1)
                if fetcher:
                    fetcher.tick()
                if audio and audio.future and audio.future.done():
                    break
        return 0
    except Stop:
        return 0
    except StateError as error:
        print("Alerts paused:", error, file=sys.stderr)
        return 1
    except OSError as error:
        print("Alerts stopped. Check local storage (%s)." % type(error).__name__, file=sys.stderr)
        return 1
    finally:
        if fetcher:
            fetcher.close()
        if cards:
            cards.close()
        if watcher:
            try:
                os.unlink(watcher.cards_file)
            except OSError:
                pass
        try:
            if watcher:
                watcher.shutdown()
            elif audio:
                audio.close()
        except (StateError, OSError) as error:
            print("Could not save final state. Privacy flags or cancellations may be missing. Check OpenBot.",
                  type(error).__name__, file=sys.stderr)
        finally:
            forget_stop(DEFAULT_STATE)
            handle.close()


def control(command, value, state_dir):
    """pause, off, on and voice: a small note for the running watcher. The cards still come in any case."""
    path = os.path.join(state_dir, "control.json")
    try:
        with open(path, encoding="utf-8") as handle:
            note = json.load(handle)
    except (OSError, ValueError, RecursionError):
        note = {}
    note = {name: note[name] for name in ("pausedUntil", "voice") if name in note} if isinstance(note, dict) else {}
    if command == "voice":
        note["voice"] = value == "on"
        words = "Calls speak the question." if note["voice"] else "Calls are only a chime. The words are on the cards."
    elif command == "pause":
        note["pausedUntil"] = time.time() + int(value or 60) * 60
        words = "No calls until %s. The cards still come." % time.strftime("%H:%M", time.localtime(note["pausedUntil"]))
    elif command == "off":
        note["pausedUntil"], words = 0, "No calls until you say on. The cards still come."
    else:
        note["pausedUntil"], words = None, "Calls are on."
    try:
        private_dir(state_dir)
        write_private(path, note)
    except OSError as error:
        print("Nothing was changed (%s)." % type(error).__name__, file=sys.stderr)
        return 1
    print(words)
    return 0


def skip(state_dir):
    """The finished-job cards leave, as if you had closed each one. A question card never leaves here: the list
    also holds cards that were not seen (folded, or not drawn yet), so only its own cross or a click closes it."""
    handle = lock(state_dir)
    if handle:
        handle.close()
        print("Alerts are not running.", file=sys.stderr)
        return 1
    try:
        now = time.time()
        shown = _load(os.path.join(state_dir, "cards.json"), {"cards": []})["cards"]
        path = os.path.join(state_dir, "dismissed.json")
        crosses = {mark: at for mark, at in read_times(path).items() if mark.startswith("complete:") or now - at < KEEP}
        crosses.update({card["mark"]: now for card in shown if card["completion"]})
        write_private(path, _marks(crosses))
    except (OSError, StateError, KeyError, TypeError) as error:
        print("Nothing was changed (%s)." % type(error).__name__, file=sys.stderr)
        return 1
    print("Finished-job cards leave in a few seconds. Question cards stay until you close each with its cross. "
          "Nothing is answered.")
    return 0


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


def login(args, installed):
    """Start the alerts at login, or no longer."""
    on = args.value == "on"
    program = ([os.path.join(sys.prefix, "bin", "inkhop-notifications")] if installed
               else [sys.executable, os.path.abspath(__file__)])
    if on:
        handle = lock(DEFAULT_STATE)
        if not handle:
            print("Stop the alerts first. macOS then starts them itself.", file=sys.stderr)
            return 1
        try:
            read_state(os.path.join(DEFAULT_STATE, "state.json"))
        except StateError as error:
            print(error, file=sys.stderr)
            return 1
        finally:
            handle.close()
    try:
        login_item(on, program + run_words(args), os.path.join(DEFAULT_STATE, "alerts.log"),
                   replace=getattr(args, "replace_login", False), program=program)
    except LoginError as error:
        print(error, file=sys.stderr)
        return 1
    print("Alerts start at login, and they are on now." if on
          else "Alerts no longer start at login. If that had started them, they have stopped.")
    return 0


def installed_main():
    """Console entry point in a dedicated Mac virtual environment."""
    return main(installed=True)


def main(argv=None, *, installed=False):
    top = parser()
    args = top.parse_args(argv)
    wanted = {"pause": "[1-9][0-9]{0,3}", "voice": "on|off", "login": "on|off"}.get(args.command, "")
    if not re.fullmatch(wanted, args.value or ("60" if args.command == "pause" else "")):
        top.error({"pause": "pause takes minutes, such as: pause 30", "voice": "voice takes on or off",
                   "login": "login takes on or off"}.get(args.command, "%s takes no further word" % args.command))
    if args.command == "stop":
        return stop()
    if args.command in ("pause", "off", "on", "voice"):
        return control(args.command, args.value, DEFAULT_STATE)
    if args.command == "skip":
        return skip(DEFAULT_STATE)
    if args.command == "build-app":
        if sys.platform != "darwin":
            print("The card app is built on macOS only.", file=sys.stderr)
            return 2
        return build_app(card_source(installed))
    if args.command == "login" and args.value == "off":
        return login(args, installed)
    if args.command == "run":
        shorten(os.path.join(DEFAULT_STATE, "alerts.log"))
    try:
        settings = read_settings(os.path.expanduser(args.settings or os.path.join(DEFAULT_STATE, "settings.json")),
                                 needed=bool(args.settings))
    except SettingsError as error:
        print(error, file=sys.stderr)
        return 2
    if args.feed and settings.fetch:
        print("settings.json fetches a list already. Leave out --feed, or name the file under lists.", file=sys.stderr)
        return 2
    if not sources(args, settings):
        print("Nothing to watch: remove --no-db or add --feed.", file=sys.stderr)
        return 2
    if args.command == "check":
        return check(args, settings)
    if sys.platform != "darwin":
        print("Alerts run on macOS only.", file=sys.stderr)
        return 2
    if args.command == "login":
        return login(args, installed)
    return run(args, installed=installed, settings=settings)


if __name__ == "__main__":
    sys.exit(main())
