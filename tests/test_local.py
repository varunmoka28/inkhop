"""Silent checks for the OpenBot Mac alerts add-on. No sound, no window, no real database.

Run from the repository root: python3 -m unittest tests.test_local
"""
import array
import importlib.util
import io
import json
import os
import re
import shutil
import pathlib
import plistlib
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import tokenize
import unittest
import wave
from datetime import datetime, timezone
from unittest import mock

ADDON = os.path.join(os.path.dirname(__file__), "..", "addons", "openbot-mac", "inkhop_alerts.py")
SPEC = importlib.util.spec_from_file_location("inkhop_alerts", ADDON)
alerts = importlib.util.module_from_spec(SPEC)
with mock.patch.object(sys, "path", [os.path.dirname(ADDON)] + sys.path):
    SPEC.loader.exec_module(alerts)

NOW = datetime(2027, 1, 15, 10, 0, tzinfo=timezone.utc).timestamp()
AT = "2027-01-15T09:00:00.000Z"
AGENT = "agent-1"
OTHER = "agent-2"
MAIN = "openbot-thread-agent-1"
SESSION = "session-1"


def make_db(path):
    """The columns the add-on reads, named as in OpenBot."""
    db = sqlite3.connect(path)
    db.executescript("""
        create table projection_channels(channel_id, channel_json);
        create table projection_channel_messages(channel_id, message_id, sequence, message_json);
        create table projection_threads(thread_id, agent_id, title);
        create table projection_agent_threads(thread_id, title, archived_at);
        create table projection_agents(agent_id, agent_json);
        create table projection_thread_messages(thread_id, message_id, turn_id, author, status, item_type,
            created_at, ordinal, message_json);
        create table projection_channel_contexts(channel_id, agent_id, thread_id);
        create table projection_thread_activities(thread_id, turn_id, activity_type, payload_json, created_at,
            last_event_sequence);
    """)
    for agent, name in ((AGENT, "Writer"), (OTHER, "Editor")):
        db.execute("insert into projection_agents values (?,?)", (agent, json.dumps({"name": name})))
    db.execute("insert into projection_threads values (?,?,?)", (MAIN, AGENT, "Writer"))
    db.execute("insert into projection_threads values (?,?,?)", (SESSION, AGENT, "internal"))
    db.execute("insert into projection_channel_contexts values (?,?,?)", ("channel-1", AGENT, SESSION))
    channel(db, "channel-1", name="launch", leadAgentId=AGENT)
    return db


def channel(db, channel_id, **fields):
    db.execute("insert into projection_channels values (?,?)", (channel_id, json.dumps(fields)))
    db.commit()


def store(db, message, author, thread):
    number = db.execute("select count(*) from projection_thread_messages").fetchone()[0]
    db.execute("insert into projection_thread_messages values (?,?,?,?,?,?,?,?,?)",
               (thread, "m%d" % number, message.get("turnId"), author, message["status"], message.get("itemType"),
                message["createdAt"], number, json.dumps(dict(message, author=author))))
    db.commit()


def say(db, text, author="assistant", at=AT, status="completed", item_type=None, thread=MAIN):
    message = {"text": text, "createdAt": at, "status": status}
    if item_type:
        message["itemType"] = item_type
    store(db, message, author, thread)


def card(request, turn="turn-1", question="Pick one?", resolution=None, secret=False, at=AT):
    """A question_prompt message as OpenBot stores it."""
    return {"text": "INKHOP ASK never: from prompt text", "createdAt": at, "status": "completed",
            "itemType": "question_prompt", "turnId": turn,
            "questionPrompt": {"requestId": request, "resolution": resolution, "questions": [
                {"id": "q", "header": "Choice", "question": question, "isSecret": secret, "options": None}]}}


def prompt(db, request, thread=MAIN, **fields):
    store(db, card(request, **fields), "assistant", thread)


def post(db, text="", kind="agent", at=AT, agent=AGENT, channel_id="channel-1", status="completed",
         item_type=None, message=None, **flags):
    message = message or {"text": text, "createdAt": at, "status": status}
    if item_type:
        message["itemType"] = item_type
    number = db.execute("select count(*) from projection_channel_messages").fetchone()[0]
    entry = dict({"message": message, "author": {"kind": kind, "id": agent}, "superseded": False}, **flags)
    db.execute("insert into projection_channel_messages values (?,?,?,?)",
               (channel_id, "c%d" % number, number, json.dumps(entry)))
    db.commit()


def activity(db, kind, sequence, request, turn="turn-1", thread=MAIN, **payload):
    db.execute("insert into projection_thread_activities values (?,?,?,?,?,?)",
               (thread, turn, kind, json.dumps(dict(payload, turnId=turn, requestId=request)), AT, sequence))
    db.commit()


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "open bot.db")
        self.db = make_db(self.path)
        self.addCleanup(self.db.close)
        self.state = os.path.join(self.folder, "state")
        self.calls, self.logs = [], []

    def watcher(self, *sources):
        return alerts.Watcher(list(sources) or [alerts.DatabaseSource(self.path)], self.state,
                              self.calls.append, self.logs.append)

    def cards(self):
        with open(os.path.join(self.state, "cards.json")) as handle:
            return json.load(handle)["cards"]

    def items(self):
        return alerts.DatabaseSource(self.path).read(NOW)

    def feed(self, items, updated="2027-01-15T09:59:00Z", **extra):
        path = os.path.join(self.folder, "open.json")
        with open(path, "w") as handle:
            json.dump({"updated": updated, "count": len(items), "items": items, **extra}, handle)
        return path


class Standalone(unittest.TestCase):
    def test_installed_and_source_card_paths(self):
        with mock.patch.object(sys, "prefix", "/private/env"), mock.patch.object(alerts, "HERE", "/src"):
            installed = alerts.CardApp.for_watcher(mock.Mock(), True)
            source = alerts.CardApp.for_watcher(mock.Mock(), False)
            self.assertEqual(alerts.card_source(True), "/private/env/share/inkhop-notifications/cards.swift")
            self.assertEqual(alerts.card_source(False), "/src/cards.swift")
        # Installed and source runs share one app in one place. Only the sample folder differs.
        self.assertEqual((installed.app, installed.samples), (alerts.APP_PATH, ""))
        self.assertEqual((source.app, source.samples), (alerts.APP_PATH, alerts.SAMPLES))
        self.assertEqual(installed.binary, os.path.join(alerts.APP_PATH, "Contents", "MacOS", "inkhop-cards"))
        self.assertEqual(alerts.APP_PATH, os.path.expanduser("~/Applications/InkHop Cards.app"))
        self.assertEqual(alerts.APP_ID, "io.github.varunmoka28.inkhop.cards")
        with mock.patch.object(alerts, "main", return_value=0) as main:
            self.assertEqual(alerts.installed_main(), 0)
            main.assert_called_once_with(installed=True)

    def test_identity_is_scoped_opaque_and_handles_missing_fields(self):
        identity = alerts.question_identity
        first = identity("room", 0, "Original?", AT)
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(first, identity("room", "0", "Correction?", None))
        self.assertNotEqual(first, identity("room", 1, "Original?", AT))
        self.assertNotEqual(first, identity("other", 0, "Original?", AT))
        self.assertNotEqual(first, identity("room", 0, "Original?", AT, local=True))
        fallback = identity("room", text="Original?")
        self.assertNotEqual(first, fallback)
        self.assertEqual(fallback, identity("room", None, "Original?", None))
        self.assertNotEqual(fallback, identity("room", None, "Original?", AT))
        self.assertNotEqual(fallback, identity("room", None, "Correction?", None))
        for bad in (False, [], {}, 0.0):
            self.assertEqual(fallback, identity("room", bad, "Original?", None))


class Detection(Case):
    def test_thread_and_channel_requests(self):
        say(self.db, "Done so far.\nINKHOP ASK a [review]: Can you review the draft?")
        post(self.db, "INKHOP ASK b [approval]: May I publish?")
        by_caller = {i["caller"]: i for i in self.items()}
        self.assertEqual(by_caller["chat with Writer"]["link"], "openbot://chat/local/agent-1")
        self.assertEqual(by_caller["chat with Writer"]["needs"], "review")
        self.assertEqual(by_caller["Writer in #launch"]["channel"], "launch")
        self.assertEqual(by_caller["Writer in #launch"]["needs"], "approval")

    def test_status_code_quotes_and_user_text_do_not_call(self):
        say(self.db, "Still working. Should I ask? Waiting.")
        say(self.db, "```\nINKHOP ASK a: example\n```\n`INKHOP ASK b: example`\n> INKHOP ASK c: quoted")
        say(self.db, "INKHOP ASK d: typed by the user", author="user")
        post(self.db, "INKHOP ASK e: typed by the user", kind="user")
        self.assertEqual(self.items(), [])

    def test_only_done_resolves(self):
        say(self.db, "INKHOP ASK a: Which colour?")
        say(self.db, "Blue please", author="user", at="2027-01-15T09:01:00.000Z")
        say(self.db, "Unrelated news. INKHOP DONE a", at="2027-01-15T09:02:00.000Z")
        post(self.db, "INKHOP DONE a", at="2027-01-15T09:03:00.000Z")      # another place
        self.assertEqual(len(self.items()), 1)
        say(self.db, "INKHOP DONE a", at="2027-01-15T09:04:00.000Z")
        self.assertEqual(self.items(), [])

    def test_only_finished_ordinary_messages_count(self):
        line = "INKHOP ASK a: No?"
        for status in ("streaming", "failed", "interrupted"):
            say(self.db, line, status=status)
        for item_type in ("commentary", "plan", "subagents", "routine"):
            say(self.db, line, item_type=item_type)
            post(self.db, line, item_type=item_type)
        post(self.db, line, status="streaming")
        post(self.db, line, superseded=True)
        post(self.db, line, deleted=True)
        say(self.db, line, thread=SESSION)                  # the channel history is the source for these
        say(self.db, line, at="2026-12-01T09:00:00.000Z")   # older than the window
        self.assertEqual(self.items(), [])

    def test_archived_places_are_skipped(self):
        channel(self.db, "old", name="old", archived=True)
        channel(self.db, "child", name="side", parentChannelId="old")
        post(self.db, "INKHOP ASK a: No?", channel_id="old")
        post(self.db, "INKHOP ASK b: No?", channel_id="child")
        say(self.db, "INKHOP ASK c: No?")
        prompt(self.db, 1)
        activity(self.db, "prompt.requested", 1, 2)
        self.db.execute("insert into projection_agent_threads values (?,?,?)", (MAIN, "Writer", AT))
        self.db.commit()
        self.assertEqual(self.items(), [])

    def test_prompt_questions_come_from_the_message(self):
        prompt(self.db, 0, question="Zero is an id?")
        prompt(self.db, "r1", question="And text?")
        prompt(self.db, 0, turn="turn-2", question="Same number, later turn?")
        prompt(self.db, 3, question="Your token is?", secret=True)
        for sequence, request in enumerate((0, "r1", 3), 1):
            activity(self.db, "prompt.requested", sequence, request)
        found = self.items()
        self.assertEqual(sorted(i["question"] for i in found),
                         sorted(["Zero is an id?", "And text?", "Same number, later turn?", alerts.GENERIC_PROMPT]))
        self.assertEqual(len({i["key"] for i in found}), 4)

    def test_closed_prompts_stay_closed_despite_stale_activity(self):
        for request, status in enumerate(("answered", "cancelled", "expired")):
            prompt(self.db, request, resolution={"status": status, "responses": {"q": "private answer"}})
            activity(self.db, "prompt.requested", request, request)
        activity(self.db, "prompt.requested", 10, "gone")
        activity(self.db, "prompt.resolved", 11, "gone")
        self.assertEqual(self.items(), [])

    def test_activity_alone_gives_a_general_line(self):
        activity(self.db, "prompt.requested", 1, 0)
        self.assertEqual([i["question"] for i in self.items()], [alerts.GENERIC_PROMPT])

    def test_channel_prompt_is_listed_once_and_either_copy_can_close_it(self):
        prompt(self.db, 0, thread=SESSION, question="Ship it?")
        post(self.db, message=card(0, question="Ship it?"))
        activity(self.db, "prompt.requested", 1, 0, thread=SESSION)
        found = self.items()
        self.assertEqual([(i["question"], i["channel"]) for i in found], [("Ship it?", "launch")])
        post(self.db, message=card(0, resolution={"status": "expired"}))
        self.assertEqual(self.items(), [])

    def test_same_id_from_two_agents_stays_separate(self):
        post(self.db, "INKHOP ASK a: Writer asks?")
        post(self.db, "INKHOP ASK a: Editor asks?", agent=OTHER)
        self.assertEqual(len({i["key"] for i in self.items()}), 2)
        post(self.db, "INKHOP DONE a", agent=OTHER)
        self.assertEqual([i["question"] for i in self.items()], ["Writer asks?"])

    def test_distinct_channel_prompt_numbers_and_duplicate_projections(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        for request in (0, 1):
            post(self.db, message=card(request))
            prompt(self.db, request, thread=SESSION)
            activity(self.db, "prompt.requested", request + 1, request, thread=SESSION)
        for step in range(1, 5):
            watcher.poll(NOW + step)
        self.assertEqual([i["question"] for i in self.calls], ["Pick one?"] * 2)
        self.assertEqual(len({i["key"] for i in self.calls}), 2)
        self.assertEqual(len(self.cards()), 2)

    def test_secret_on_either_projection_keeps_prompt_generic(self):
        for request in (0, 1):
            post(self.db, message=card(request, secret=request == 0))
            prompt(self.db, request, thread=SESSION, secret=request == 1)
        self.assertEqual([i["question"] for i in self.items()], [alerts.GENERIC_PROMPT] * 2)

    def test_corrected_channel_prompt_beats_stale_thread_copy_without_replay(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, message=card(1))
        prompt(self.db, 1, thread=SESSION)
        watcher.poll(NOW + 1)
        post(self.db, message=card(1, question="Revised?"))
        watcher.poll(NOW + 2)
        post(self.db, message=card(1, question="Latest?"))
        watcher.poll(NOW + 3)
        watcher.poll(NOW + 4)
        self.assertEqual([i["question"] for i in self.calls], ["Revised?"])
        self.assertEqual([i["question"] for i in self.cards()], ["Latest?"])


    def test_removed_markers_never_open_or_close_across_places(self):
        for flag in ("archived", "deleted", "superseded"):
            for line in ("INKHOP ASK bad: Ignore?", "INKHOP DONE keep"):
                message = dict(text=line, createdAt=AT, status="completed", **{flag: True})
                if flag == "archived" and line.endswith("Ignore?"):
                    say(self.db, "INKHOP ASK keep: Thread?")
                    post(self.db, "INKHOP ASK keep: Channel?")
                store(self.db, message, "assistant", MAIN)
                post(self.db, message=message)
                post(self.db, line, **{flag: True})
        self.assertCountEqual([i["question"] for i in self.items()], ["Channel?", "Thread?"])

    def test_same_marker_id_and_place_in_different_source_kinds(self):
        channel(self.db, MAIN, name="launch")
        say(self.db, "INKHOP ASK same: Thread?")
        post(self.db, "INKHOP ASK same: Channel?", channel_id=MAIN)
        self.assertEqual(len({i["key"] for i in self.items()}), 2)
        say(self.db, "INKHOP DONE same")
        self.assertEqual([i["question"] for i in self.items()], ["Channel?"])

    def test_old_marker_and_synthetic_channel_keys_migrate(self):
        say(self.db, "INKHOP ASK same: Thread?")
        post(self.db, message=card(1))
        watcher = self.watcher()
        old = {"local:%s:%s:same" % (MAIN, AGENT): NOW,
               "prompt:channel:channel-1:%s:turn-1:n1" % AGENT: NOW}
        alerts.write_private(watcher.dismissed_file, old)
        watcher.poll(NOW)
        self.assertEqual(self.cards(), [])
        post(self.db, message=card(2))
        again = self.watcher()
        again.poll(NOW + 1)
        self.assertEqual(len(self.cards()), 1)

    def test_delayed_context_keeps_identity_private_and_resolved(self):
        channel(self.db, "late", name="late")
        self.db.execute("insert into projection_threads values (?,?,?)", ("internal-2", OTHER, "internal"))
        watcher = self.watcher()
        watcher.poll(NOW)
        for request in (1, 2, 3):
            post(self.db, agent=OTHER, channel_id="late", message=card(request))
        prompt(self.db, 1, thread="internal-2", secret=True)
        activity(self.db, "prompt.resolved", 1, 2, thread="internal-2")
        watcher.poll(NOW + 1)
        first, second = self.cards()
        self.assertEqual(first["question"], alerts.GENERIC_PROMPT)
        alerts.write_private(watcher.dismissed_file, {second["key"]: NOW + 1})
        self.db.execute("insert into projection_channel_contexts values (?,?,?)", ("late", OTHER, "internal-2"))
        self.db.commit()
        watcher.poll(NOW + 2)
        self.assertEqual(self.cards(), [first])
        self.assertEqual([i["question"] for i in self.calls], [alerts.GENERIC_PROMPT])
        # Only the public copies remain in range after a projection refresh.
        for table in ("projection_thread_messages", "projection_thread_activities"):
            self.db.execute("update " + table + " set created_at='2025-01-01'")
        self.db.commit()
        again = self.watcher()
        again.poll(NOW + 3)
        again.poll(NOW + 4)
        self.assertEqual(self.cards(), [first])
        self.assertEqual(len(self.calls), 1)
        args = mock.Mock(no_db=False, db=self.path, feed=None)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW + 4), \
                mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(args), 0)
        output.assert_any_call("database: 2 open questions, 0 completed")
        self.assertIn(alerts.GENERIC_PROMPT, str(output.call_args_list))

    def test_superseded_copy_does_not_close_replacement(self):
        post(self.db, message=card(2, resolution={"status": "cancelled"}), superseded=True)
        post(self.db, message=card(2, question="Replacement?"))
        self.assertEqual([i["question"] for i in self.items()], ["Replacement?"])
        activity(self.db, "prompt.resolved", 2, 2, thread=SESSION)
        self.assertEqual(self.items(), [])


class SessionIsolation(Case):
    def quiet_cards(self, count):
        cards = self.cards()
        self.assertEqual(len(cards), count)
        self.assertEqual(len({c["key"] for c in cards}), count)
        self.assertTrue(all(c["question"] == alerts.GENERIC_PROMPT and not c["link"] for c in cards))
        self.assertEqual(self.calls, [])
        return {c["key"] for c in cards}

    def test_two_sessions_under_one_channel_close_and_dismiss_independently(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        self.db.execute("insert into projection_threads values (?,?,?)", ("second", AGENT, "internal"))
        self.db.execute("insert into projection_channel_contexts values (?,?,?)", ("channel-1", AGENT, "second"))
        post(self.db, message=card(1, question="Potential copy"))
        prompt(self.db, 1, thread=SESSION, secret=True)
        prompt(self.db, 1, thread="second", question="Potential copy")
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        keys = self.quiet_cards(3)
        activity(self.db, "prompt.resolved", 1, 1, thread=SESSION)
        watcher.poll(NOW + 3)
        survivor = alerts.local_key("native", ("thread", "second"), "turn-1", "n1")
        self.assertEqual(self.quiet_cards(2), keys - {alerts.local_key("native", ("thread", SESSION), "turn-1", "n1")})
        alerts.write_private(watcher.dismissed_file, {survivor: NOW + 3})
        self.watcher().poll(NOW + 4)
        self.assertEqual(self.quiet_cards(1), {alerts.local_key("native", ("channel", "channel-1", AGENT),
                                                                "turn-1", "n1")})

    def test_two_channels_one_session_and_unmapped_collisions_in_both_directions(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        channel(self.db, "other", name="other")
        self.db.execute("insert into projection_channel_contexts values (?,?,?)", ("other", AGENT, SESSION))
        for cid in ("channel-1", "other"):
            post(self.db, channel_id=cid, message=card(1))
        prompt(self.db, 1, thread=SESSION, secret=True)
        watcher.poll(NOW + 1)
        self.quiet_cards(3)
        activity(self.db, "prompt.resolved", 1, 1, thread=SESSION)
        watcher.poll(NOW + 2)
        self.quiet_cards(2)
        for tid in ("a", "b"):
            self.db.execute("insert into projection_threads values (?,?,?)", (tid, OTHER, "internal"))
            prompt(self.db, 2, thread=tid, secret=(tid == "a"))
        post(self.db, agent=OTHER, message=card(2))
        activity(self.db, "prompt.resolved", 2, 3, thread="a")
        for cid in ("channel-1", "other"):
            post(self.db, agent=OTHER, channel_id=cid, message=card(3))
        watcher.poll(NOW + 3)
        watcher.poll(NOW + 4)
        self.quiet_cards(7)

    def test_remapping_redacts_orphan_and_replacement_before_check_or_playback(self):
        source = alerts.DatabaseSource(self.path)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        post(self.db, message=card(4, question="Possible copy"))
        prompt(self.db, 4, thread=SESSION, secret=True)
        activity(self.db, "prompt.resolved", 1, 4, thread=SESSION)
        post(self.db, message=card(6, question="Possible copy"))
        prompt(self.db, 6, thread=SESSION, secret=True)
        watcher.poll(NOW + 1)
        self.assertEqual([i["question"] for i in self.cards()], [alerts.GENERIC_PROMPT])
        # Only the historical pair links the now-independent sidebar thread.
        self.db.execute("update projection_channel_contexts set thread_id='new'")
        self.db.execute("insert into projection_threads values (?,?,?)", ("new", AGENT, "internal"))
        self.db.execute("insert into projection_agent_threads values (?,?,?)", (SESSION, "old", None))
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.execute("update projection_thread_activities set created_at='2025-01-01'")
        prompt(self.db, 4, thread=SESSION, question="Possible copy")
        prompt(self.db, 4, thread="new", question="Possible copy")
        prompt(self.db, 6, thread=SESSION, question="Possible copy")
        prompt(self.db, 6, thread="new", question="Possible copy")
        args = mock.Mock(no_db=False, db=self.path, feed=None)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW + 2), \
                mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(args), 0)
        output.assert_any_call("database: 5 open questions, 0 completed")
        self.assertNotIn("Possible copy", str(output.call_args_list))
        rows, _ = alerts.inspect_source(source, NOW + 2, self.state)
        self.assertTrue(all(i.get("ambiguous") and not i["aliases"] for i in rows))
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        self.quiet_cards(5)
        self.assertNotIn("Possible copy", json.dumps(alerts.read_state(watcher.state_file)))

    def test_old_channel_becomes_orphan_when_thread_moves(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, message=card(5, secret=True))
        prompt(self.db, 5, thread=SESSION)
        watcher.poll(NOW + 1)
        channel(self.db, "new", name="new")
        self.db.execute("update projection_channel_contexts set channel_id='new'")
        post(self.db, channel_id="new", message=card(5))
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        self.quiet_cards(3)
        activity(self.db, "prompt.resolved", 1, 5, thread=SESSION)
        self.watcher().poll(NOW + 4)
        self.quiet_cards(2)

    def test_conflict_seen_only_on_replacement_survives_return_of_previous_pair(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        prompt(self.db, 8, thread=SESSION)
        watcher.poll(NOW + 1)
        # The channel has no message while a private replacement is visible.
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.execute("update projection_channel_contexts set thread_id='new'")
        self.db.execute("insert into projection_threads values (?,?,?)", ("new", AGENT, "internal"))
        prompt(self.db, 8, thread="new", secret=True)
        watcher.poll(NOW + 2)
        self.quiet_cards(1)
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.execute("update projection_channel_contexts set thread_id=?", (SESSION,))
        post(self.db, message=card(8, question="Possible copy"))
        prompt(self.db, 8, thread=SESSION, question="Possible copy")
        again = self.watcher()
        again.poll(NOW + 3)
        again.poll(NOW + 4)
        self.quiet_cards(2)

    def test_legacy_marker_collision_stays_quarantined_after_one_closes(self):
        channel(self.db, MAIN, name="launch")
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK same: Thread?")
        post(self.db, "INKHOP ASK same: Channel?", channel_id=MAIN)
        receipt = "local:%s:%s:same" % (MAIN, AGENT)
        alerts.write_private(watcher.dismissed_file, {receipt: NOW})
        watcher.poll(NOW + 1)
        self.quiet_cards(2)
        self.assertIn(alerts.local_key("legacy", receipt), watcher.tables["quarantine"])
        self.assertFalse(watcher.dismissed)
        self.assertTrue(any("Ambiguous historical" in line for line in self.logs))
        say(self.db, "INKHOP DONE same")
        again = self.watcher()
        again.poll(NOW + 2)
        again.poll(NOW + 3)
        self.quiet_cards(1)


class Completions(Case):
    line = "INKHOP COMPLETE job-1a-2: Draft ready."
    job = {"completionId": "A", "summary": "Draft ready.", "by": "Writer", "place": "c1",
           "where": "#launch", "at": AT, "channelName": "launch", "channelThread": "draft",
           "link": "openbot://chat/local/agent-1", "switchLink": "openbot://chat/local/agent-2"}

    def test_completion_boundaries_in_markers_and_feed(self):
        valid = [("A", "!"), ("b" + "9-a" * 21, "é" * 119 + "."), ("X-7", "Gotowe, już!")]
        invalid = [(job, "Ready.") for job in ("", "a" * 65, "1a", "-a", "a_b", "a.b", "a b", "aó")]
        invalid += [("A", result) for result in (
            "", "   ", "a\nb", "a\rb", "a\u2028b", "a\tb", "a" * 121, "a" * 120 + " ",
            "a" + " " * 119 + "b", "[[volm 1]]")]
        for job, result in valid + invalid:
            with self.subTest(job=job, result=result):
                accepted = (job, result) in valid
                line = f"INKHOP COMPLETE {job}: {result}"
                self.assertEqual(list(alerts.markers(line)), [("complete", job, result)] if accepted else [])
                entry = dict(self.job, completionId=job, summary=result)
                source = alerts.FeedSource(self.feed([], completions=[entry]))
                self.assertEqual([i["summary"] for i in source.read(NOW)], [result] if accepted else [])

    def test_question_ids_still_allow_digit_start_dot_and_underscore(self):
        text = "INKHOP ASK 1_a.b: Ready?\nINKHOP DONE 1_a.b"
        self.assertEqual(list(alerts.markers(text)), [("ask", "1_a.b", "answer", "Ready?"), ("done", "1_a.b")])

    def test_only_final_standalone_marker(self):
        for prefix in ("    ", "\t", "> ", "Example: ", "```text\n", "~~~\n", "````\n```\n"):
            say(self.db, prefix + self.line)
        for text in ("Completed", "Status: done", self.line + "\nMore words", "INKHOP COMPLETE a: ",
                     "INKHOP COMPLETE .bad: No", "INKHOP COMPLETE a: [[volm 1]]",
                     "INKHOP COMPLETE " + "x" * 65 + ": No"):
            post(self.db, text)
        self.assertEqual(self.items(), [])
        say(self.db, "INKHOP COMPLETE earlier: Example\n" + self.line + "\r\n", item_type="final_answer")
        self.assertEqual([i["summary"] for i in self.items()], ["Draft ready."])

    def test_excluded_messages(self):
        say(self.db, self.line, author="user")
        post(self.db, self.line, kind="user")
        say(self.db, self.line, thread=SESSION)
        for fields in ({"status": "streaming"}, {"item_type": "commentary"}, {"item_type": "plan"}):
            say(self.db, self.line, **fields)
            post(self.db, self.line, **fields)
        for flag in ("deleted", "superseded", "archived"):
            post(self.db, self.line, **{flag: True})
            store(self.db, {"text": self.line, "createdAt": AT, "status": "completed", flag: True},
                  "assistant", MAIN)
        channel(self.db, "old", archived=True)
        post(self.db, self.line, channel_id="old")
        self.assertEqual(self.items(), [])

    def test_places_authors_and_done(self):
        channel(self.db, "side", name="draft", parentChannelId="channel-1")
        self.db.execute("insert into projection_threads values (?,?,?)", ("side", AGENT, "Draft"))
        say(self.db, self.line)
        say(self.db, self.line, thread="side")
        post(self.db, self.line, channel_id="side")
        post(self.db, self.line, agent=OTHER)
        post(self.db, "INKHOP ASK job-1a-2: Ready?\n" + self.line)
        self.assertEqual(len({i["key"] for i in self.items()}), 6)
        post(self.db, "INKHOP DONE job-1a-2")
        jobs = self.items()
        self.assertEqual(len(jobs), 5)
        self.assertTrue(all("summary" in i for i in jobs))
        self.assertIn(("launch", "draft", self.job["link"]),
                      [(i["channel"], i["thread"], i["link"]) for i in jobs])
        self.assertEqual({i["link"] for i in jobs if not i["channel"]},
                         {self.job["link"], self.job["link"] + "?thread=side"})

    def test_correction_dismissal_restart_and_mixed_calls(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, self.line)
        watcher.poll(NOW + 1)
        key = self.cards()[0]["key"]
        self.assertNotIn(key, watcher.previous["database"])
        say(self.db, self.line.replace("Draft", "Revision"))
        say(self.db, "INKHOP ASK job-1a-2: Ready?")
        watcher.poll(NOW + 2)
        self.assertEqual([c["question"] for c in self.cards() if c["key"] == key], ["Revision ready."])
        self.assertTrue(self.cards()[-1]["title"].startswith("Completed"))
        with open(watcher.dismissed_file, "w") as handle:
            json.dump({key: NOW + 2}, handle)
        watcher.poll(NOW + 3)
        say(self.db, self.line)
        again = self.watcher()
        again.poll(NOW + 4)
        again.poll(NOW + 5)
        self.assertNotIn(key, again.called)
        self.assertEqual([c["question"] for c in self.cards()], ["Ready?"])
        self.assertEqual([i["question"] for i in self.calls], ["Ready?"])

    def test_show_hidden_leaves_a_crossed_completed_card_closed(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, self.line)
        watcher.poll(NOW + 1)
        key = self.cards()[0]["key"]
        alerts.write_private(watcher.dismissed_file, {key: NOW + 2})
        watcher.poll(NOW + 3)
        alerts.write_private(os.path.join(self.state, "restore.json"), {"all": NOW + 4})
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        self.assertEqual((self.cards(), self.calls), ([], []))
        self.assertIn(key, watcher.dismissed)

    def test_check_reports_both_kinds(self):
        say(self.db, "INKHOP ASK a: Ready?\n" + self.line)
        args = mock.Mock(no_db=False, db=self.path, feed=None)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW), mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(args), 0)
        output.assert_any_call("database: 1 open questions, 1 completed")
        output.assert_any_call("  Completed: chat with Writer: Draft ready.")

    def test_unusable_database_channel_keeps_manual_choice_without_lead(self):
        channel(self.db, "blank", name="   ", leadAgentId=AGENT)
        channel(self.db, "hidden", name="[[draft]]", leadAgentId=AGENT)
        channel(self.db, "child", name="draft", parentChannelId="hidden")
        for cid in ("blank", "hidden", "child", "channel-1"):
            post(self.db, "INKHOP ASK a: Ready?\n" + self.line, channel_id=cid)
        items = self.items()
        for completed in (False, True):
            rows = [i for i in items if ("summary" in i) == completed]
            routes = [(i["channel"], i["thread"], i["link"]) for i in rows]
            self.assertCountEqual(routes, [("", "", "")] * 3 + [("launch", "", self.job["link"])])
            self.assertCountEqual([i["recovery"] for i in rows],
                                  ["Writer in #unnamed channel"] * 2 + ["Writer in #unnamed channel > draft", ""])

    def test_missing_parent_or_needed_thread_title_leaves_only_a_manual_choice(self):
        channel(self.db, "orphan", name="draft", parentChannelId="gone", leadAgentId=AGENT)
        channel(self.db, "untitled", name=" ", parentChannelId="channel-1")
        for cid in ("orphan", "untitled"):
            post(self.db, "INKHOP ASK a: Ready?", channel_id=cid)
        items = self.items()
        self.assertEqual([(i["channel"], i["thread"], i["link"], i["opened"]) for i in items],
                         [("", "", "", False)] * 2)
        self.assertCountEqual([i["recovery"] for i in items],
                              ["Writer in a thread draft of a missing channel",
                               "Writer in a thread without a title in #launch"])

    def test_feed_thread_without_a_usable_title_is_not_its_channel(self):
        route = dict(channelName="launch", channelThread="  ", switchLink=self.job["switchLink"], opened=True)
        path = self.feed([dict(Feed.entry, **route)], completions=[dict(self.job, **route)])
        items = alerts.FeedSource(path).read(NOW)
        self.assertEqual([(i["channel"], i["thread"], i["link"], i["opened"]) for i in items],
                         [("", "", "", False)] * 2)
        self.assertTrue(all(i["recovery"] for i in items))

    def test_channel_route_requires_a_usable_name(self):
        for name, thread in ((None, "draft"), ("", "draft"), (" ", "draft"), ("[[volm 1]]", "draft"),
                             (7, "draft"), (" ", ""), ("[[draft]]", "")):
            route = dict(channelName=name, channelThread=thread, switchLink=self.job["switchLink"])
            path = self.feed([dict(Feed.entry, **route)], completions=[dict(self.job, **route)])
            question, = alerts.FeedSource(path).read(NOW)
            self.assertEqual((question["question"], question["link"]), ("May I?", ""))
            self.assertEqual((question["channel"], question["thread"]), ("", ""))

    def test_direct_chat_ignores_switch_link_with_absent_or_empty_channel(self):
        for fields in ({}, {"channelName": "", "channelThread": ""}):
            def direct(entry):
                data = {k: v for k, v in entry.items() if k not in ("channelName", "channelThread")}
                return dict(data, switchLink=self.job["switchLink"], **fields)
            path = self.feed([direct(Feed.entry)], completions=[direct(self.job)])
            items = alerts.FeedSource(path).read(NOW)
            self.assertEqual([(i["channel"], i["link"]) for i in items], [("", self.job["link"])] * 2)

    def test_question_metadata_and_misfiled_jobs(self):
        watcher = self.watcher(alerts.FeedSource(self.feed([])))
        watcher.poll(NOW)
        items = [dict(Feed.entry, number=1, summary=None),
                 dict(Feed.entry, number=2, summary="Metadata", question="Second?"),
                 dict(Feed.entry, number=3, completionId=None)]
        for number, field in enumerate(("type", "kind", "needs"), 4):
            items.append(dict(Feed.entry, number=number, **{field: "Completion"}))
        self.feed(items)
        for step in range(1, 6):
            watcher.poll(NOW + step)
        self.assertEqual([i["question"] for i in self.calls], ["May I?", "Second?"])
        self.assertEqual(len(self.cards()), 2)

    def test_invalid_time_cannot_replace_valid_completion(self):
        invalid = ["2027-01-15T09:58:00Z.1", "2027-01-15", "2027-02-29T10:00:00Z",
                   "2027-01-15T25:00:00Z", "2027-01-15T09:58:00+01:60"]
        for at in ("2027-01-15T09:58:00Z", "2027-01-15T09:58:00.1Z", "2027-01-15T10:58:00.1234567+01:00",
                   "2027-01-15T04:58:00-05:00"):
            jobs = [dict(self.job, at=at)] + [dict(self.job, at=t, summary="Invalid") for t in invalid]
            path = self.feed([], updated="2027-01-15T09:59:00.1234Z", completions=jobs)
            job, = alerts.FeedSource(path).read(NOW)
            self.assertEqual(job["summary"], self.job["summary"], at)

    def test_mixed_stale_feed_needs_two_fresh_reads(self):
        watcher = self.watcher(alerts.FeedSource(self.feed([])))
        watcher.poll(NOW)
        self.feed([Feed.entry], completions=[self.job])
        watcher.poll(NOW + 1)
        self.feed([], updated="2027-01-15T08:00:00Z")
        watcher.poll(NOW + 2)
        self.assertEqual([c["question"] for c in self.cards()], ["May I?", "Draft ready."])
        self.assertTrue(all("not refreshed" in c["title"] for c in self.cards()))
        self.feed([Feed.entry], completions=[self.job])
        watcher.poll(NOW + 3)
        self.assertEqual(self.calls, [])
        self.assertFalse(any("not refreshed" in c["title"] for c in self.cards()))
        watcher.poll(NOW + 4)
        watcher.poll(NOW + 5)
        self.assertEqual([i["question"] for i in self.calls], ["May I?"])

    def test_dismissal_survives_absence_and_restart_only_for_same_server(self):
        first = dict(self.job, place="server-a/channel-1/thread-2")
        second = dict(self.job, place="server-b/channel-1/thread-2", summary="Other server")
        source = alerts.FeedSource(self.feed([], completions=[first, second]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        a, b = self.cards()
        self.assertNotEqual(a["key"], b["key"])
        with open(watcher.dismissed_file, "w") as handle:
            json.dump({a["key"]: NOW}, handle)
        self.feed([])
        watcher.poll(NOW + 1)
        # Isolate saved watcher state from the UI dismissal file.
        with open(watcher.dismissed_file, "w") as handle:
            json.dump({}, handle)
        later = NOW + alerts.KEEP + 60
        updated = datetime.fromtimestamp(later, timezone.utc).isoformat()
        self.feed([], updated=updated)
        watcher.poll(later)
        edited = dict(first, summary="Corrected", where="#renamed", switchLink=first["link"])
        self.feed([], updated=updated, completions=[edited, second])
        restarted = self.watcher(source)
        restarted.poll(later + 1)
        restarted.poll(later + 2)
        self.assertEqual(self.cards(), [b])
        self.assertEqual(self.calls, [])

    def test_feed_mixed_validation_routing_and_dismissal(self):
        source = alerts.FeedSource(self.feed([]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        question = dict(Feed.entry, by="Writer")
        items = [question, dict(question, completionId="A", summary="Wrong list", question="Wrong?"),
                 dict(question, number=2, needs="completed"), dict(question, number=3, completionId=None)]
        bad = [None, question, dict(self.job, question="Call?")]
        for field in ("completionId", "summary", "at", "place", "where", "by"):
            bad.append(dict(self.job, **{field: []}))
        bad.extend([dict(self.job, completionId="/"), dict(self.job, at="bad")])
        self.feed(items, completions=bad)
        watcher.poll(NOW + 1)
        self.assertEqual([c["question"] for c in self.cards()], ["May I?"])
        self.feed(items, completions=[self.job, dict(self.job, summary="Edited")])
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        self.assertEqual(len(self.cards()), 2)
        job = self.cards()[-1]
        self.assertEqual((job["question"], job["thread"], job["link"]), ("Edited", "draft", self.job["switchLink"]))
        with open(watcher.dismissed_file, "w") as handle:
            json.dump({job["key"]: NOW + 3}, handle)
        self.feed(items, completions={})
        watcher.poll(NOW + 4)
        self.feed(items, completions=[dict(self.job, switchLink="file:///x", link="https://example.invalid")])
        self.assertEqual(source.read(NOW)[-1]["link"], "")
        self.watcher(source).poll(NOW + 5)
        self.assertEqual([c["question"] for c in self.cards()], ["May I?"])
        self.assertEqual([i["question"] for i in self.calls], ["May I?"])


class Calls(Case):
    def test_baseline_then_one_call_after_two_reads(self):
        say(self.db, "INKHOP ASK old: Old question?")
        watcher = self.watcher()
        watcher.poll(NOW)
        watcher.poll(NOW + 5)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.cards()), 1)
        say(self.db, "INKHOP ASK new: New question?")
        watcher.poll(NOW + 10)
        self.assertEqual(self.calls, [])
        for step in range(3, 7):
            watcher.poll(NOW + step * 5)
        self.assertEqual([i["question"] for i in self.calls], ["New question?"])

    def test_restart_does_not_replay(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: Once?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        again = self.watcher()
        again.poll(NOW + 15)
        again.poll(NOW + 20)
        self.assertEqual(len(self.calls), 1)

    def test_dismiss_hides_only_that_reminder(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?\nINKHOP ASK b: Second?")
        watcher.poll(NOW + 5)
        first = self.cards()[0]["key"]
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({first: NOW + 6}, handle)
        watcher.poll(NOW + 10)
        watcher.poll(NOW + 15)
        self.assertEqual([i["question"] for i in self.calls], ["Second?"])
        self.assertEqual([c["question"] for c in self.cards()], ["Second?"])
        self.assertEqual(len(self.items()), 2)       # the source is never changed

    def test_resolved_before_it_is_stable_never_calls(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: Gone soon?")
        watcher.poll(NOW + 5)
        say(self.db, "INKHOP DONE a", at="2027-01-15T09:05:00.000Z")
        watcher.poll(NOW + 10)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.cards(), [])

    def test_edited_words_do_not_ring_or_undo_a_dismissal(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First words?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        key = self.cards()[0]["key"]
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({key: NOW + 11}, handle)
        say(self.db, "INKHOP ASK a: Better words?", at="2027-01-15T09:01:00.000Z")
        watcher.poll(NOW + 15)
        watcher.poll(NOW + 20)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.cards(), [])

    def cross(self, key, at):
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({key: at}, handle)

    def show_again(self, at):                      # what a click on "Show hidden question" writes
        alerts.write_private(os.path.join(self.state, "restore.json"), {"all": at})

    def hidden_count(self):
        with open(os.path.join(self.state, "cards.json")) as handle:
            return json.load(handle)["status"]["localHiddenCount"]

    def one_crossed_card(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        key = self.cards()[0]["key"]
        self.cross(key, NOW + 11)
        watcher.poll(NOW + 15)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))
        return watcher, key

    def test_show_hidden_brings_a_card_back_quietly_and_for_good(self):
        watcher, key = self.one_crossed_card()
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        watcher.poll(NOW + 25)                     # dismissed.json still holds the old cross
        self.assertEqual(([c["key"] for c in self.cards()], self.hidden_count()), ([key], 0))
        again = self.watcher()                     # and after a restart
        again.poll(NOW + 30)
        again.poll(NOW + 35)
        self.assertEqual([c["key"] for c in self.cards()], [key])
        self.assertEqual(len(self.calls), 1)       # it rang once, before the cross
        self.assertFalse(os.path.exists(os.path.join(self.state, "restore.json")))
        self.assertEqual(len(self.items()), 1)     # nothing is answered or changed at the source

    def test_confirmed_arrival_consumes_only_its_notification(self):
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")
        body = swift.split("func arrive(_ now")[1].split("\n}\n")[0]
        self.assertIn('depart(now.card, "Opened \\u{2713}", front: front)', body)
        self.assertNotIn("putAway(", body)             # never past the second look at the list
        depart = swift.split("func depart(_ card: Card")[1].split("\n}\n")[0]
        self.assertIn("if notes[key] == note { finish(card) }", depart)
        self.assertNotIn("putAway(", depart)
        self.assertIn("click: clicks)", depart)        # one click's note is not the next one's
        leave = swift.split("func leave(_ card: Card) {")[1].split("\n}\n")[0]
        self.assertLess(leave.index("if currentCard(card) != nil {"), leave.index("save(card.mark, in: consumedFile)"))
        self.assertIn("outdated(card)", leave)             # a changed card stays and says so
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        mark = self.cards()[0]["mark"]
        alerts.write_private(watcher.opened_file, {mark: NOW + 11})
        alerts.write_private(watcher.consumed_file, {mark: NOW + 12})
        watcher.poll(NOW + 15)
        again = self.watcher()                                         # and after a restart
        again.poll(NOW + 20)
        self.assertEqual((self.cards(), self.hidden_count(), len(self.items())), ([], 0, 1))
        say(self.db, "INKHOP ASK b: Second?")
        again.poll(NOW + 25)
        again.poll(NOW + 30)
        self.assertEqual([c["question"] for c in self.cards()], ["Second?"])
        self.show_again(NOW + 31)
        again.poll(NOW + 35)
        self.assertEqual(sorted(c["question"] for c in self.cards()), ["Second?"])

    def swift_part(self, start, end="\n}\n"):
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")
        return swift.split(start)[1].split(end)[0]

    @unittest.skipUnless(shutil.which("swift"), "Swift interpreter required for the card callback fixture")
    def test_direct_link_callback_retains_retry_and_separates_receipts(self):
        source = pathlib.Path(ADDON).with_name("cards.swift").read_text()
        fixture = pathlib.Path(__file__).with_name("direct_link_fixture.swift").read_text()
        declarations = []
        for start in ("struct Card:", "struct Note:", "func sameRoute(", "func currentCard(",
                      "func giveUp(", "func directReply(", "func depart(", "func leave(_ card", "func arrive(",
                      "func putAway(", "func stackCards(", "func showSentChats("):
            begin = source.index(start)
            end = source.index("\n}\n", begin) + 2
            declarations.append(source[begin:end])
        program = fixture.replace("// PRODUCTION DECLARATIONS", "\n".join(declarations))
        subprocess.run(["swift", "-"], input=program, text=True, check=True, timeout=60)

    def test_direct_link_leaves_even_when_openbot_stays_behind(self):
        direct = self.swift_part("func directReply(")
        # Only delivery errors, wrong app or missing link give up; staying behind still departs to sentChats.
        self.assertEqual(direct.count("giveUp("), 1)
        after_wait = direct.split("whenInFront(", 1)[1]
        self.assertNotIn("giveUp(", after_wait)
        self.assertIn("depart(", after_wait)
        self.assertIn("sentChats[", after_wait)
        self.assertIn("now.until.addingTimeInterval(", direct)
        fixture = pathlib.Path(__file__).with_name("direct_link_fixture.swift").read_text(encoding="utf-8")
        self.assertIn("inFront = false", fixture)

    def test_only_confirmed_channel_arrival_consumes_a_card(self):
        follow = self.swift_part("func follow(_ clicked")
        self.assertEqual(re.findall(r"\barrive\(now\)", follow), ["arrive(now)"])
        self.assertIn("case .there: arrive(now)", follow)
        self.assertIn("directReply(now, link: link, process: process, error: error, cold: cold)", follow)
        for word in ("depart(", "leave(", "putAway(", "save("):
            self.assertNotIn(word, follow)
            self.assertNotIn(word, self.swift_part("func giveUp(_ now"))

    def test_each_failed_click_keeps_its_card(self):
        follow = self.swift_part("func follow(_ clicked")
        arms = follow.split("switch result {")[1]
        # thread not chosen, not found, folder closed, not sure it opened, and the other stops
        for case, after in (("channel", "twice"), ("nowhere", "server"), ("closed", "nowhere"),
                            ("unsure", "closed"), ("twice", "maybeTwice"), ("maybeTwice", "unsure"),
                            ("server", "changed"), ("left", None)):
            arm = arms.split("case .%s:" % case)[1]
            arm = arm.split("case .%s:" % after)[0] if after else arm.split("}")[0]
            with self.subTest(case=case):
                self.assertIn("giveUp(now", arm)
                self.assertNotIn("sent(now)", arm)
                self.assertNotIn("arrive(now)", arm)
        self.assertIn("guard error == nil, let process = process else {", follow)

    def test_an_unrelated_read_still_leaves_the_question_available(self):
        say(self.db, "INKHOP ASK t1: May I?")
        watcher = self.watcher()
        watcher.poll(NOW)
        watcher.poll(NOW + 5)
        card, = self.cards()
        self.assertTrue(card["link"])
        self.assertFalse(card["opened"])
        # A read for another reason remains independent of the direct callback.
        with mock.patch.object(alerts, "is_opened", return_value=True):
            for step in (10, 3600, 3 * 86400):
                watcher.poll(NOW + step)
                again, = self.cards()
                self.assertEqual((again["mark"], again["opened"]), (card["mark"], True))
        self.assertEqual((watcher.dismissed, self.hidden_count()), ({}, 0))

    def app_cross(self, at, file="dismissed.json"):
        """What the window saves for the cards that it shows now."""
        marks = {c["mark"]: at for c in self.cards()}
        alerts.write_private(os.path.join(self.state, file), marks)
        return marks

    def test_a_changed_question_under_its_number_shows_again_without_a_call(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK t1: Send the draft?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        first, = self.cards()
        calls = len(self.calls)
        self.app_cross(NOW + 11)
        watcher.poll(NOW + 15)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))
        say(self.db, "INKHOP ASK t1: Delete the draft?", at="2027-01-15T09:01:00.000Z")
        for step in (20, 25, 30):
            if step > 20:
                watcher = self.watcher()
            watcher.poll(NOW + step)
            second, = self.cards()
            self.assertEqual((second["key"], second["question"]), (first["key"], "Delete the draft?"))
            self.assertNotEqual(second["mark"], first["mark"])
        self.assertEqual((len(self.calls), self.hidden_count()), (calls, 0))
        self.app_cross(NOW + 31)                               # both wordings are crossed now
        watcher.poll(NOW + 35)
        self.assertEqual(self.cards(), [])
        self.show_again(NOW + 36)                              # Undo takes back the crosses of earlier words too
        watcher.poll(NOW + 40)
        say(self.db, "INKHOP ASK t1: Send the draft?", at="2027-01-15T09:02:00.000Z")
        watcher.poll(NOW + 45)
        self.assertEqual([c["question"] for c in self.cards()], ["Send the draft?"])
        self.assertEqual(len(self.calls), calls)

    def test_a_visit_belongs_to_the_words_that_were_clicked(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK t1: Send the draft?")
        watcher.poll(NOW + 5)
        self.app_cross(NOW + 6, "opened.json")
        watcher.poll(NOW + 10)
        self.assertEqual([c["opened"] for c in self.cards()], [True])
        say(self.db, "INKHOP ASK t1: Delete the draft?", at="2027-01-15T09:01:00.000Z")
        for step in (15, 20):
            if step > 15:
                watcher = self.watcher()
            watcher.poll(NOW + step)
            self.assertEqual([c["opened"] for c in self.cards()], [False])

    def test_records_of_an_older_version_go_to_the_words_listed_at_the_update(self):
        for file in ("dismissed.json", "opened.json"):
            with self.subTest(file=file):
                say(self.db, "INKHOP ASK %s: Old words?" % file[0])
                watcher = self.watcher()
                watcher.poll(NOW)
                key = next(c["key"] for c in self.cards() if c["question"] == "Old words?")
                alerts.write_private(os.path.join(self.state, file), {key: NOW + 1})    # no revision
                for step in (5, 10):
                    watcher.poll(NOW + step)
                    mine = [c for c in self.cards() if c["key"] == key]
                    self.assertEqual([c["opened"] for c in mine], [] if file == "dismissed.json" else [True])
                say(self.db, "INKHOP ASK %s: New words?" % file[0], at="2027-01-15T09:01:00.000Z")
                for step in (15, 20):
                    if step > 15:
                        watcher = self.watcher()
                    watcher.poll(NOW + step)
                    mine = [c for c in self.cards() if c["key"] == key]
                    self.assertEqual([(c["question"], c["opened"]) for c in mine], [("New words?", False)])
                say(self.db, "INKHOP DONE %s:" % file[0])
                say(self.db, "INKHOP DONE %s" % file[0])

    def test_clear_closes_the_cards_seen_before_the_update(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        for number in range(2, 5):
            channel(self.db, "channel-%d" % number, name="room %d" % number, leadAgentId=AGENT)
        for number in range(1, 5):
            post(self.db, "INKHOP ASK c%d: Channel %d?" % (number, number), channel_id="channel-%d" % number)
        say(self.db, "INKHOP ASK t1: Chat one?")
        say(self.db, "INKHOP ASK t2: Chat two?")
        post(self.db, "INKHOP COMPLETE job: Draft ready.")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        # What the installed version left behind: six questions clicked and still listed.
        asked = sorted(c["key"] for c in self.cards() if not c["completion"])
        alerts.write_private(watcher.opened_file, {key: NOW + 11 for key in asked})     # no revision yet
        watcher = self.watcher()                                # the update restarts the watcher
        watcher.poll(NOW + 15)
        self.assertEqual((len(asked), sum(c["opened"] for c in self.cards())), (6, 6))
        calls = len(self.calls)
        cleared = {c["mark"]: NOW + 16 for c in self.cards() if not c["completion"]}    # what "Clear" writes
        self.assertEqual(len(cleared), 6)
        alerts.write_private(os.path.join(self.state, "dismissed.json"), cleared)
        for later in (20, 25, 3 * 86400, 6 * 86400):
            watcher.poll(NOW + later)
            self.assertEqual(([c["completion"] for c in self.cards()], self.hidden_count()), ([True], 6))
            watcher = self.watcher()                            # and after each restart
        os.unlink(os.path.join(self.state, "dismissed.json"))   # the window drops marks after seven days
        watcher.poll(NOW + 6 * 86400 + 5)
        self.assertEqual([c["completion"] for c in self.cards()], [True])
        self.assertEqual((len(self.items()), len(self.calls)), (7, calls))   # nothing answered, no new call
        say(self.db, "INKHOP ASK t3: A new one?")
        watcher.poll(NOW + 6 * 86400 + 10)
        watcher.poll(NOW + 6 * 86400 + 15)
        self.assertEqual(sorted(c["question"] for c in self.cards() if not c["completion"]), ["A new one?"])
        self.show_again(NOW + 6 * 86400 + 16)                   # Undo
        watcher.poll(NOW + 6 * 86400 + 20)
        self.assertEqual((self.hidden_count(), len(self.calls)), (0, calls + 1))
        self.assertEqual(sum(c["opened"] for c in self.cards() if not c["completion"]), 6)

    def test_three_visits_clear_only_their_own_revisions(self):
        for number in range(3):
            say(self.db, f"INKHOP ASK q{number}: Question {number}?")
        watcher = self.watcher()
        watcher.poll(NOW)
        cards = self.cards()
        self.assertEqual(len(cards), 3)
        receipts = {}
        for step, card in enumerate(cards, 1):
            receipts[card["mark"]] = NOW + step
            alerts.write_private(watcher.opened_file, receipts)
            alerts.write_private(watcher.consumed_file, receipts)
            watcher = self.watcher()
            watcher.poll(NOW + step)
            self.assertEqual([c["mark"] for c in self.cards()], [c["mark"] for c in cards[step:]])
            self.assertEqual(self.hidden_count(), 0)
        self.assertEqual(len(self.items()), 3)
        self.show_again(NOW + 4)
        watcher.poll(NOW + 5)
        self.assertEqual(self.cards(), [])
        self.assertFalse(self.calls)

    def test_invalid_click_history_preserves_known_clicks_and_unrelated_cards_until_recovery(self):
        say(self.db, "INKHOP ASK first: First?")
        watcher = self.watcher()
        watcher.poll(NOW)
        first, = self.cards()
        receipt = {first["mark"]: NOW + 1}
        alerts.write_private(watcher.consumed_file, receipt)
        watcher.poll(NOW + 1)
        self.assertEqual(self.cards(), [])
        saved = json.loads(pathlib.Path(watcher.state_file).read_text())
        self.assertNotIn("consumed", saved)
        self.assertFalse(alerts.read_state(watcher.state_file)["opened"])
        watcher = self.watcher()
        watcher.poll(NOW + 2)
        path = pathlib.Path(watcher.consumed_file)
        damaged = '{"private-content": false}'
        path.write_text(damaged)
        say(self.db, "INKHOP ASK second: Second?")
        for step in (3, 4):
            watcher.poll(NOW + step)
        self.assertEqual([c["question"] for c in self.cards()], ["Second?"])
        self.assertFalse(self.calls)
        self.assertEqual(path.read_text(), damaged)
        self.assertIn(first["mark"], alerts.read_state(watcher.state_file)["consumed"])
        self.assertEqual(sum("consumed.json" in line for line in self.logs), 1)
        self.assertFalse(any("private-content" in line for line in self.logs))
        alerts.write_private(watcher.consumed_file, receipt)
        watcher.poll(NOW + 5)
        self.assertEqual([c["question"] for c in self.calls], ["Second?"])

    def test_click_after_refresh_cannot_stop_watcher_before_call(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK second: Second?")
        watcher.poll(NOW + 1)
        read = watcher._read
        def corrupt_during_read(*args):
            result = read(*args)
            pathlib.Path(watcher.consumed_file).write_text("{")
            return result
        with mock.patch.object(watcher, "_read", side_effect=corrupt_during_read):
            watcher.poll(NOW + 2)
        self.assertFalse(self.calls)
        self.assertEqual([c["question"] for c in self.cards()], ["Second?"])
        self.assertTrue(watcher.pending)
        self.assertFalse(watcher.attempting)

    def test_click_import_checks_aggregate_count_and_serialized_size_atomically(self):
        watcher = self.watcher()
        old = "old@0123456789abcdef"
        new = "new@0123456789abcdef"
        watcher.tables["opened"]["other"] = NOW
        watcher.tables["consumed"][old] = NOW
        alerts.write_private(watcher.consumed_file, {new: NOW})
        for limit, value in (("MAX_MARKS", 2), ("STATE_SPARE", alerts.STATE_BYTES)):
            with self.subTest(limit=limit), mock.patch.object(alerts, limit, value):
                self.assertFalse(watcher._read_clicks(NOW))
                self.assertEqual(watcher.tables["consumed"], {old: NOW})
                self.assertEqual(alerts.read_times(watcher.consumed_file), {new: NOW})
        self.assertTrue(watcher._read_clicks(NOW))
        self.assertEqual(watcher.tables["consumed"], {old: NOW, new: NOW})

    def test_manual_restore_keeps_other_consumed_revisions_away(self):
        for number in range(3):
            say(self.db, f"INKHOP ASK q{number}: Question {number}?")
        watcher = self.watcher()
        watcher.poll(NOW)
        first, second, manual = self.cards()
        alerts.write_private(watcher.consumed_file, {c["mark"]: NOW + 1 for c in (first, second)})
        alerts.write_private(watcher.dismissed_file, {manual["mark"]: NOW + 2})
        self.watcher().poll(NOW + 3)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))
        self.show_again(NOW + 4)
        self.watcher().poll(NOW + 5)
        self.assertEqual(([c["mark"] for c in self.cards()], self.hidden_count()), ([manual["mark"]], 0))
        self.assertFalse(self.calls)

    def test_new_words_after_consumption_are_visible_and_quiet(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK q: Old terms?")
        watcher.poll(NOW + 5)
        first, = self.cards()
        self.app_cross(NOW + 6, "consumed.json")
        watcher.poll(NOW + 10)
        self.assertEqual(self.cards(), [])
        say(self.db, "INKHOP ASK q: New terms?", at="2027-01-15T09:01:00.000Z")
        self.watcher().poll(NOW + 15)
        revised, = self.cards()
        self.assertEqual((revised["key"], revised["question"]), (first["key"], "New terms?"))
        self.assertNotEqual(revised["mark"], first["mark"])
        self.assertEqual((self.hidden_count(), self.calls), (0, []))

    def test_thread_proof_and_manual_undo_are_separate(self):
        branch = self.swift_part("if !thread.isEmpty || main {", "// tap reads the words again")
        self.assertIn("return leave(.channel", branch)
        self.assertIn("guard trip.card.threadUnique", branch)
        self.assertIn("choices(heading.threads), sidebarChoices(target.threads, header: heading.threads)", branch)
        self.assertIn("choices(latest.threads), sidebarChoices(currentEntry.threads, header: latest.threads)", branch)
        self.assertIn("if Date() < patience && quiet() { continue }", branch)
        self.assertIn("currentCard(trip.card) != nil", branch)
        self.assertNotIn("tap(", branch)
        self.assertIn("undoUntil = .distantPast", self.swift_part("func leave(_ card"))
        self.assertIn("undoUntil = .distantPast", self.swift_part("back.act = {"))
        self.assertNotIn("offerUndo()", self.swift_part("func putAway(_ card"))
        for manual in ("func dismiss(_ card", "func clearSeen()"):
            self.assertIn("offerUndo()", self.swift_part(manual))

    def test_the_hidden_questions_button_never_stays_alone(self):
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")   # no Swift compiler here
        away = swift.split("func offerUndo() {")[1].split("\n}\n")[0]
        self.assertIn("undoUntil = Date().addingTimeInterval(10)", away)
        self.assertIn("Timer(timeInterval: 10.1, repeats: false) { _ in endUndo() }", away)
        self.assertIn("RunLoop.main.add(end, forMode: .common)", away)
        ends = swift.split("func endUndo() {")[1].split("\n}\n")[0]
        self.assertIn("Date() >= undoUntil", ends)
        self.assertNotIn("pressedMouseButtons", ends)
        self.assertIn("let offer = fresh && Date() < undoUntil", swift)
        self.assertIn("let hiddenWords = offer ? last?.status.showHidden(", swift)

    def test_a_card_crossed_before_it_rang_comes_back_without_ringing(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: Not yet rung?")
        watcher.poll(NOW + 5)
        self.cross(self.cards()[0]["key"], NOW + 6)
        watcher.poll(NOW + 10)
        self.show_again(NOW + 11)
        watcher.poll(NOW + 15)
        watcher.poll(NOW + 20)
        self.assertEqual((len(self.cards()), self.calls), (1, []))

    def test_a_restored_card_can_be_closed_again(self):
        watcher, key = self.one_crossed_card()
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        self.cross(key, NOW + 21)
        watcher.poll(NOW + 25)
        watcher.poll(NOW + 30)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))

    def test_a_cross_after_the_click_wins(self):
        watcher, key = self.one_crossed_card()
        self.show_again(NOW + 16)
        self.cross(key, NOW + 17)                  # closed again before the watcher looked
        watcher.poll(NOW + 20)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))

    def rung_card(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        return watcher, self.cards()[0]["key"]

    def shown_and_hidden(self):
        return [c["key"] for c in self.cards()], self.hidden_count()

    def test_show_hidden_clicked_while_the_sources_are_read_is_not_lost(self):
        watcher, key = self.rung_card()
        source = watcher.sources[0]
        read = source.read

        def slow(*args, **kwargs):             # the card leaves and the button is clicked during the read
            self.cross(key, NOW + 11)
            self.show_again(NOW + 12)
            return read(*args, **kwargs)

        with mock.patch.object(source, "read", slow):
            watcher.poll(NOW + 15)
        watcher.poll(NOW + 20)
        watcher.poll(NOW + 25)
        self.assertEqual(self.shown_and_hidden(), ([key], 0))
        self.assertEqual(len(self.calls), 1)

    def test_show_hidden_waits_for_a_source_that_cannot_be_read(self):
        watcher, key = self.one_crossed_card()
        source = watcher.sources[0]
        path, source.path = source.path, os.path.join(self.folder, "missing.db")
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        watcher.poll(NOW + 25)
        watcher = self.watcher()                               # also over a restart
        watcher.poll(NOW + 30)
        self.assertEqual(watcher.sources[0].path, path)
        watcher.poll(NOW + 35)
        self.assertEqual(self.shown_and_hidden(), ([key], 0))
        self.assertEqual(os.listdir(self.state).count("restore.pending.json"), 0)

    def test_a_cross_made_while_show_hidden_waits_is_kept(self):
        watcher, key = self.one_crossed_card()
        source = watcher.sources[0]
        path, source.path = source.path, os.path.join(self.folder, "missing.db")
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        self.cross(key, NOW + 21)
        source.path = path
        watcher.poll(NOW + 25)
        watcher.poll(NOW + 30)
        self.assertEqual(self.shown_and_hidden(), ([], 1))

    def test_show_hidden_stays_until_the_result_is_saved(self):
        watcher, key = self.one_crossed_card()
        self.show_again(NOW + 16)
        write = alerts.write_private

        def full(path, value):
            if path == watcher.state_file:
                raise OSError("disk full")
            write(path, value)

        with mock.patch.object(alerts, "write_private", full), self.assertRaises(OSError):
            watcher.poll(NOW + 20)
        again = self.watcher()
        again.poll(NOW + 25)
        again.poll(NOW + 30)
        self.assertEqual(self.shown_and_hidden(), ([key], 0))

    def type_skip(self, at):
        running = alerts.lock(self.state)
        self.addCleanup(running.close)
        with mock.patch.object(alerts.time, "time", return_value=at), \
                mock.patch.object(alerts, "DEFAULT_STATE", self.state), mock.patch("builtins.print"):
            self.assertEqual(alerts.skip(self.state), 0)
        running.close()

    def test_skip_does_not_cancel_show_hidden_for_a_card_that_was_not_on_screen(self):
        watcher, key = self.one_crossed_card()
        self.show_again(NOW + 16)
        self.type_skip(NOW + 17)
        for later in (20, 25, 30):
            watcher.poll(NOW + later)
            self.assertEqual(self.shown_and_hidden(), ([key], 0))
        self.assertNotIn("restore.pending.json", os.listdir(self.state))

    def test_skip_closes_only_the_cards_on_screen_not_a_newer_question(self):
        for clicked in (False, True):
            with self.subTest(show_hidden=clicked):
                self.setUp()
                watcher, first = self.one_crossed_card() if clicked else self.rung_card()
                if clicked:
                    self.show_again(NOW + 16)
                self.type_skip(NOW + 17)
                say(self.db, "INKHOP ASK b: Arrived before the next poll?")
                watcher.poll(NOW + 20)
                watcher.poll(NOW + 25)
                questions = [card["question"] for card in self.cards()]
                self.assertIn("Arrived before the next poll?", questions)
                self.assertIn("First?", questions)

    def test_skip_then_show_hidden_before_the_next_poll_brings_the_card_back(self):
        watcher, key = self.rung_card()
        self.type_skip(NOW + 11)
        self.show_again(NOW + 12)
        for later in (15, 20, 25):
            watcher.poll(NOW + later)
            self.assertEqual(self.shown_and_hidden(), ([key], 0))
        self.assertEqual(len(self.calls), 1)

    def test_the_order_holds_for_a_click_and_a_cross_made_during_the_read(self):
        for click, skip, expected in ((11, 12, 0), (12, 11, 1)):
            with self.subTest(click=click, skip=skip):
                self.setUp()                     # a new folder, database and state
                watcher, key = self.rung_card()
                source = watcher.sources[0]
                read = source.read

                def slow(*args, **kwargs):
                    self.show_again(NOW + click)
                    self.cross(key, NOW + skip)
                    return read(*args, **kwargs)

                with mock.patch.object(source, "read", slow):
                    watcher.poll(NOW + 15)
                for later in (20, 25, 30):
                    watcher.poll(NOW + later)
                self.assertEqual(self.shown_and_hidden(), ([key] * expected, 1 - expected))

    def two_questions_and_a_job(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: Visible?")
        say(self.db, "INKHOP ASK b: Folded?")
        say(self.db, "INKHOP COMPLETE job-1: Draft ready.")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        return watcher

    def test_skip_leaves_a_visible_and_a_folded_question(self):
        watcher = self.two_questions_and_a_job()
        folded, = [c for c in self.cards() if c["question"] == "Folded?"]
        alerts.write_private(watcher.opened_file, {folded["mark"]: NOW + 11})    # "Seen, still open"
        watcher.poll(NOW + 15)
        before = {c["question"]: c["opened"] for c in self.cards() if not c["completion"]}
        self.assertEqual(before, {"Visible?": False, "Folded?": True})
        self.type_skip(NOW + 16)
        watcher.poll(NOW + 20)
        watcher.poll(NOW + 25)
        self.assertEqual({c["question"]: c["opened"] for c in self.cards()}, before)
        self.assertEqual(self.hidden_count(), 0)

    def test_the_typed_skip_crosses_only_the_finished_jobs(self):
        watcher = self.two_questions_and_a_job()
        job, = [c for c in self.cards() if c["completion"]]
        self.type_skip(NOW + 11)
        self.assertEqual(alerts.read_times(watcher.dismissed_file), {job["mark"]: NOW + 11})

    def test_a_skip_with_an_unreadable_list_changes_nothing(self):
        watcher, key = self.rung_card()
        with open(watcher.cards_file, "w") as handle:
            handle.write("{")
        running = alerts.lock(self.state)
        self.addCleanup(running.close)
        self.assertEqual(typed(self.state, "skip")[0], 1)
        self.assertFalse(os.path.exists(watcher.dismissed_file))

    def test_show_hidden_is_dropped_after_seven_days_and_the_old_cross_lapses(self):
        watcher, key = self.one_crossed_card()
        source = watcher.sources[0]
        path, source.path = source.path, os.path.join(self.folder, "missing.db")
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        self.assertIn("restore.pending.json", os.listdir(self.state))
        watcher.poll(NOW + 16 + alerts.KEEP)
        self.assertNotIn("restore.pending.json", os.listdir(self.state))
        self.assertNotIn(key, alerts.by_key(watcher.dismissed))

    def test_the_readme_says_what_the_seven_days_do(self):
        text = pathlib.Path(ADDON).with_name("README.md").read_text(encoding="utf-8")
        self.assertIn("After seven days it drops the request, also when a list was never read again", text)

    def test_a_channel_leaves_only_for_a_server_that_cannot_be_mistaken(self):
        # No Swift compiler here: the rule is pinned as it is written. Behaviour still needs a Mac.
        rule = self.swift_part("func toldApart(")
        self.assertIn("guard showsServer(card, places), let pressed = places.rail.first else { return false }", rule)
        self.assertNotIn("places.menus", rule)           # a menu button names one server only
        self.assertIn("if card.own { return pressed.contains(here) "
                      "&& places.servers.filter { $0.contains(here) }.count == 1 }", rule)
        self.assertIn('return !places.folded && places.servers.filter '
                      '{ $0 == start || $0.hasPrefix(start + ", ") }.count == 1', rule)
        seen = self.swift_part("func survey(")
        self.assertLess(seen.index("found.servers.append(name)"), seen.index("if isOn(element)"))
        self.assertIn('style.contains("server-rail-folder")', seen)
        self.assertIn("found.folded = true", seen)
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")
        self.assertEqual(swift.count("leave(.there"), 1)
        arrival = self.swift_part("if !thread.isEmpty || main {", "// tap reads the words again")
        guard = arrival.index("guard toldApart(trip.card, survey(here, stop)) else {")
        self.assertLess(guard, arrival.index("return leave(.sameName"))
        self.assertLess(arrival.index("return leave(.sameName"), arrival.index("return leave(.there"))
        kept = swift.split("case .sameName:")[1].split("case .changed:")[0]
        self.assertIn("giveUp(now", kept)
        self.assertNotIn("arrive", kept)

    def test_a_skip_typed_while_show_hidden_waits_leaves_its_question_card(self):
        watcher, key = self.rung_card()
        source = watcher.sources[0]
        path, source.path = source.path, os.path.join(self.folder, "missing.db")
        self.show_again(NOW + 16)
        watcher.poll(NOW + 20)
        self.type_skip(NOW + 22)                      # the card is still on screen, marked "not refreshed"
        watcher.poll(NOW + 25)
        source.path = path
        watcher.poll(NOW + 30)
        watcher.poll(NOW + 35)
        self.assertEqual(self.shown_and_hidden(), ([key], 0))

    def test_a_server_button_that_cannot_be_read_or_named_keeps_the_card(self):
        # No Swift compiler here: pinned as written. Behaviour still needs a Mac.
        seen = self.swift_part("func survey(")
        self.assertIn('let style = answer(element, "AXDOMClassList", &unread) as? [String] ?? []', seen)
        self.assertNotIn("styles(element)", seen)
        self.assertIn("if name.isEmpty { unread = true }", seen)
        stray = seen.split("let role = part.role")[1].split('if role == "AXButton"')[0]
        self.assertIn('if rail && ["AXButton", "AXPopUpButton", "AXMenuButton", "AXCheckBox", '
                      '"AXRadioButton", "AXLink"]', stray)
        self.assertIn("unread = true", stray)
        self.assertIn("&& !stop() && !unread", seen)

    def test_an_unchecked_server_is_not_reported_as_opened(self):
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")
        words = swift.split("case .sameName:")[1].split("case .changed:")[0]
        self.assertIn('"Could not check which server this is, so the card stays.', words)
        self.assertNotIn("Opened", words)

    def test_the_menu_bar_keeps_show_hidden_after_the_panel_is_gone(self):
        refresh = self.swift_part("func refresh() {")
        offer = refresh.index("offerInMenuBar(fresh && !recovery.isEmpty")
        self.assertLess(offer, refresh.index("guard let here = spot()"))
        self.assertLess(offer, refresh.index("if next == look { return }"))
        self.assertIn("back.act()", self.swift_part("final class Restorer", "\n}\n"))
        item = self.swift_part("func offerInMenuBar(")
        self.assertIn("NSStatusBar.system.statusItem", item)
        self.assertNotIn("undoUntil", item)

    def test_a_channel_is_reached_only_with_one_chosen_row(self):
        alone = self.swift_part("func selectedEntry() -> Entry? {", "\n        }\n")
        for part in ("controls(", "again.whole", "$0.unread", "on.count == 1",
                     "CFEqual(again.list[on[0]].element, target.row.element)"):
            self.assertIn(part, alone)
        choose = self.swift_part("if !thread.isEmpty || main {", "// tap reads the words again")
        self.assertLess(choose.index("let currentEntry = selectedEntry()"), choose.index("leave(.there"))

    def test_a_server_whose_name_only_begins_alike_is_not_proven(self):
        proof = self.swift_part("func showsServer(")
        self.assertNotIn('label.hasPrefix(start + ", ") }', proof)     # "Work, West" is not "Work"
        self.assertIn('label == start && !name.contains(",")', proof)
        self.assertIn("drawnName == name", proof)
        self.assertNotIn('pressed.contains(" server, on this computer")', proof)
        self.assertIn('styles($0).contains("sidebar-server-name-label")', self.swift_part("func survey("))

    def test_a_damaged_request_changes_nothing(self):
        watcher, _ = self.one_crossed_card()
        with open(os.path.join(self.state, "restore.json"), "w") as handle:
            handle.write("{")
        watcher.poll(NOW + 20)
        self.assertEqual((self.cards(), self.hidden_count()), ([], 1))
        self.assertFalse(os.path.exists(os.path.join(self.state, "restore.json")))

    def test_read_error_keeps_cards_and_logs_once(self):
        say(self.db, "INKHOP ASK a: Kept?")
        source = alerts.DatabaseSource(self.path)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        source.path = os.path.join(self.folder, "missing.db")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        self.assertEqual(len(self.cards()), 1)
        self.assertEqual(len(self.logs), 1)


class Feed(Case):
    entry = {"where": "#launch", "place": "c1", "question": "May I?", "needs": "approval", "number": 1,
             "at": AT, "link": "openbot://chat/local/agent-1", "channelName": "launch"}

    def test_same_words_new_number_after_dismissal_and_reconnect(self):
        source = alerts.FeedSource(self.feed([]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        self.feed([self.entry, self.entry])
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        first, = self.cards()
        alerts.write_private(watcher.dismissed_file, {first["key"]: NOW + 2})
        second = dict(self.entry, number=2)
        self.feed([self.entry, second])
        watcher.poll(NOW + 3)
        self.feed([], updated="2027-01-15T08:00:00Z")
        watcher.poll(NOW + 4)
        self.assertIn("not refreshed", self.cards()[0]["title"])
        self.feed([dict(self.entry, question="Correction?"), second, second])
        watcher.poll(NOW + 5)
        self.assertEqual(len(self.calls), 1)
        watcher.poll(NOW + 6)
        watcher.poll(NOW + 7)
        self.assertEqual([i["question"] for i in self.calls], ["May I?"] * 2)
        self.assertNotEqual(self.calls[0]["key"], self.calls[1]["key"])
        again = self.watcher(source)
        again.poll(NOW + 8)
        again.poll(NOW + 9)
        # The crossed question was reworded under its number: its card shows the new words, without a call.
        self.assertEqual([i["question"] for i in self.cards()], ["Correction?", "May I?"])
        self.assertEqual(len(self.calls), 2)

    def test_last_valid_correction_controls_card_and_speech(self):
        source = alerts.FeedSource(self.feed([]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        corrected = dict(self.entry, number="1", question="Revised?", at=None)
        self.feed([self.entry, corrected, dict(corrected, question=[])])
        self.assertEqual(len(source.read(NOW)), 1)
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        self.assertEqual([c["question"] for c in self.cards()], ["Revised?"])
        self.feed([self.entry])
        watcher.poll(NOW + 3)
        watcher.poll(NOW + 4)
        self.assertEqual([i["question"] for i in self.calls], ["Revised?"])
        self.assertEqual(self.cards()[0]["question"], "May I?")

    def test_old_state_and_swift_dismissals_transfer_once(self):
        plain = dict(self.entry, number=None)
        source = alerts.FeedSource(self.feed([self.entry, plain]))
        watcher = self.watcher(source)
        old = "feed:c1::q" + alerts.digest("May I?")
        alerts.write_private(watcher.state_file, {"called": {}, "dismissed": {"feed:c1::#1": NOW}})
        alerts.write_private(watcher.dismissed_file, {old: NOW})
        self.watcher(source).poll(NOW)
        self.assertEqual(self.cards(), [])
        again = self.watcher(source)
        again.poll(NOW + 1)
        self.feed([dict(self.entry, question="Correction?"), plain, dict(plain, at="2027-01-15T09:30:00Z")])
        again.poll(NOW + 2)
        again.poll(NOW + 3)
        self.assertEqual([i["question"] for i in self.calls], ["May I?"])
        # "Correction?" is crossed number 1 with other words: its card is back, and it did not ring.
        self.assertEqual([i["question"] for i in self.cards()], ["Correction?", "May I?"])

    def test_legacy_called_record_after_empty_baseline(self):
        source = alerts.FeedSource(self.feed([]))
        watcher = self.watcher(source)
        alerts.write_private(watcher.state_file, {"called": {"feed:c1::#1": NOW}, "dismissed": {}})
        again = self.watcher(source)
        again.poll(NOW)
        self.feed([self.entry, dict(self.entry, number=2)])
        for step in range(1, 5):
            again.poll(NOW + step)
        self.assertEqual([i["key"] for i in self.calls], [self.cards()[1]["key"]])

    def test_no_truncation_or_delimiter_collisions_and_invalid_ids(self):
        entries = [dict(self.entry, place="room:x", by="y"), dict(self.entry, place="room", by="x:y"),
                   dict(self.entry, number="x" * 40 + "a"), dict(self.entry, number="x" * 40 + "b")]
        invalid = [dict(self.entry, number=n) for n in (False, True, 1.5, {}, [], "1\n2")]
        invalid += [dict(self.entry, by=[]), dict(self.entry, place=3)]
        items = alerts.FeedSource(self.feed(entries + invalid)).read(NOW)
        self.assertEqual(len({i["key"] for i in items}), 4)

    def test_stale_and_malformed_start_nothing(self):
        path = self.feed([self.entry], updated="2027-01-15T08:00:00Z")
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        watcher.poll(NOW + 5)
        self.assertEqual((self.calls, self.cards()), ([], []))
        for bad in ("", "[]", "{", '{"updated": 1, "items": []}', '{"updated": "2027-01-15T09:59:00Z", "items": {}}',
                    '{"updated": "2027-01-16T10:00:00Z", "items": []}'):
            with open(path, "w") as handle:
                handle.write(bad)
            with self.assertRaises(alerts.SourceError, msg=bad):
                alerts.FeedSource(path).read(NOW)

    def test_new_feed_item_calls_once_even_if_its_time_changes(self):
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        for step in range(1, 4):
            self.feed([dict(self.entry, at="2027-01-15T09:0%d:00Z" % step)])
            watcher.poll(NOW + step * 5)
        self.assertEqual(len(self.calls), 1)
        self.feed([])
        watcher.poll(NOW + 30)
        self.assertEqual(self.cards(), [])

    def test_numbered_item_keeps_its_identity(self):
        def read(**changes):
            return alerts.FeedSource(self.feed([dict(self.entry, **changes)])).read(NOW)[0]["key"]
        self.assertEqual(read(), read(question="Other words?"))
        self.assertNotEqual(read(by="Writer"), read(by="Editor"))
        self.assertNotEqual(read(), read(number=2))

    def test_switch_link_only_when_valid_and_for_a_channel(self):
        lead, switch = self.entry["link"], "openbot://chat/local/agent-2"

        def link(**changes):
            return alerts.FeedSource(self.feed([dict(self.entry, **changes)])).read(NOW)[0]["link"]
        self.assertEqual(link(switchLink=switch), switch)
        self.assertEqual(link(switchLink="https://example.invalid"), lead)
        self.assertEqual(link(switchLink=switch, channelName=""), lead)

    def test_unsafe_links_and_fields_are_dropped(self):
        for link in ("https://example.invalid", "file:///etc/passwd", "openbot://settings/x",
                     "openbot://chat/local/agent-1?thread=a&run=1", "openbot://chat/local/../x",
                     "openbot://chat/local/agent-1\nfile:///x", 7):
            path = self.feed([dict(self.entry, link=link, icon="../../x", sound="/tmp/x.aiff")])
            found = alerts.FeedSource(path).read(NOW)[0]
            self.assertEqual(found["link"], "", link)
            self.assertNotIn("sound", found)
            self.assertNotIn("icon", found)

    def test_bad_items_are_skipped(self):
        path = self.feed([None, {"where": "#x"}, self.entry])
        self.assertEqual(len(alerts.FeedSource(path).read(NOW)), 1)


class TaskAgentCard(Case):
    entry = {"where": "#Task 6", "place": "c6", "question": "May I create the agent 6_Pin Tester?", "needs": "approval",
             "number": 1, "at": AT, "link": "openbot://chat/local/agent-1", "channelName": "Task 6", "by": "Captain",
             "yes": "it tests the pins, only in this channel, on the Claude model, no extra cost"}
    head = "Channel: Task 6\nAsked by: Captain\n"

    def shown(self, *entries):
        self.watcher(alerts.FeedSource(self.feed(list(entries)))).poll(NOW)
        return self.cards()

    def test_the_facts_are_the_lists_own_words_and_the_underscore_stays(self):
        card, = self.shown(self.entry)
        self.assertEqual(card["agentName"], "6_Pin Tester")
        self.assertEqual(card["agentFacts"], self.head + "Yes means: " + self.entry["yes"])
        self.assertEqual(card["question"], "May I create the agent 6_Pin Tester?")

    def test_two_open_questions_keep_their_own_facts_and_another_question_has_none(self):
        second = dict(self.entry, number=2, question="May I create the agent WEB_Speed Tester?", channelName="Website",
                      place="c7", by="Vice", yes="times the pages, Gemini, free")
        other = dict(self.entry, number=3, question="May I publish 6_Pin Tester?")
        cards = self.shown(self.entry, second, other)
        facts = {c.get("agentName"): c.get("agentFacts") for c in cards}
        self.assertEqual(len(cards), 3)
        self.assertEqual(set(facts), {"6_Pin Tester", "WEB_Speed Tester", None})
        self.assertEqual(facts["6_Pin Tester"], self.head + "Yes means: " + self.entry["yes"])
        self.assertEqual(facts["WEB_Speed Tester"],
                         "Channel: Website\nAsked by: Vice\nYes means: times the pages, Gemini, free")
        plain, = [c for c in cards if "agentName" not in c]
        self.assertNotIn("agentFacts", plain)

    def test_the_facts_card_has_its_picture_like_every_other(self):
        other = dict(self.entry, number=2, question="May I publish it?")
        cards = self.shown(self.entry, other)
        self.assertEqual(["agentFacts" in c for c in cards].count(True), 1)
        for card in cards:
            self.assertRegex(card["art"], r"\Ag-[0-9a-f]{20}\Z")
        self.assertEqual(len({c["art"] for c in cards}), 2)

    def test_changed_facts_show_a_crossed_card_again_and_approve_nothing(self):
        free = dict(self.entry, yes="on the Claude model, no extra cost")
        paid = dict(self.entry, yes="on the Claude model, 20 dollars a month")
        watcher = self.watcher(alerts.FeedSource(self.feed([free])))
        watcher.poll(NOW)
        card, = self.cards()
        alerts.write_private(watcher.dismissed_file, {card["mark"]: NOW + 1})    # what the old click saves
        self.feed([paid], updated="2027-01-15T09:59:30Z")
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        again, = self.cards()
        self.assertEqual((again["key"], again["question"]), (card["key"], card["question"]))
        self.assertIn("20 dollars a month", again["agentFacts"])
        self.assertNotEqual(again["mark"], card["mark"])

    def upgraded(self, polled):
        """What 3.0-r2 leaves behind after a cross: the bare key, and the call it had made."""
        free = dict(self.entry, yes="on the Claude model, no extra cost")
        key, = [c["key"] for c in self.shown(free)]
        os.unlink(os.path.join(self.state, "state.json"))
        old = {"called": {key: NOW}, "dismissed": {key: NOW + 1} if polled else {}}
        alerts.write_private(os.path.join(self.state, "state.json"), old)
        alerts.write_private(os.path.join(self.state, "dismissed.json"), {key: NOW + 1})
        return key

    def test_an_old_cross_does_not_hide_newer_terms_after_the_upgrade(self):
        paid = dict(self.entry, yes="on the Claude model, 20 dollars a month")
        for polled in (True, False):                 # r2 had taken the cross into its state, or not yet
            with self.subTest(polled=polled):
                self.setUp()                     # a new folder, database and state
                key = self.upgraded(polled)
                watcher = self.watcher(alerts.FeedSource(self.feed([paid], updated="2027-01-15T09:59:30Z")))
                for later in (5, 10, 15):
                    watcher.poll(NOW + later)
                    card, = self.cards()
                    self.assertIn("20 dollars a month", card["agentFacts"])
                self.assertEqual(self.calls, [])     # quietly
                self.assertNotIn(key, watcher.dismissed)

    def test_the_old_cross_is_retired_once_and_a_new_one_holds(self):
        key = self.upgraded(True)
        source = alerts.FeedSource(self.feed([self.entry], updated="2027-01-15T09:59:30Z"))
        watcher = self.watcher(source)
        watcher.poll(NOW + 5)
        card, = self.cards()                          # also with unchanged terms: nobody can tell
        alerts.write_private(watcher.dismissed_file, {key: NOW + 1, card["mark"]: NOW + 6})
        watcher.poll(NOW + 10)
        self.watcher(source).poll(NOW + 15)           # and after a restart
        self.assertEqual(self.cards(), [])

    def test_skip_does_not_close_terms_that_were_not_on_screen(self):
        free = dict(self.entry, yes="on the Claude model, no extra cost")
        paid = dict(self.entry, yes="on the Claude model, 20 dollars a month")
        for clicked in (False, True):                 # also after "Show hidden questions" on the free card
            with self.subTest(show_hidden=clicked):
                self.setUp()
                source = alerts.FeedSource(self.feed([free], updated="2027-01-15T09:59:00Z"))
                watcher = self.watcher(source)
                watcher.poll(NOW)
                if clicked:
                    card, = self.cards()
                    alerts.write_private(watcher.dismissed_file, {card["mark"]: NOW + 1})
                    watcher.poll(NOW + 5)
                    alerts.write_private(os.path.join(self.state, "restore.json"), {"all": NOW + 6})
                running = alerts.lock(self.state)
                self.addCleanup(running.close)
                with mock.patch.object(alerts.time, "time", return_value=NOW + 7), mock.patch("builtins.print"):
                    self.assertEqual(alerts.skip(self.state), 0)
                running.close()
                self.feed([paid], updated="2027-01-15T10:00:08Z")
                for later in (10, 15, 20):
                    watcher.poll(NOW + later)
                    card, = self.cards()
                    self.assertIn("20 dollars a month", card["agentFacts"])

    def test_skip_keeps_a_new_cost_that_is_saved_but_not_yet_drawn(self):
        free = dict(self.entry, yes="on the Claude model, no extra cost")
        paid = dict(self.entry, yes="on the Claude model, 20 dollars a month")
        source = alerts.FeedSource(self.feed([free], updated="2027-01-15T09:59:00Z"))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        self.feed([paid], updated="2027-01-15T10:00:04Z")
        watcher.poll(NOW + 5)                         # written; the window redraws up to 2 s later
        card, = self.cards()
        self.assertIn("20 dollars a month", card["agentFacts"])
        running = alerts.lock(self.state)
        self.addCleanup(running.close)
        with mock.patch.object(alerts.time, "time", return_value=NOW + 6), mock.patch("builtins.print"):
            self.assertEqual(alerts.skip(self.state), 0)
        running.close()
        watcher.poll(NOW + 10)
        card, = self.cards()
        self.assertIn("20 dollars a month", card["agentFacts"])

    def test_a_click_is_for_the_facts_that_were_shown(self):
        swift = pathlib.Path(ADDON).with_name("cards.swift").read_text(encoding="utf-8")
        same = swift.split("func sameRoute(")[1].split("\n}\n")[0]
        self.assertIn("one.agentName == other.agentName", same)
        self.assertIn("one.agentFacts == other.agentFacts", same)

    def test_missing_facts_are_called_missing(self):
        bare = {k: v for k, v in self.entry.items() if k not in ("yes", "by", "channelName")}
        card, = self.shown(bare)
        self.assertEqual(card["agentFacts"], "Channel: missing\nAsked by: missing\nPurpose, model, cost: missing")

    def test_a_line_without_model_and_cost_says_so(self):
        card, = self.shown(dict(self.entry, yes="it tests the pins, only in this channel"))
        self.assertEqual(card["agentFacts"], self.head + "Yes means: it tests the pins, only in this channel\n"
                         "Model: not seen in that line\nCost: not seen in that line")

    def test_a_line_cut_at_300_is_shown_as_cut(self):
        line = ("it tests the pins on Claude, " + "x" * 300)[:300]
        card, = self.shown(dict(self.entry, yes=line))
        self.assertEqual(card["agentFacts"], self.head + "Yes means: " + line + "\u2026\n"
                         "Cut at 300 characters. Read the rest in the channel.\nCost: not seen before the cut")
        card, = self.shown(dict(self.entry, yes=line[:299]))
        self.assertNotIn("Cut at", card["agentFacts"])

    def test_punctuation_in_a_word_of_the_name_is_not_an_agent_question(self):
        for number, name in enumerate(("6_Pin, Tester", "6_Pin Tester!", "6_Pin Tester.", "6_Pin (old) Tester"), 2):
            card, = self.shown(dict(self.entry, number=number, question="May I create the agent %s?" % name))
            self.assertNotIn("agentName", card, name)
        for number, name in enumerate(("6_Pin Tester", "WEB_Speed Tester"), 10):
            card, = self.shown(dict(self.entry, number=number, question="May I create the agent %s?" % name))
            self.assertEqual(card["agentName"], name)

    def test_a_price_list_is_not_a_cost(self):
        for number, line in enumerate(("it reads the price list on Claude", "it checks who paid, on Claude"), 2):
            card, = self.shown(dict(self.entry, number=number, yes=line))
            self.assertTrue(card["agentFacts"].endswith("\nCost: not seen in that line"), line)
        for number, line in enumerate(("on Claude, no extra cost", "on Claude, costs about 2 USD", "Gemini, free",
                                       "on Claude, within the Claude plan limit"), 10):
            card, = self.shown(dict(self.entry, number=number, yes=line))
            self.assertNotIn("Cost: not seen", card["agentFacts"], line)

    def test_a_channel_name_with_quotes_shows_plainly_and_the_click_keeps_its_name(self):
        card, = self.shown(dict(self.entry, channelName='Task "Ink"'))
        self.assertTrue(card["agentFacts"].startswith('Channel: Task "Ink"\n'), card["agentFacts"])
        self.assertEqual(card["channel"], alerts.route_name('Task "Ink"'))

    def test_only_the_fixed_shape_gets_the_facts(self):
        for number, question in enumerate((
                "May I create the agent Pin Tester?", "May I create the agent 6_Pin?",
                "May I create the agent 6_Pin Tester and one more?", "May I create the agent 6_Pin Tester now",
                "May I create the agents 6_Pin Tester?", "May I create the agent 6_Pin Tester? And 6_Two Three?",
                "May I create the agent 6_Pin Tester or 6_Ink?"), 2):
            card, = self.shown(dict(self.entry, number=number, question=question))
            self.assertNotIn("agentName", card, question)
            self.assertNotIn("agentFacts", card, question)


class InlineExecutor:
    """Run synchronously, with no background work left to outlive a patch."""

    def __init__(self, max_workers):
        self.closed = False

    def submit(self, fn, *args):
        from concurrent.futures import Future
        if self.closed:
            raise RuntimeError("executor closed")
        future = Future()
        try:
            future.set_result(fn(*args))
        except Exception as error:
            future.set_exception(error)
        return future

    def shutdown(self, **kwargs):
        self.closed = True


def isolate_outputs(test):
    # Install before constructing any caller, audio slot or card launcher.
    # Cleanups unwind in reverse order, even after an assertion or setup error.
    for name, fake in (("subprocess", mock.Mock()), ("play", mock.Mock()),
                       ("ThreadPoolExecutor", InlineExecutor)):
        if name == "subprocess":       # the real names that an except clause and a call need
            fake.SubprocessError, fake.DEVNULL = subprocess.SubprocessError, subprocess.DEVNULL
        patch = mock.patch.object(alerts, name, fake)
        patch.start()
        test.addCleanup(patch.stop)


class DismissalOrigin(Case):
    def setUp(self):
        isolate_outputs(self)
        super().setUp()
        channel(self.db, "late", name="late")
        channel(self.db, "actual", name="actual")
        self.db.execute("insert into projection_threads values (?,?,?)", ("internal-2", OTHER, "internal"))
        self.db.commit()
        self.public = alerts.local_key("native", ("channel", "late", OTHER), "turn-1", "n1")
        self.internal = alerts.local_key("native", ("thread", "internal-2"), "turn-1", "n1")

    def bind(self, channel_id):
        self.db.execute("insert into projection_channel_contexts values (?,?,?)", (channel_id, OTHER, "internal-2"))
        self.db.commit()

    def assert_hidden(self, watcher, origin):
        self.assertEqual(self.cards(), [])
        self.assertEqual(watcher.card_status["localHiddenCount"], 1)
        self.assertEqual(set(alerts.by_key(alerts.read_state(watcher.state_file)["dismissed"])), {origin})
        self.assertFalse(watcher.pending)
        self.assertFalse(self.calls)

    def assert_split(self, watcher, origin, survivor):
        row, = self.cards()
        self.assertEqual((row["key"], row["question"], row["link"]), (survivor, alerts.GENERIC_PROMPT, ""))
        self.assertEqual(watcher.card_status["localHiddenCount"], 1)
        self.assertEqual(set(alerts.by_key(watcher.dismissed)), {origin})
        self.assertFalse(watcher.pending)
        self.assertFalse(self.calls)
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_channel_cross_does_not_follow_mistaken_pair_after_split_or_restart(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, agent=OTHER, channel_id="late", message=card(1))
        prompt(self.db, 1, thread="internal-2", question="Different request?")
        watcher.poll(NOW + 1)
        row, = self.cards()
        self.assertEqual(row["key"], self.public)
        self.assertIn(self.public + "|" + self.internal, watcher.tables["pairs"])
        alerts.write_private(watcher.dismissed_file, {row["key"]: NOW + 1})
        watcher.poll(NOW + 2)
        self.assert_hidden(watcher, self.public)
        self.bind("actual")
        for step in (3, 4):
            watcher.poll(NOW + step)
            self.assert_split(watcher, self.public, self.internal)
        # Verify the durable mark alone, without reimporting the UI cross.
        alerts.write_private(watcher.dismissed_file, {})
        again = self.watcher()
        for step in (5, 6):
            again.poll(NOW + step)
            self.assert_split(again, self.public, self.internal)

    def test_thread_cross_hides_true_pair_even_when_only_channel_copy_remains(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        prompt(self.db, 1, thread="internal-2")
        watcher.poll(NOW + 1)
        self.assertEqual(self.cards()[0]["key"], self.internal)
        alerts.write_private(watcher.dismissed_file, {self.internal: NOW + 1})
        post(self.db, agent=OTHER, channel_id="late", message=card(1))
        watcher.poll(NOW + 2)
        self.assert_hidden(watcher, self.internal)
        self.bind("late")
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.commit()
        alerts.write_private(watcher.dismissed_file, {})
        again = self.watcher()
        for step in (3, 4):
            again.poll(NOW + step)
            self.assert_hidden(again, self.internal)
            self.assertEqual([again.dismissed[m] for m in alerts.by_key(again.dismissed)[self.internal]], [NOW + step])

    def test_legacy_thread_cross_keeps_its_origin_when_imported_while_paired(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, agent=OTHER, channel_id="late", message=card(1))
        prompt(self.db, 1, thread="internal-2", secret=True)
        alerts.write_private(watcher.dismissed_file, {"prompt:internal-2:turn-1:n1": NOW})
        watcher.poll(NOW + 1)
        self.assert_hidden(watcher, self.internal)
        self.bind("actual")
        again = self.watcher()
        again.poll(NOW + 2)
        again.poll(NOW + 3)
        self.assert_split(again, self.internal, self.public)

    def test_saved_thread_cross_blocks_pair_first_matched_before_chime(self):
        caller = alerts.Caller(log=self.logs.append)
        present = caller.present
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, caller,
                                 self.logs.append, audio=audio)
        watcher.poll(NOW)
        prompt(self.db, 1, thread="internal-2")
        watcher.poll(NOW + 1)
        alerts.write_private(watcher.dismissed_file, {self.internal: NOW + 1})
        watcher.poll(NOW + 2)
        self.assert_hidden(watcher, self.internal)
        alerts.write_private(watcher.dismissed_file, {})
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        post(self.db, agent=OTHER, channel_id="late", message=card(1))

        def reappear(*args):
            prompt(self.db, 1, thread="internal-2")
            return present(*args)

        with mock.patch.object(alerts.time, "time", return_value=NOW + 5), \
                mock.patch.object(caller, "prepare", return_value=1) as prepare, \
                mock.patch.object(caller, "present", side_effect=reappear) as attempt:
            for step in (3, 4, 5):
                watcher.poll(NOW + step)
            prepare.assert_called_once()
            attempt.assert_called_once()
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            watcher.poll(NOW + 6)
            self.assert_hidden(watcher, self.internal)
        watcher.shutdown()
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)


class PrivateProjections(Case):
    hidden = "synthetic restricted wording"

    def setUp(self):
        isolate_outputs(self)
        super().setUp()

    def event(self, request, kind="prompt.requested", thread=MAIN, column="turn-1", **fields):
        payload = dict({"turnId": column, "requestId": request}, **fields)
        self.db.execute("insert into projection_thread_activities values (?,?,?,?,?,?)",
                        (thread, column, kind, json.dumps(payload), AT, 1))
        self.db.commit()

    def assert_private(self, watcher):
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW + 10), \
                mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(mock.Mock(no_db=False, db=self.path, feed=None)), 0)
        self.assertIn(alerts.GENERIC_PROMPT, str(output.call_args_list))
        for value in (output.call_args_list, self.calls, self.logs, self.cards(),
                      alerts.read_state(watcher.state_file)):
            self.assertNotIn(self.hidden, str(value))

    def test_cold_start_ignores_thread_title_even_without_privacy_history(self):
        tid = "ordinary"
        self.db.execute("insert into projection_threads values (?,?,?)", (tid, AGENT, self.hidden))
        prompt(self.db, 1, thread=tid, question=self.hidden, secret=True, at="2025-01-01")
        say(self.db, "INKHOP ASK m: Ready?\nINKHOP COMPLETE task: Draft ready.", thread=tid)
        prompt(self.db, 2, thread=tid, question="Which day?")
        watcher = self.watcher()
        watcher.poll(NOW)
        watcher.poll(NOW + 1)
        self.assertFalse(self.calls)
        saved = alerts.read_state(watcher.state_file)
        self.assertFalse(saved["private"])
        cards = self.cards()
        self.assertCountEqual([c["question"] for c in cards], ["Ready?", "Which day?", "Draft ready."])
        for c in cards:
            self.assertEqual(c["recovery"], "thread with Writer")
            self.assertEqual(c["link"], "openbot://chat/local/agent-1?thread=ordinary")
            self.assertEqual((c["channel"], c["thread"]), ("", ""))
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW + 1), \
                mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(mock.Mock(no_db=False, db=self.path, feed=None)), 0)
        output.assert_any_call("  Completed: thread with Writer: Draft ready.")
        for value in (cards, watcher.good, saved, output.call_args_list, self.logs):
            self.assertNotIn(self.hidden, str(value))

    def test_sidebar_title_echoing_secret_leaves_safe_siblings_independent(self):
        tid = "side"
        self.db.execute("insert into projection_threads values (?,?,?)", (tid, AGENT, "Old label"))
        self.db.execute("insert into projection_agent_threads values (?,?,null)", (tid, self.hidden))
        self.db.commit()
        watcher = self.watcher()
        watcher.poll(NOW)
        prompt(self.db, 1, thread=tid, secret=True, question=self.hidden)
        prompt(self.db, 2, thread=tid, question="Which day?")
        say(self.db, "INKHOP ASK m: Ready?", thread=tid)
        watcher.poll(NOW + 1)
        rows = {c["question"]: c for c in self.cards()}
        self.assertEqual(set(rows), {alerts.GENERIC_PROMPT, "Ready?", "Which day?"})
        self.assertFalse(rows[alerts.GENERIC_PROMPT]["link"])
        for question in ("Ready?", "Which day?"):
            self.assertEqual(rows[question]["link"], "openbot://chat/local/agent-1?thread=side")
            self.assertEqual(rows[question]["recovery"], "thread with Writer")
        alerts.write_private(watcher.dismissed_file, {rows["Which day?"]["key"]: NOW + 1})
        for step in (2, 3, 4):
            watcher.poll(NOW + step)
        self.assertCountEqual([c["question"] for c in self.cards()], ["Ready?", alerts.GENERIC_PROMPT])
        self.assertCountEqual([i["question"] for i in self.calls], ["Ready?", alerts.GENERIC_PROMPT])
        self.assert_private(watcher)

    def test_late_private_sibling_keeps_marker_and_silent_completion_safe_through_outage(self):
        tid = "side"
        self.db.execute("insert into projection_threads values (?,?,?)", (tid, AGENT, self.hidden))
        self.db.execute("insert into projection_agent_threads values (?,?,null)", (tid, self.hidden))
        self.db.commit()
        source = alerts.DatabaseSource(self.path)
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
        present = caller.present

        def reclassified(*args):
            self.event(1, thread=tid, isPrivate=True)
            return present(*args)

        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "_speak", return_value=1) as speak:
            watcher.poll(NOW)
            prompt(self.db, 1, thread=tid, question="Original?")
            watcher.poll(NOW + 1)
            say(self.db, "INKHOP ASK m: Ready?\nINKHOP COMPLETE task: Draft ready.", thread=tid)
            watcher.poll(NOW + 2)
            with mock.patch.object(caller, "present", side_effect=reclassified):
                watcher.poll(NOW + 3)
            self.assertIs(audio.future.result(timeout=0), alerts.NOT_STARTED)
            alerts.play.assert_not_called()
            self.assertNotIn(self.hidden, str(self.cards()))
            self.db.execute("update projection_thread_activities set created_at='2025-01-01'")
            self.db.commit()
            with mock.patch.object(source, "read", side_effect=alerts.SourceError("busy")):
                watcher.poll(NOW + 4)
            stale = self.cards()
            self.assertTrue(all(c["stale"] for c in stale))
            for step in range(5, 12):
                watcher.poll(NOW + step)
                self.assertNotIn(self.hidden, str(self.cards()))
            fresh = self.cards()
            self.assertFalse(any(c["stale"] for c in fresh))
            self.assertEqual([c.args[0] for c in speak.call_args_list], [
                "thread with Writer needs your answer: Original?",
                "thread with Writer needs your answer: Ready?",
                "OpenBot needs your answer: " + alerts.GENERIC_PROMPT])
        for cards in (stale, fresh):
            self.assertNotIn(self.hidden, str(cards))
            self.assertCountEqual([c["question"] for c in cards], [alerts.GENERIC_PROMPT, "Ready?", "Draft ready."])
            for c in cards:
                self.assertEqual(c["completion"], c["question"] == "Draft ready.")
                if c["question"] == alerts.GENERIC_PROMPT:
                    self.assertFalse(c["link"])
                else:
                    self.assertEqual(c["recovery"], "thread with Writer")
                    self.assertEqual(c["link"], "openbot://chat/local/agent-1?thread=side")
        self.assertEqual(alerts.play.call_count, 4)
        self.assertFalse(alerts.subprocess.mock_calls)
        self.assert_private(watcher)

    def test_ineligible_markers_cannot_open_replace_complete_or_close(self):
        post(self.db, "INKHOP ASK a: Channel?")
        say(self.db, "INKHOP ASK a: Thread?")
        marker = "INKHOP DONE a\nINKHOP ASK b: " + self.hidden + "\nINKHOP COMPLETE task: " + self.hidden
        base = dict(text=marker, createdAt=AT, status="completed")
        for flags in (dict(private=True), dict(isSecret=True), dict(editedAt=AT), dict(isEdited=True),
                      dict(plan=True), dict(itemType="tool"), dict(status="pending")):
            if "status" not in flags:
                post(self.db, message=base, **flags)
            post(self.db, message=dict(base, **flags))
            store(self.db, dict(base, **flags), "assistant", MAIN)
        post(self.db, message=dict(base, author="user"))
        self.assertCountEqual([row["question"] for row in self.items()], ["Channel?", "Thread?"])
        post(self.db, "INKHOP DONE a")
        say(self.db, "INKHOP DONE a\nINKHOP COMPLETE task: Finished")
        self.assertEqual([row["summary"] for row in self.items()], ["Finished"])

    def test_all_layers_redact_both_projections_and_derived_titles(self):
        self.db.execute("update projection_threads set title=? where thread_id=?", (self.hidden, SESSION))
        for index in range(5):
            message = card(index, question=self.hidden, secret=index == 3)
            if index == 1:
                message["isPrivate"] = True
            if index == 2:
                message["questionPrompt"]["secret"] = True
            post(self.db, message=message, private=index == 0)
            prompt(self.db, index, thread=SESSION, question=self.hidden)
        self.event(4, thread=SESSION, questionPrompt={"questions": [{"isSecret": True}]})
        watcher = self.watcher()
        watcher.poll(NOW)
        self.assertEqual([c["question"] for c in self.cards()], [alerts.GENERIC_PROMPT] * 5)
        self.assert_private(watcher)

    def test_sidebar_and_conventional_thread_redact_without_transferring_receipts(self):
        self.db.execute("insert into projection_threads values (?,?,?)", ("side", AGENT, self.hidden))
        self.db.execute("insert into projection_agent_threads values (?,?,?)", ("side", self.hidden, None))
        for request, tid in enumerate((MAIN, "side")):
            prompt(self.db, request, thread=tid, secret=True, question=self.hidden)
        watcher = self.watcher()
        watcher.poll(NOW)
        originals = {c["key"]: NOW for c in self.cards()}
        self.assertEqual(len(originals), 2)
        alerts.write_private(watcher.dismissed_file, originals)
        activity(self.db, "prompt.resolved", 1, 0)
        for request in (0, 1):
            post(self.db, message=card(request, question=self.hidden))
        for step in (1, 2, 3):
            watcher.poll(NOW + step)
        self.assertEqual(len(self.cards()), 2)
        for row in self.cards():
            self.assertNotIn(row["key"], originals)
            self.assertFalse(row["link"])
        self.assertEqual(self.calls, [])
        self.assert_private(watcher)
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.commit()
        again = self.watcher()
        again.poll(NOW + 4)
        self.assertEqual(len(self.cards()), 2)
        self.assert_private(again)

    def test_archived_private_activity_protects_later_sibling_across_restart(self):
        self.db.execute("insert into projection_agent_threads values (?,?,?)", (MAIN, "old", AT))
        self.event(7, isSecret=True)
        self.watcher().poll(NOW)
        self.assertEqual(self.cards(), [])
        self.db.execute("update projection_thread_activities set created_at='2025-01-01'")
        post(self.db, message=card(7, question=self.hidden))
        again = self.watcher()
        again.poll(NOW + 1)
        self.assertEqual([c["question"] for c in self.cards()], [alerts.GENERIC_PROMPT])
        self.assert_private(again)

    def test_distinct_origins_turns_and_typed_ids_remain_public(self):
        channel(self.db, "other", name="other")
        self.db.execute("insert into projection_threads values (?,?,?)", ("second", AGENT, "second"))
        self.db.execute("insert into projection_channel_contexts values (?,?,?)", ("other", AGENT, "second"))
        prompt(self.db, 1, thread=SESSION, secret=True, question=self.hidden)
        post(self.db, message=card(1, question="Different channel?"), channel_id="other")
        post(self.db, message=card(1, question="Different agent?"), agent=OTHER)
        post(self.db, message=card("1", question="Different type?"))
        post(self.db, message=card(1, turn="next", question="Different turn?"))
        self.assertCountEqual([row["question"] for row in self.items()],
                              [alerts.GENERIC_PROMPT, "Different channel?", "Different agent?",
                               "Different type?", "Different turn?"])

    def test_disputed_turn_does_not_redirect_or_close_either_request(self):
        for turn in ("one", "two"):
            prompt(self.db, 0, turn=turn, question=turn)
        before = {i["key"] for i in self.items()}
        self.assertEqual(len(before), 2)
        self.event(0, "prompt.resolved", column="one", turnId="two")
        self.event(0, "prompt.resolved", column="two", turnId=[])
        self.event(0, "prompt.resolved", column=None, turnId="two")
        prompt(self.db, 0, turn="two", resolution={"status": "answered"})
        self.db.execute("update projection_thread_messages set turn_id='one' where ordinal=2")
        self.db.commit()
        self.assertEqual({i["key"] for i in self.items()}, before)
        self.assertTrue(all(i.get("ambiguous") and not i["link"] for i in self.items()))
        activity(self.db, "prompt.resolved", 3, 0, turn="two")
        self.assertEqual(len(self.items()), 1)

    def test_unproven_resolutions_leave_quiet_review_cards(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        for index, value in enumerate(({}, False, "answered", [], {"status": "pending"},
                                       {"status": "expired", "requestId": "5"})):
            prompt(self.db, index, resolution=value, question=self.hidden)
        prompt(self.db, 6, question=self.hidden)
        self.event(6, "prompt.resolved", status="cancelled", resolution={"status": "answered"})
        prompt(self.db, 7, question=self.hidden)
        self.event(7, "prompt.resolved", resolution=None)
        prompt(self.db, 8, question=self.hidden)
        self.event(8, "prompt.resolved", questionPrompt="invalid")
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        self.assertEqual([c["question"] for c in self.cards()], [alerts.GENERIC_PROMPT] * 9)
        self.assertFalse(self.calls)
        self.assert_private(watcher)

    def test_removal_preserves_requested_and_pending_until_proven_replacement_or_closure(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        prompt(self.db, 0)
        prompt(self.db, 1)
        self.event(0)
        watcher.poll(NOW + 1)
        for request in (0, 1):
            message = dict(card(request, question=self.hidden), deleted=True)
            self.db.execute("update projection_thread_messages set message_json=? where ordinal=?",
                            (json.dumps(message), request))
        self.db.commit()
        watcher.poll(NOW + 2)
        again = self.watcher()
        again.poll(NOW + 3)
        self.assertEqual([c["question"] for c in self.cards()], [alerts.GENERIC_PROMPT] * 2)
        self.assertFalse(self.calls)
        self.assert_private(again)
        activity(self.db, "prompt.resolved", 2, 0)
        prompt(self.db, 1, question="Replacement?")
        for step in (4, 5, 6):
            again.poll(NOW + step)
        self.assertEqual([c["question"] for c in self.cards()], ["Replacement?"])
        self.assertEqual([c["question"] for c in self.calls], ["Replacement?"])

    def test_private_activity_restricts_preparation(self):
        caller = alerts.Caller(log=self.logs.append)
        with mock.patch.object(caller, "prepare", return_value=1) as prepare:
            audio = alerts.AudioSlot(caller, lambda: False)
            try:
                watcher = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, caller,
                                         self.logs.append, audio=audio)
                watcher.poll(NOW)
                prompt(self.db, 1, question=self.hidden)
                self.event(1, private=True)
                watcher.poll(NOW + 1)
                watcher.poll(NOW + 2)
                prepare.assert_called_once()
                self.assertEqual(prepare.call_args[0][0]["question"], alerts.GENERIC_PROMPT)
                self.assertNotIn(self.hidden, str(prepare.call_args_list))
                self.assert_private(watcher)
            finally:
                audio.close()
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_final_check_privacy_survives_cancellation_outage_and_retry(self):
        caller = alerts.Caller(log=self.logs.append)
        present = caller.present
        source = alerts.DatabaseSource(self.path)

        def reclassified(*args):
            self.assertTrue(args[-1]())
            self.event(1, thread=SESSION, isPrivate=True)
            return present(*args)

        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1) as first, \
                mock.patch.object(caller, "present", side_effect=reclassified) as attempt:
            watcher.poll(NOW)
            post(self.db, message=card(1, question=self.hidden))
            for step in (1, 2, 3):
                watcher.poll(NOW + step)
            self.assertEqual(first.call_args[0][0]["question"], self.hidden)
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            attempt.assert_called_once()
        alerts.play.assert_not_called()
        key = self.cards()[0]["key"]
        self.assertNotIn(key, alerts.read_state(watcher.state_file)["private"])
        self.db.execute("update projection_thread_activities set created_at='2025-01-01'")
        self.db.commit()
        # Simulate the poll racing ahead of the worker's return, without a thread.
        with mock.patch.object(audio.future, "done", return_value=False), \
                mock.patch.object(source, "read", side_effect=alerts.SourceError("busy")):
            watcher.poll(NOW + 4)
        stale, = self.cards()
        self.assertTrue(stale["stale"])
        self.assertEqual((stale["question"], stale["link"], stale["channel"]), (alerts.GENERIC_PROMPT, "", ""))
        saved = alerts.read_state(watcher.state_file)
        self.assertIn(key, saved["private"])
        self.assertIn(key, saved["pending"])
        self.assertIn(key, saved["attempting"])
        self.assert_private(watcher)

        # Same turn, distinct typed ID. Both calls should proceed once.
        post(self.db, message=card("1", question="Other request?"))
        with mock.patch.object(alerts.time, "time", return_value=NOW + 10), \
                mock.patch.object(caller, "prepare", return_value=1) as prepare, \
                mock.patch.object(caller, "present", wraps=present) as retry:
            watcher.poll(NOW + 5)
            self.assertFalse(watcher.attempting)
            self.assertIn(key, watcher.pending)
            self.assertNotIn(self.hidden, str(self.cards()))
            for step in range(6, 12):
                watcher.poll(NOW + step)
                self.assertNotIn(self.hidden, str(self.cards()))
            for output in (prepare, retry):
                self.assertCountEqual([c.args[0]["question"] for c in output.call_args_list],
                                      [alerts.GENERIC_PROMPT, "Other request?"])
            self.assertEqual(alerts.play.call_count, 4)
            self.assertFalse(watcher.pending)
        watcher.shutdown()
        again = self.watcher()
        again.poll(NOW + 12)
        again.poll(NOW + 13)
        self.assertFalse(self.calls)
        self.assert_private(again)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_post_chime_private_shadow_survives_immediate_shutdown_without_closure(self):
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, caller,
                                 self.logs.append, audio=audio)

        def chime(path, seconds):
            # A different, unbound chat can restrict words but cannot close the channel.
            self.event(1, kind="prompt.resolved", thread=MAIN, isPrivate=True)

        alerts.play.side_effect = chime
        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1):
            watcher.poll(NOW)
            post(self.db, message=card(1, question=self.hidden))
            for step in (1, 2, 3):
                watcher.poll(NOW + step)
            self.assertIsNone(audio.future.result())
            alerts.play.assert_called_once()
            self.assertTrue(alerts.play.call_args[0][0].endswith(".aiff"))
        key = self.cards()[0]["key"]
        self.db.execute("update projection_thread_activities set created_at='2025-01-01'")
        self.db.commit()
        watcher.shutdown()
        saved = alerts.read_state(watcher.state_file)
        self.assertIn("shadow:" + key, saved["private"])
        self.assertIn(key, saved["attempting"])
        self.assertFalse(saved["closed"])
        self.assertFalse(saved["dismissed"])
        again = self.watcher()
        again.poll(NOW + 4)
        again.poll(NOW + 5)
        row, = self.cards()
        self.assertEqual((row["key"], row["question"], row["link"]), (key, alerts.GENERIC_PROMPT, ""))
        self.assertFalse(self.calls)
        self.assert_private(again)
        self.assertFalse(alerts.subprocess.mock_calls)


class FeedSnapshots(Case):
    first = dict(Feed.entry, by="Writer", identity="request-v1:" + "a" * 64)
    second = dict(first, identity="request-v1:" + "b" * 64)

    def publish(self, items=(), **changes):
        data = dict(schemaVersion=1, partial=False, reviewCount=0, hiddenCount=0,
                    openCount=len(items), completions=[])
        data.update(changes)
        return alerts.FeedSource(self.feed(items, **data))

    def test_historical_is_visible_and_quiet_alongside_identical_new_question(self):
        source = self.publish()
        watcher = self.watcher(source)
        watcher.poll(NOW)
        old = dict(self.first, historical=True)
        self.publish([old, dict(self.second, historical=False)])
        watcher.poll(NOW + 1)
        historical, fresh = self.cards()
        self.assertEqual(historical["question"], old["question"])
        self.assertEqual(historical["link"], old["link"])
        self.assertEqual(list(watcher.pending), [fresh["key"]])
        watcher.poll(NOW + 2)
        self.publish(partial=True, reviewCount=1)
        watcher.poll(NOW + 3)
        self.publish([old, self.second])
        watcher.poll(NOW + 4)
        watcher.poll(NOW + 5)
        self.assertEqual(self.cards(), [historical, fresh])
        self.assertEqual([i["key"] for i in self.calls], [fresh["key"]])
        for table in ("closed", "dismissed", "quarantine"):
            self.assertNotIn(historical["key"], watcher.tables[table])

    def test_historical_on_first_recovery_overrides_arrival_time(self):
        source = self.publish(partial=True, reviewCount=1)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        arrived = "2027-01-15T10:00:01Z"
        self.publish([dict(self.first, at=arrived, historical=True), dict(self.second, at=arrived)])
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        old, fresh = self.cards()
        self.assertEqual([i["key"] for i in self.calls], [fresh["key"]])
        self.assertNotIn(old["key"], watcher.pending)

    def test_historical_at_final_check_cancels_prepared_sound(self):
        isolate_outputs(self)
        source = self.publish()
        caller = alerts.Caller(log=self.logs.append)
        present = caller.present

        def reclassified(*args):
            self.assertTrue(args[-1]())  # the original snapshot would allow the call
            self.publish([dict(self.first, historical=True)])
            return present(*args)

        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1), \
                mock.patch.object(caller, "present", side_effect=reclassified) as attempt:
            audio = alerts.AudioSlot(caller, lambda: False)
            try:
                watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
                watcher.poll(NOW)
                self.publish([self.first])
                watcher.poll(NOW + 1)
                watcher.poll(NOW + 2)
                self.assertEqual(audio.future.result(), 1)
                watcher.poll(NOW + 3)
                self.assertIs(audio.future.result(), alerts.NOT_STARTED)
                watcher.poll(NOW + 4)
                watcher.poll(NOW + 5)
                attempt.assert_called_once()
                self.assertIsNone(audio.future)
            finally:
                audio.close()
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)
        self.assertFalse(watcher.pending)
        self.assertEqual([i["question"] for i in self.cards()], [self.first["question"]])

    def test_completion_receipts_follow_agent_id_across_rename_and_restart(self):
        first = dict(Completions.job, agentId="agent-a", by="OpenBot")
        second = dict(first, agentId="agent-b")
        source = self.publish(completions=[first, second])
        watcher = self.watcher(source)
        watcher.poll(NOW)
        a, b = self.cards()
        self.assertNotEqual(a["key"], b["key"])
        self.assertEqual(a["title"], b["title"])
        alerts.write_private(watcher.dismissed_file, {a["key"]: NOW})
        self.publish(completions=[dict(first, by="Writer"), dict(second, by="Writer")])
        restarted = self.watcher(source)
        restarted.poll(NOW + 1)
        restarted.poll(NOW + 2)
        visible, = self.cards()
        self.assertEqual(visible["key"], b["key"])
        self.assertIn("Writer", visible["title"])
        self.assertFalse(self.calls)

    def test_same_batch_rename_allows_only_a_display_change(self):
        job = dict(Completions.job, agentId="agent-a")
        renamed = dict(job, by="Editor")
        before, = self.publish(completions=[job]).read(NOW)
        after, = self.publish(completions=[job, renamed]).read(NOW)
        self.assertEqual(after["key"], before["key"])
        self.assertEqual(after["caller"], "Editor in #launch")
        for conflict in (job, dict(renamed, summary="Different."), dict(renamed, link="")):
            with self.subTest(conflict=conflict), self.assertRaises(alerts.SourceError):
                self.publish(completions=[job, conflict]).read(NOW)

    def test_missing_agent_id_preserves_only_the_name_based_receipt(self):
        job = Completions.job
        legacy, = alerts.FeedSource(self.feed([], completions=[job])).read(NOW)
        source = self.publish(completions=[job, dict(job, agentId=job["by"])])
        fallback, identified = source.read(NOW)
        self.assertEqual(legacy["key"], fallback["key"])
        self.assertNotEqual(identified["key"], fallback["key"])
        watcher = self.watcher(source)
        alerts.write_private(watcher.dismissed_file, {legacy["key"]: NOW})
        watcher.poll(NOW)
        self.assertEqual([i["key"] for i in self.cards()], [identified["key"]])
        self.assertFalse(self.calls)

    def test_invalid_historical_flags_and_supplied_agent_ids_fail_the_batch(self):
        for value in (0, 1, None, "true", [], {}):
            with self.subTest(flag=value), self.assertRaises(alerts.SourceError):
                self.publish([self.first, dict(self.second, historical=value)]).read(NOW)
        for value in ("", "  ", "bad\nid", False, 7, None, [], {}):
            with self.subTest(agent=value), self.assertRaises(alerts.SourceError):
                self.publish([self.first], completions=[dict(Completions.job, agentId=value)]).read(NOW)

    def test_equal_counts_replace_closed_question_and_keep_new_one_pending(self):
        source = self.publish([self.first])
        watcher = self.watcher(source)
        watcher.poll(NOW)
        old, = self.cards()
        self.publish([self.second], completions=[Completions.job])
        watcher.poll(NOW + 1)
        new, job = self.cards()
        self.assertNotEqual(old["key"], new["key"])
        self.assertEqual(list(watcher.pending), [new["key"]])
        self.assertTrue(job["title"].startswith("Completed"))
        self.publish([dict(self.second, by="Renamed")], completions=[Completions.job])
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        self.assertEqual([(i["key"], i["caller"]) for i in self.calls], [(new["key"], "Renamed in #launch")])
        self.publish()
        watcher.poll(NOW + 4)
        self.assertEqual(self.cards(), [])
        self.assertFalse(watcher.pending)

    def test_partial_empty_keeps_cards_and_pending_while_database_runs(self):
        source = self.publish()
        watcher = self.watcher(source, alerts.DatabaseSource(self.path))
        watcher.poll(NOW)
        self.publish([self.first], completions=[Completions.job])
        watcher.poll(NOW + 1)
        expected = [i["key"] for i in self.cards()]
        self.publish([self.second], partial=True, reviewCount=1)
        watcher.poll(NOW + 1.5)
        self.assertEqual([i["key"] for i in self.cards() if i["stale"]], expected)
        self.feed([], schemaVersion=1, partial=True, completions=[], reviewCount=1)
        say(self.db, "INKHOP ASK db: Independent?")
        watcher.poll(NOW + 2)
        self.assertEqual([i["key"] for i in self.cards() if i["stale"]], expected)
        self.feed([], partial=True)
        watcher.poll(NOW + 3)
        self.assertEqual([i["key"] for i in self.cards() if i["stale"]], expected)
        self.assertEqual(list(watcher.pending), expected[:1])
        self.assertEqual([i["question"] for i in self.calls], ["Independent?"])
        with self.assertRaises(alerts.SourceError):
            alerts.inspect_source(source, NOW + 3, self.state)
        self.publish([self.first])
        watcher.poll(NOW + 4)
        self.assertEqual(len(self.calls), 1)
        watcher.poll(NOW + 5)
        self.assertEqual(self.calls[-1]["key"], expected[0])

    def test_hidden_and_review_are_reported_without_cards_or_calls(self):
        source = self.publish(hiddenCount=2, openCount=2, reviewCount=3)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        watcher.poll(NOW + 1)
        self.assertEqual((self.cards(), self.calls), ([], []))
        self.assertEqual(len(self.logs), 1)
        args = mock.Mock(no_db=True, feed=source.path)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW), \
                mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(args), 1)
        for text in (self.logs[0], str(output.call_args_list)):
            self.assertIn("2 hidden open questions", text)
            self.assertIn("3 awaiting review", text)
            self.assertNotIn("0 open questions", text)
        self.publish([self.first], hiddenCount=1, openCount=2)
        watcher.poll(NOW + 2)
        self.assertEqual(len(self.cards()), 1)
        self.publish(reviewCount=4)
        watcher.poll(NOW + 3)
        self.assertIn("4 awaiting review", self.logs[-1])
        self.assertEqual(self.cards(), [])
        self.assertFalse(self.calls)

    def test_invalid_snapshots_cannot_clear_a_verified_card(self):
        source = self.publish([self.first])
        watcher = self.watcher(source)
        watcher.poll(NOW)
        original, = self.cards()
        for changes in (dict(schemaVersion=True), dict(schemaVersion=2), dict(schemaVersion=None),
                        dict(count=False), dict(count=1), dict(openCount=1), dict(hiddenCount=-1),
                        dict(reviewCount=1.5), dict(partial=0), dict(completions={}),
                        dict(completions=[None]), dict(completions=[Completions.job, Completions.job])):
            with self.subTest(changes=changes):
                self.publish(**changes)
                watcher.poll(NOW + 1)
                saved, = self.cards()
                self.assertEqual(saved["key"], original["key"])
                self.assertTrue(saved["stale"])
        for row in (None, Feed.entry, dict(self.first, identity="request-v1:" + "A" * 64),
                    dict(self.first, identity=1), dict(self.first, question=[]),
                    dict(self.first, by=False), dict(self.first, at="bad"), dict(self.first, needs="completed"),
                    dict(self.first, number=True), dict(self.first, hidden=True)):
            with self.subTest(row=row), self.assertRaises(alerts.SourceError):
                self.publish([self.second, row]).read(NOW)
        with self.assertRaises(alerts.SourceError):
            self.publish([self.first, dict(self.first, question="Conflicting?")]).read(NOW)
        with self.assertRaises(alerts.SourceError):
            alerts.FeedSource(self.feed([], schemaVersion=1, partial=False)).read(NOW)
        self.assertFalse(self.calls)

    def test_dismissal_survives_rename_and_does_not_follow_display_name(self):
        source = self.publish()
        watcher = self.watcher(source)
        watcher.poll(NOW)
        self.publish([self.first, self.second])
        watcher.poll(NOW + 1)
        first, second = self.cards()
        alerts.write_private(watcher.dismissed_file, {first["key"]: NOW + 1})
        self.publish([dict(self.first, by="Editor"), self.second])
        watcher.poll(NOW + 2)
        restarted = self.watcher(source)
        restarted.poll(NOW + 3)
        restarted.poll(NOW + 4)
        self.assertEqual(self.cards(), [second])
        self.assertEqual([i["key"] for i in self.calls], [second["key"]])

    def test_legacy_receipt_cannot_hide_a_publisher_id(self):
        legacy = alerts.FeedSource(self.feed([dict(Feed.entry, by="Writer")]))
        row, = legacy.read(NOW)
        watcher = self.watcher(legacy)
        alerts.write_private(watcher.dismissed_file, {row["key"]: NOW, row["legacy"]: NOW})
        self.publish([self.first])
        watcher.poll(NOW)
        visible, = self.cards()
        self.assertNotIn(visible["key"], watcher.dismissed)
        self.assertEqual(self.calls, [])

    def test_duplicate_fields_and_invalid_utf8_fail_before_replacement(self):
        source = self.publish()
        for raw in (b'{"updated":"2027-01-15T09:59:00Z","items":[],"partial":true,"partial":false}',
                    b'{"updated":"2027-01-15T09:59:00Z","items":[],"extra":"\xff"}'):
            with open(source.path, "wb") as handle:
                handle.write(raw)
            with self.assertRaises(alerts.SourceError):
                source.read(NOW)

    def test_exact_utf8_byte_and_row_limits(self):
        source = self.publish([self.first])
        with open(source.path, "rb") as handle:
            raw = handle.read().replace(b"Writer", "Éditeur".encode("utf-8"))
        for size in (1024 * 1024 + 1, 2 * 1024 * 1024):
            with open(source.path, "wb") as handle:
                handle.write(raw.ljust(size))
            self.assertEqual(len(source.read(NOW)), 1)
        with open(source.path, "ab") as handle:
            handle.write(b" ")
        with self.assertRaises(alerts.SourceError):
            source.read(NOW)
        items = [dict(self.first, identity="request-v1:%064x" % i) for i in range(513)]
        jobs = [dict(Completions.job, completionId="job-%d" % i) for i in range(513)]
        self.assertEqual(len(self.publish(items[:512], completions=jobs[:512]).read(NOW)), 1024)
        with self.assertRaises(alerts.SourceError):
            self.publish(items).read(NOW)
        with self.assertRaises(alerts.SourceError):
            self.publish(completions=jobs).read(NOW)


class FeedOrdering(Case):
    publish = FeedSnapshots.publish
    first = FeedSnapshots.first
    second = FeedSnapshots.second
    earlier = "2027-01-15T09:59:01Z"
    latest = "2027-01-15T09:59:02Z"
    later = "2027-01-15T09:59:03Z"

    def setUp(self):
        isolate_outputs(self)
        super().setUp()

    def test_older_empty_keeps_pending_and_silent_job_while_local_calls_continue(self):
        source = self.publish([self.first])
        watcher = self.watcher(source, alerts.DatabaseSource(self.path))
        watcher.poll(NOW)
        self.publish([self.second], updated=self.latest, completions=[Completions.job])
        watcher.poll(NOW + 1)
        question, job = self.cards()
        self.assertTrue(job["completion"])
        self.publish(updated=self.earlier, reviewCount=5)
        say(self.db, "INKHOP ASK local: Local?")
        watcher.poll(NOW + 2)
        watcher.poll(NOW + 3)
        self.assertEqual(self.cards()[:2], [dict(c, stale=True, title="(not refreshed) " + c["title"])
                                           for c in (question, job)])
        self.assertTrue(watcher.card_status["feedUnavailable"])
        self.assertEqual(watcher.card_status["reviewCount"], 0)
        self.assertFalse(self.cards()[2]["stale"])
        self.assertEqual([i["question"] for i in self.calls], ["Local?"])
        self.assertEqual(list(watcher.pending), [question["key"]])
        with self.assertRaises(alerts.SourceError):
            alerts.inspect_source(alerts.FeedSource(source.path), NOW + 3, self.state)
        self.publish([self.second], updated=self.later)
        watcher.poll(NOW + 4)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(watcher.card_status["feedUnavailable"])
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 6)
        self.assertEqual([i["key"] for i in self.calls[1:]], [question["key"]])
        self.assertFalse(watcher.pending)

    def test_equal_instant_corrections_and_newer_empty_are_accepted(self):
        source = self.publish()
        watcher = self.watcher(source)
        watcher.poll(NOW)
        self.publish([self.first], updated="2027-01-15T09:59:01.250Z")
        watcher.poll(NOW + 1)
        key = self.cards()[0]["key"]
        self.publish(updated="2027-01-15T10:59:01.249+01:00")
        watcher.poll(NOW + 2)
        self.assertTrue(self.cards()[0]["stale"])
        self.publish([dict(self.first, question="Revised?")], updated="2027-01-15T10:59:01.25+01:00")
        watcher.poll(NOW + 3)
        self.assertFalse(self.calls)
        watcher.poll(NOW + 4)
        self.assertEqual([(i["key"], i["question"]) for i in self.calls], [(key, "Revised?")])
        self.publish([self.second], updated=self.latest)
        watcher.poll(NOW + 5)
        self.assertTrue(watcher.pending)
        self.publish(updated=self.later)
        watcher.poll(NOW + 6)
        self.assertFalse(watcher.pending)
        self.assertEqual(self.cards(), [])
        self.assertEqual(len(self.calls), 1)

    def test_submicrosecond_order_survives_restart_and_equal_offset_correction(self):
        watcher = self.watcher(self.publish())
        watcher.poll(NOW)
        self.publish([self.first], updated="2027-01-15T09:59:01.123456002Z")
        watcher.poll(NOW + 1)
        key = self.cards()[0]["key"]
        again = self.watcher(self.publish(updated="2027-01-15T09:59:01.123456001Z"))
        again.poll(NOW + 2)
        self.assertTrue(again.card_status["feedUnavailable"])
        self.assertEqual(list(again.pending), [key])
        self.publish([self.first], updated="2027-01-15T10:59:01.1234560020+01:00")
        again.poll(NOW + 3)
        again.poll(NOW + 4)
        self.assertEqual([i["key"] for i in self.calls], [key])

    def test_invalid_partial_expired_and_future_reads_never_raise_the_floor(self):
        source = self.publish([self.first], updated=self.earlier)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        for offset, changes in ((1, dict(partial=True)), (2, dict(completions=[None])),
                                (3, dict(updated="2027-01-15T10:10:00Z")), (1500, {})):
            self.publish(**dict({"updated": self.later}, **changes))
            watcher.poll(NOW + offset)
            self.assertTrue(self.cards()[0]["stale"])
        # Return the synthetic clock to the freshness window.
        self.publish([self.second], updated=self.latest)
        watcher.poll(NOW + 4)
        self.assertFalse(self.cards()[0]["stale"])
        self.assertTrue(watcher.pending)
        self.assertFalse(self.calls)

    def test_restart_blocks_rewind_and_downgrade_until_valid_recovery(self):
        alerts.private_dir(self.state)
        alerts.write_private(os.path.join(self.state, "state.json"), {"called": {}, "dismissed": {}})
        watcher = self.watcher(self.publish())
        watcher.poll(NOW)
        self.publish([self.first], updated=self.latest)
        watcher.poll(NOW + 1)
        key = self.cards()[0]["key"]
        again = self.watcher(self.publish(updated=self.earlier))
        again.poll(NOW + 2)
        self.assertTrue(again.card_status["feedUnavailable"])
        self.feed([], updated=self.later)
        again.poll(NOW + 3)
        self.assertTrue(again.card_status["feedUnavailable"])
        self.assertEqual(list(again.pending), [key])
        self.publish([self.first], updated=self.latest)
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        again.poll(NOW + 5)
        self.assertEqual([i["key"] for i in self.calls], [key])
        stamp = datetime.fromtimestamp(NOW + alerts.KEEP + 10, timezone.utc).isoformat()
        fresh_reader = self.watcher(alerts.FeedSource(self.feed([], updated=stamp)))
        fresh_reader.poll(NOW + alerts.KEEP + 10)
        self.assertTrue(fresh_reader.card_status["feedUnavailable"])

    def test_check_consumes_saved_order_without_advancing_it(self):
        source = self.publish(updated=self.latest)
        watcher = self.watcher(source)
        watcher.poll(NOW)
        saved = alerts.read_state(watcher.state_file)
        args = mock.Mock(no_db=True, feed=source.path)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.time, "time", return_value=NOW + 1), \
                mock.patch("builtins.print"):
            self.publish(updated=self.earlier)
            self.assertEqual(alerts.check(args), 1)
            self.publish(updated=self.later)
            self.assertEqual(alerts.check(args), 0)
        self.assertEqual(alerts.read_state(watcher.state_file), saved)
        self.publish([self.first], updated=self.latest)
        watcher.poll(NOW + 2)
        self.assertFalse(watcher.card_status["feedUnavailable"])
        self.assertTrue(watcher.pending)

    def test_legacy_only_status_and_separate_state(self):
        self.watcher(self.publish(updated=self.latest)).poll(NOW)
        source = alerts.FeedSource(self.feed([], reviewCount=2))
        separate = os.path.join(self.folder, "legacy")
        watcher = alerts.Watcher([source], separate, self.calls.append, self.logs.append)
        watcher.poll(NOW)
        self.assertFalse(watcher.card_status["feedUnavailable"])
        self.assertEqual(watcher.card_status["reviewCount"], 2)
        self.feed([], reviewCount=4)
        watcher.poll(NOW + 1)
        self.assertIn("4 awaiting review", self.logs[-1])
        self.assertEqual(watcher.card_status["reviewCount"], 4)
        self.feed([])
        watcher.poll(NOW + 2)
        self.assertFalse(any(watcher.card_status.values()))
        self.assertFalse(self.calls)

    def test_post_chime_rewind_blocks_speech_and_does_not_retry_the_chime(self):
        source = self.publish()
        caller = alerts.Caller(log=self.logs.append)

        def chime(path, seconds):
            self.publish([self.first], updated=self.earlier)

        alerts.play.side_effect = chime
        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1):
            audio = alerts.AudioSlot(caller, lambda: False)
            self.addCleanup(audio.close)
            self.assertIsInstance(audio.pool, InlineExecutor)
            watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
            watcher.poll(NOW)
            self.publish([self.first], updated=self.latest)
            for step in (1, 2, 3):
                watcher.poll(NOW + step)
            self.assertIsNone(audio.future.result())
            alerts.play.assert_called_once()
            self.assertTrue(alerts.play.call_args[0][0].endswith(".aiff"))
            watcher.poll(NOW + 4)
            self.assertTrue(self.cards()[0]["stale"])
            self.assertFalse(watcher.pending)
            self.publish([self.first], updated=self.later)
            watcher.poll(NOW + 5)
            watcher.poll(NOW + 6)
            self.assertIsNone(audio.future)
            alerts.play.assert_called_once()
            self.assertFalse(alerts.subprocess.mock_calls)

    def test_late_playback_observation_rejects_rewind_and_survives_shutdown(self):
        source = self.publish()
        caller = alerts.Caller(log=self.logs.append)
        present = caller.present

        def intervene(*args):
            self.publish([self.first], updated=self.later)
            self.assertTrue(args[-1]())
            # Same ID and words as the prepared call, but an older snapshot.
            self.publish([self.first], updated=self.latest)
            return present(*args)

        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1), \
                mock.patch.object(caller, "present", side_effect=intervene) as attempt:
            audio = alerts.AudioSlot(caller, lambda: False)
            self.addCleanup(audio.close)
            self.assertIsInstance(audio.pool, InlineExecutor)
            watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
            watcher.poll(NOW)
            self.publish([self.first], updated=self.earlier)
            for step in (1, 2, 3):
                watcher.poll(NOW + step)
            attempt.assert_called_once()
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            watcher.shutdown()
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)
        again = self.watcher(alerts.FeedSource(source.path))
        again.poll(NOW + 4)
        self.assertTrue(again.card_status["feedUnavailable"])
        self.assertTrue(again.pending)
        self.publish([self.first], updated=self.later)
        again.poll(NOW + 5)
        self.assertFalse(self.calls)
        again.poll(NOW + 6)
        self.assertEqual(len(self.calls), 1)


class CardStatus(unittest.TestCase):
    feed = Case.feed
    publish = FeedSnapshots.publish
    first = FeedSnapshots.first

    def setUp(self):
        isolate_outputs(self)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.state = os.path.join(self.folder, "state")
        self.calls = []
        self.source = self.publish()
        self.watcher = self.make_watcher()

    def make_watcher(self, *extra):
        return alerts.Watcher([self.source, *extra], self.state, self.calls.append, mock.Mock())

    def panel(self, offset):
        self.watcher.poll(NOW + offset)
        with open(self.watcher.cards_file) as handle:
            return json.load(handle)

    def test_empty_status_launch_changes_and_recovery(self):
        app = alerts.CardApp.for_watcher(self.watcher, False)
        self.addCleanup(app.close)
        launch = alerts.subprocess.run
        open_window = [False]

        def keep():
            with mock.patch.object(alerts.os.path, "isfile", return_value=True), \
                    mock.patch.object(alerts.os, "access", return_value=True), \
                    mock.patch.object(app, "running", side_effect=lambda: open_window[0]):
                app.keep()

        self.assertFalse(any(self.panel(0)["status"].values()))
        keep()
        launch.assert_not_called()
        self.publish(hiddenCount=2, openCount=2, reviewCount=3)
        warning = self.panel(1)
        self.assertEqual(warning["cards"], [])
        self.assertEqual(warning["status"], dict(hiddenCount=2, reviewCount=3, localHiddenCount=0,
                         databaseUnavailable=False, feedUnavailable=False, feedPartial=False))
        keep()
        open_window[0] = True
        self.publish(reviewCount=4)  # same-version correction without a card change
        self.assertEqual(self.panel(2)["status"]["reviewCount"], 4)
        keep()
        launch.assert_called_once()
        self.publish()
        self.assertFalse(any(self.panel(3)["status"].values()))
        self.assertFalse(self.calls)
        open_window[0] = False
        app.close()
        self.assertFalse(os.path.exists(os.path.join(self.state, "alive.json")))

    def test_partial_flag_alone_launches_but_failed_write_cannot_relaunch(self):
        self.feed([], partial=True)
        saved = self.panel(0)
        self.assertEqual(saved["cards"], [])
        self.assertEqual(saved["status"], dict(hiddenCount=0, reviewCount=0, localHiddenCount=0,
                         databaseUnavailable=False, feedUnavailable=False, feedPartial=True))
        app = alerts.CardApp.for_watcher(self.watcher, False)
        self.addCleanup(app.close)
        launch = alerts.subprocess.run
        with mock.patch.object(alerts.os.path, "isfile", return_value=True), \
                mock.patch.object(alerts.os, "access", return_value=True):
            app.keep()
            launch.assert_called_once()
            self.assertTrue(os.path.exists(os.path.join(self.state, "alive.json")))
            with mock.patch.object(self.watcher, "_write_cards", side_effect=OSError()):
                self.watcher.poll(NOW + 1)
            self.assertIsNone(self.watcher.cards)
            app.keep()
            self.assertFalse(os.path.exists(os.path.join(self.state, "alive.json")))
            app.keep()
            launch.assert_called_once()

    def test_partial_restart_and_unavailable_sources_have_no_private_fields(self):
        db = mock.Mock()
        db.name = "database"
        db.read.side_effect = alerts.SourceError("private path and name")
        self.feed([], schemaVersion=1, partial=True, reviewCount=1, completions=[])
        for offset in (0, 1):
            self.watcher = self.make_watcher(db)
            saved = self.panel(offset)
            self.assertEqual(saved["cards"], [])
            self.assertEqual(saved["status"], dict(hiddenCount=0, reviewCount=1, localHiddenCount=0,
                             databaseUnavailable=True, feedUnavailable=False, feedPartial=True))
            self.assertNotIn("private", json.dumps(saved))
        self.publish(hiddenCount=2, openCount=1, reviewCount=3)
        db.read.side_effect = None
        db.read.return_value = [alerts.item("ask:a", "Local", "answer", "Ready?")]
        failed = self.panel(2)
        self.assertEqual(failed["status"], dict(hiddenCount=0, reviewCount=0, localHiddenCount=0,
                         databaseUnavailable=False, feedUnavailable=True, feedPartial=False))
        self.assertFalse(failed["cards"][0]["stale"])
        self.publish()
        self.assertFalse(any(self.panel(3)["status"].values()))

    def test_dismissed_open_counts_exclude_jobs_closed_and_stale_rows(self):
        self.publish([self.first], completions=[Completions.job], hiddenCount=2, openCount=3)
        question, job = self.panel(0)["cards"]
        self.assertIs(question["completion"], False)
        self.assertIs(job["completion"], True)
        alerts.write_private(self.watcher.dismissed_file, {question["key"]: NOW, job["key"]: NOW})
        saved = self.panel(1)
        self.assertEqual(saved["cards"], [])
        self.assertEqual(saved["status"]["localHiddenCount"], 1)
        self.assertEqual(saved["status"]["hiddenCount"], 2)
        self.watcher = self.make_watcher()
        self.assertEqual(self.panel(2)["status"]["localHiddenCount"], 1)
        self.feed([], partial=True)
        self.assertEqual(self.panel(3)["status"]["localHiddenCount"], 0)
        self.publish(completions=[Completions.job])
        self.assertFalse(any(self.panel(4)["status"].values()))
        self.assertFalse(self.calls)

    def test_heartbeat_and_status_change_republish_unchanged_cards(self):
        self.publish([self.first])
        initial = self.panel(0)
        self.assertEqual(initial["checkedAt"], NOW)
        self.assertEqual(self.panel(1), initial)
        self.publish([self.first], reviewCount=2)
        changed = self.panel(2)
        self.assertEqual(changed["cards"], initial["cards"])
        self.assertEqual(changed["checkedAt"], NOW + 2)
        self.assertEqual(changed["status"]["reviewCount"], 2)
        self.assertEqual(self.panel(6), changed)
        self.assertEqual(self.panel(7), dict(changed, checkedAt=NOW + 7))
        self.assertEqual(self.panel(3), dict(changed, checkedAt=NOW + 3))
        self.assertFalse(self.calls)


class NoOutput(Case):
    """Exercise the dispatch boundary with an entirely fake native interface."""

    def setUp(self):
        dispatch = alerts.play
        isolate_outputs(self)
        super().setUp()
        for name in ("ctypes", "time"):
            patch = mock.patch.object(alerts, name, mock.Mock())
            patch.start()
            self.addCleanup(patch.stop)
        # Neither library can be opened. Even the wait is a fake.
        native = alerts.ctypes.CDLL.return_value
        self.load = native.AudioServicesCreateSystemSoundID
        self.load.return_value = 0
        self.send = native.AudioServicesPlaySystemSound
        self.dispose = native.AudioServicesDisposeSystemSoundID
        alerts.play.side_effect = dispatch
        caller = alerts.Caller(log=self.logs.append)
        preparation = mock.patch.object(caller, "prepare", return_value=1)
        self.prepare = preparation.start()
        self.addCleanup(preparation.stop)
        self.audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(self.audio.close)
        self.assertIsInstance(self.audio.pool, InlineExecutor)
        self.source = alerts.DatabaseSource(self.path)
        self.active = alerts.Watcher([self.source], self.state, caller, self.logs.append, audio=self.audio)
        self.poll(0)
        say(self.db, "INKHOP ASK a: First?")

    def poll(self, *steps):
        for step in steps:
            alerts.time.time.return_value = NOW + step
            self.active.poll(NOW + step)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_failed_preparation_and_load_keep_first_pending_without_blocking_sibling(self):
        say(self.db, "INKHOP ASK b: Second?\nINKHOP COMPLETE c: Finished.")
        self.prepare.side_effect = [OSError("no voice"), 1, 1]
        self.load.side_effect = [1, 0, 0, 0, 0]
        self.poll(1, 2, 3)
        self.assertIs(self.audio.future.result(timeout=0), alerts.NO_OUTPUT)
        self.send.assert_not_called()
        self.poll(4, 5, 6, 7, 4 + alerts.SOUND_RETRY - 1)
        first, second, job = self.cards()
        saved = alerts.read_state(self.active.state_file)
        self.assertEqual(set(saved["pending"]), {first["key"]})
        self.assertEqual(set(saved["called"]), {second["key"]})
        self.assertFalse(saved["attempting"])
        self.assertTrue(job["completion"])
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.prepare.call_count, 2)
        self.poll(*(alerts.SOUND_RETRY + n for n in (4, 5, 6, 7)))
        self.assertEqual([c.args[0]["question"] for c in self.prepare.call_args_list],
                         ["First?", "Second?", "First?"])
        self.assertFalse(self.active.pending)
        self.assertEqual(self.send.call_count, 4)

    def test_two_failed_loads_survive_immediate_shutdown_and_require_two_new_reads(self):
        self.load.return_value = 1
        self.poll(1, 2, 3)
        self.assertEqual(self.load.call_count, 2)
        self.send.assert_not_called()
        self.active.shutdown()
        saved = alerts.read_state(self.active.state_file)
        self.assertFalse(saved["attempting"])
        self.assertFalse(saved["called"])
        self.assertEqual(set(saved["pending"]), {self.cards()[0]["key"]})
        again = self.watcher()
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        again.poll(NOW + 5)
        again.poll(NOW + 6)
        self.assertEqual([i["question"] for i in self.calls], ["First?"])

    def test_no_chime_and_cancelled_speech_respect_dismissal(self):
        def dismiss(*args):
            alerts.write_private(self.active.dismissed_file, {self.cards()[0]["key"]: NOW + 3})
            return 1

        self.load.side_effect = dismiss
        self.poll(1, 2, 3)
        self.assertIs(self.audio.future.result(timeout=0), alerts.NO_OUTPUT)
        self.poll(4, 5, 60, 61)
        self.assertFalse(self.active.pending)
        self.assertFalse(self.active.called)
        self.assertFalse(self.cards())
        self.load.assert_called_once()
        self.send.assert_not_called()

    def test_either_sound_alone_consumes_only_its_own_reminder(self):
        say(self.db, "INKHOP ASK b: Second?")
        self.load.side_effect = [0, 1, 1, 0]  # chime only, then speech only
        self.poll(1, 2, 3, 4, 5, 6, 60, 61, 62)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.load.call_count, 4)
        self.assertEqual(self.prepare.call_count, 2)
        self.assertEqual(set(self.active.called), {c["key"] for c in self.cards()})
        self.assertFalse(self.active.pending)

    def test_dispatch_or_disposal_error_is_never_proof_of_silence(self):
        say(self.db, "INKHOP ASK b: Second?")
        self.prepare.side_effect = OSError("no voice")
        self.send.side_effect = [OSError("dispatch"), None]
        self.dispose.side_effect = [None, OSError("cleanup")]
        self.poll(1, 2, 3, 4, 5, 6, 60, 61, 62)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.dispose.call_count, 2)
        self.assertEqual(self.prepare.call_count, 2)
        self.assertFalse(self.active.pending)
        self.assertEqual(len(self.active.called), 2)

    def test_preparation_submission_prevented_then_delayed_during_other_work(self):
        say(self.db, "INKHOP ASK b: Second?")
        self.poll(1)
        with mock.patch.object(self.audio.pool, "submit", side_effect=RuntimeError("busy")) as submit:
            self.poll(2)
        late, *args = submit.call_args.args
        self.assertIsNone(self.audio.folder)
        self.assertIsNone(self.audio.future)
        self.assertFalse(self.active.attempting)
        self.assertEqual(len(alerts.read_state(self.active.state_file)["pending"]), 2)
        self.prepare.assert_not_called()
        self.poll(3)
        self.assertEqual(self.prepare.call_args.args[0]["question"], "Second?")
        self.assertIs(late(*args), alerts.NOT_STARTED)
        self.prepare.assert_called_once()
        self.poll(4, 5, 6)
        self.assertEqual(self.send.call_count, 2)
        with mock.patch.object(self.source, "read", side_effect=alerts.SourceError("busy")):
            self.poll(2 + alerts.SOUND_RETRY)
        self.poll(3 + alerts.SOUND_RETRY)
        self.prepare.assert_called_once()
        self.poll(*(alerts.SOUND_RETRY + n for n in (4, 5, 6)))
        self.assertEqual(self.prepare.call_count, 2)
        self.assertEqual(self.prepare.call_args.args[0]["question"], "First?")
        self.assertEqual(self.send.call_count, 4)
        self.assertFalse(self.active.pending)

    def test_speech_folder_failure_does_not_consume_or_block_other_work(self):
        say(self.db, "INKHOP ASK b: Second?")
        with mock.patch.object(alerts.tempfile, "TemporaryDirectory", side_effect=OSError("no folder")):
            self.poll(1, 2)
        self.assertIsNone(self.audio.future)
        self.assertFalse(self.active.attempting)
        self.prepare.assert_not_called()
        self.poll(3, 4, 5)
        self.assertEqual(self.prepare.call_args.args[0]["question"], "Second?")
        self.assertEqual(set(self.active.pending), {self.cards()[0]["key"]})
        self.assertEqual(self.send.call_count, 2)

    def test_repeated_blocked_playback_waits_after_first_retry(self):
        self.poll(1, 2)
        with mock.patch.object(self.audio.pool, "submit", side_effect=RuntimeError("busy")):
            self.poll(3)
        self.poll(4, 5)
        self.assertEqual(self.prepare.call_count, 2)
        with mock.patch.object(self.audio.pool, "submit", side_effect=RuntimeError("busy")):
            self.poll(6)
        self.poll(7, 8, 9, 6 + alerts.SOUND_RETRY - 1)
        self.assertEqual(self.prepare.call_count, 2)
        self.send.assert_not_called()
        self.assertFalse(self.active.attempting)
        self.assertTrue(self.active.pending)
        self.poll(*(alerts.SOUND_RETRY + n for n in (6, 7, 8)))
        self.assertEqual(self.send.call_count, 2)
        self.assertFalse(self.active.pending)

    def test_preparation_claimed_before_submit_raised_keeps_its_files(self):
        inline = self.audio.pool.submit

        def lose_handle(fn, *args):
            inline(fn, *args)
            raise RuntimeError("handle lost")

        with mock.patch.object(self.audio.pool, "submit", side_effect=lose_handle) as submit:
            self.poll(1, 2)
        callback, *args = submit.call_args.args
        self.assertIs(callback(*args), alerts.NOT_STARTED)
        self.assertEqual(self.audio.future.result(timeout=0), 1)
        with mock.patch.object(self.audio.future, "done", return_value=False):
            self.poll(3)
            self.assertIsNotNone(self.audio.folder)
            self.assertFalse(self.active.attempting)
            self.send.assert_not_called()
        self.poll(4, 5, 6)
        self.prepare.assert_called_once()
        self.assertEqual(self.send.call_count, 2)
        self.assertIsNone(self.audio.folder)
        self.assertFalse(self.active.pending)


class PlaybackSubmission(Case):
    def setUp(self):
        isolate_outputs(self)
        super().setUp()
        clock = mock.patch.object(alerts.time, "time", return_value=NOW + 3)
        self.addCleanup(clock.stop)
        clock.start()
        caller = alerts.Caller(log=self.logs.append)
        preparation = mock.patch.object(caller, "prepare", return_value=1)
        self.addCleanup(preparation.stop)
        self.prepare = preparation.start()
        self.audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(self.audio.close)
        self.assertIsInstance(self.audio.pool, InlineExecutor)
        self.active = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, caller,
                                     self.logs.append, audio=self.audio)
        self.active.poll(NOW)
        post(self.db, message=card(1))
        self.active.poll(NOW + 1)
        self.active.poll(NOW + 2)
        self.prepare.assert_called_once()
        self.keys = set(self.active.pending)
        self.assertEqual(len(self.keys), 2)  # channel and its session

    def prevent(self):
        with mock.patch.object(self.audio.pool, "submit", side_effect=RuntimeError("busy")) as submit:
            self.assertIsNone(self.active.poll(NOW + 3))
        submit.assert_called_once()
        saved = alerts.read_state(self.active.state_file)
        self.assertEqual(set(saved["pending"]), self.keys)
        self.assertFalse(saved["called"])
        self.assertFalse(saved["attempting"])
        self.assertIsNone(self.audio.future)
        self.assertIsNone(self.audio.folder)
        self.assertFalse(self.audio.playing)
        alerts.play.assert_not_called()
        return submit.call_args.args

    def submit_after_start(self):
        inline = self.audio.pool.submit

        def lose_handle(fn, *args):
            inline(fn, *args)
            raise RuntimeError("no handle")

        with mock.patch.object(self.audio.pool, "submit", side_effect=lose_handle) as submit:
            self.active.poll(NOW + 3)
        submit.assert_called_once()
        self.assertTrue(self.audio.playing)
        self.assertEqual(set(alerts.read_state(self.active.state_file)["attempting"]), self.keys)
        return submit.call_args.args

    def test_prevented_submission_survives_immediate_shutdown(self):
        self.prevent()
        self.active.shutdown()
        again = self.watcher()
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        again.poll(NOW + 5)
        again.poll(NOW + 6)
        self.assertEqual(len(self.calls), 1)
        self.assertIn(self.calls[0]["key"], self.keys)
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_delayed_callback_cannot_use_the_next_attempt_for_the_same_question(self):
        late, *args = self.prevent()
        self.active.poll(NOW + 4)
        self.assertIsNone(self.audio.future)
        self.prepare.assert_called_once()
        self.active.poll(NOW + 5)
        self.assertEqual(self.prepare.call_count, 2)
        alerts.play.assert_not_called()
        self.active.poll(NOW + 6)
        # Same words, same IDs and a fresh attempt now on disk. Only the gate
        # for the failed submission can rule out this late invocation.
        self.assertEqual(set(self.active.attempting), self.keys)
        self.assertIs(late(*args), alerts.NOT_STARTED)
        self.active.poll(NOW + 7)
        self.active.poll(NOW + 8)
        self.assertEqual(alerts.play.call_count, 2)
        self.assertEqual(set(self.active.called), self.keys)
        self.assertFalse(self.active.pending)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_dismissal_after_prevention_leaves_only_the_other_call(self):
        self.prevent()
        alerts.write_private(self.active.dismissed_file, {self.cards()[0]["key"]: NOW + 3})
        post(self.db, message=card(2, question="Other request?"))
        for step in (4, 5, 6, 7):
            self.active.poll(NOW + step)
        self.assertEqual([c.args[0]["question"] for c in self.prepare.call_args_list],
                         ["Pick one?", "Other request?"])
        self.assertTrue(self.keys.isdisjoint(self.active.called))
        self.assertEqual(alerts.play.call_count, 2)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_callback_claimed_before_submit_raised_stays_single(self):
        callback, *args = self.submit_after_start()
        self.assertIsNone(self.audio.future.result(timeout=0))
        self.assertIs(callback(*args), alerts.NOT_STARTED)
        with mock.patch.object(self.audio.future, "done", return_value=False):
            self.active.poll(NOW + 4)
            self.assertIsNotNone(self.audio.folder)
            self.assertEqual(set(self.active.attempting), self.keys)
        for step in (5, 6, 7):
            self.active.poll(NOW + step)
        self.assertEqual(set(self.active.called), self.keys)
        self.assertFalse(self.active.pending)
        self.prepare.assert_called_once()
        self.assertEqual(alerts.play.call_count, 2)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_lost_handle_preserves_proven_pre_chime_privacy_cancellation(self):
        present = self.audio.caller.present

        def reclassified(*args):
            prompt(self.db, 1, thread=SESSION, secret=True)
            return present(*args)

        with mock.patch.object(self.audio.caller, "present", side_effect=reclassified):
            self.submit_after_start()
        self.assertIs(self.audio.future.result(timeout=0), alerts.NOT_STARTED)
        self.active.shutdown()
        saved = alerts.read_state(self.active.state_file)
        self.assertFalse(saved["attempting"])
        self.assertEqual(set(saved["pending"]), self.keys)
        self.assertTrue(self.keys.issubset(saved["private"]))
        self.db.execute("update projection_thread_messages set created_at='2025-01-01'")
        self.db.commit()
        again = self.watcher()
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        again.poll(NOW + 5)
        self.assertEqual([i["question"] for i in self.calls], [alerts.GENERIC_PROMPT])
        alerts.play.assert_not_called()
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_lost_handle_and_speech_error_after_chime_do_not_replay_on_restart(self):
        alerts.play.side_effect = [None, OSError("speech")]
        self.submit_after_start()
        with self.assertRaises(OSError):
            self.audio.future.result(timeout=0)
        self.active.shutdown()
        self.assertEqual(set(alerts.read_state(self.active.state_file)["attempting"]), self.keys)
        again = self.watcher()
        again.poll(NOW + 4)
        again.poll(NOW + 5)
        self.assertFalse(self.calls)
        self.assertFalse(again.pending)
        self.assertEqual(alerts.play.call_count, 2)
        self.assertFalse(alerts.subprocess.mock_calls)


class Recovery(Case):
    def test_long_route_labels_escape_distinctly_and_stale_flag_recovers(self):
        prefix = "Long  name " * 40
        first = dict(Feed.entry, channelName=prefix + "A", channelThread='a"b\nc')
        second = dict(first, number=2, channelName=prefix + "B", channelThread='a"b\\nc')
        source = alerts.FeedSource(self.feed([first, second]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        cards = self.cards()
        self.assertEqual([c["channel"] for c in cards], [prefix + "A", prefix + "B"])
        self.assertNotEqual(cards[0]["thread"], cards[1]["thread"])
        self.assertNotIn("\n", cards[0]["thread"])
        self.assertFalse(any(c["stale"] for c in cards))
        self.feed([], updated="2027-01-15T08:00:00Z")
        watcher.poll(NOW + 1)
        self.assertTrue(all(c["stale"] for c in self.cards()))
        self.feed([first, second])
        watcher.poll(NOW + 2)
        self.assertEqual(self.cards(), cards)

    def test_shutdown_preserves_only_definite_pre_chime_cancellation(self):
        isolate_outputs(self)
        source = alerts.FeedSource(self.feed([]))
        caller = alerts.Caller(log=self.logs.append)
        stopping = mock.Mock(return_value=False)
        audio = alerts.AudioSlot(caller, stopping)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
        with mock.patch.object(caller, "prepare", return_value=1):
            watcher.poll(NOW)
            self.feed([Feed.entry])
            watcher.poll(NOW + 1)
            watcher.poll(NOW + 2)
            self.assertEqual(audio.future.result(), 1)
            stopping.return_value = True
            watcher.poll(NOW + 3)
            self.assertTrue(alerts.read_state(watcher.state_file)["attempting"])
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            watcher.shutdown()
            self.assertTrue(audio.pool.closed)
            alerts.play.assert_not_called()
            self.assertFalse(alerts.subprocess.mock_calls)
        saved = alerts.read_state(watcher.state_file)
        self.assertFalse(saved["attempting"])
        self.assertTrue(saved["pending"])
        again = self.watcher(source)
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        again.poll(NOW + 5)
        self.assertEqual(len(self.calls), 1)

    def test_dismissal_during_final_read_blocks_sound_even_before_next_poll(self):
        isolate_outputs(self)
        source = alerts.FeedSource(self.feed([]))
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
        inspect = alerts.inspect_source

        def late_dismissal(*args):
            rows, state = inspect(*args)
            alerts.write_private(watcher.dismissed_file, {rows[0]["key"]: NOW + 3})
            return rows, state

        with mock.patch.object(alerts.time, "time", return_value=NOW + 3), \
                mock.patch.object(caller, "prepare", return_value=1), \
                mock.patch.object(alerts, "inspect_source", side_effect=late_dismissal) as final_read:
            watcher.poll(NOW)
            self.feed([Feed.entry])
            watcher.poll(NOW + 1)
            watcher.poll(NOW + 2)
            self.assertEqual(audio.future.result(), 1)
            watcher.poll(NOW + 3)
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            final_read.assert_called_once()
            watcher.shutdown()
            alerts.play.assert_not_called()
            self.assertFalse(alerts.subprocess.mock_calls)
        again = self.watcher(source)
        again.poll(NOW + 4)
        again.poll(NOW + 5)
        self.assertEqual((self.cards(), self.calls), ([], []))

    def test_shutdown_with_uncertain_audio_never_replays(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: One?")
        watcher.poll(NOW + 1)
        watcher.audio = mock.Mock(playing=False)
        watcher.audio.select.side_effect = lambda ready, defer: ready[0]
        watcher.audio.close.return_value = None
        watcher.poll(NOW + 2)
        watcher.shutdown()
        self.assertTrue(alerts.read_state(watcher.state_file)["attempting"])
        again = self.watcher()
        again.poll(NOW + 3)
        again.poll(NOW + 4)
        self.assertFalse(self.calls)
        self.assertFalse(again.pending)

    def test_corrupt_state_and_bad_timestamps_are_never_replaced(self):
        path = self.watcher().state_file
        for raw in ("{", "[]", '{"called":[],"dismissed":{}}',
                    '{"called":{"a":true},"dismissed":{}}', '{"called":{},"dismissed":{"a":NaN}}',
                    '{"called":{},"dismissed":{},"pending":{"a":"bad"}}'):
            with open(path, "w") as out:
                out.write(raw)
            with self.assertRaises(alerts.StateError):
                self.watcher().poll(NOW)
            with open(path) as saved:
                self.assertEqual(saved.read(), raw)

    def test_corrupt_ui_file_blocks_poll_before_writes(self):
        watcher = self.watcher()
        alerts.write_private(watcher.dismissed_file, {"invalid": False})
        with self.assertRaises(alerts.StateError):
            watcher.poll(NOW)
        self.assertFalse(os.path.exists(watcher.state_file))
        with open(watcher.dismissed_file) as saved:
            self.assertEqual(json.load(saved), {"invalid": False})

    def test_capacity_stops_before_overwriting_a_dismissal(self):
        watcher = self.watcher()
        say(self.db, "INKHOP ASK a: One?\nINKHOP ASK b: Two?")
        watcher.poll(NOW)
        first, second = [i["key"] for i in self.cards()]
        alerts.write_private(watcher.dismissed_file, {first: NOW, second: NOW})
        previous = alerts.read_state(watcher.state_file)
        with mock.patch.object(alerts, "MAX_MARKS", 1), self.assertRaises(alerts.StateError):
            watcher.poll(NOW + 1)
        self.assertEqual(alerts.read_state(watcher.state_file), previous)
        self.assertEqual(alerts.read_times(watcher.dismissed_file), {first: NOW, second: NOW})

    def test_expired_history_does_not_hide_new_request(self):
        source = alerts.FeedSource(self.feed([Feed.entry]))
        key = source.read(NOW)[0]["key"]
        path = self.watcher(source).state_file
        old = {key: NOW - alerts.KEEP}
        alerts.write_private(path, {"called": old, "dismissed": old})
        watcher = self.watcher(source)
        alerts.write_private(watcher.dismissed_file, old)
        self.feed([])
        watcher.poll(NOW - 1)
        self.feed([Feed.entry])
        watcher.poll(NOW)
        watcher.poll(NOW + 1)
        self.assertEqual([i["key"] for i in self.calls], [key])
        self.assertEqual(len(self.cards()), 1)

    def test_active_dismissal_survives_expiry_of_original_receipt(self):
        source = alerts.FeedSource(self.feed([Feed.entry]))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        key = self.cards()[0]["key"]
        alerts.write_private(watcher.dismissed_file, {key: NOW})
        watcher.poll(NOW + 1)
        for day in range(1, 10):
            now = NOW + day * 86400
            fresh = datetime.fromtimestamp(now, timezone.utc).isoformat()
            self.feed([Feed.entry, dict(Feed.entry, number=2)], updated=fresh)
            watcher.poll(now)
            self.assertEqual(len(self.cards()), 1)
            self.assertNotEqual(self.cards()[0]["key"], key)
        self.assertEqual(len(self.calls), 1)

    def test_restart_recovers_only_pending_not_offline_or_attempted(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK one: One?\nINKHOP ASK two: Two?")
        watcher.poll(NOW + 1)
        say(self.db, "INKHOP ASK three: Offline?")
        again = self.watcher()
        again.poll(NOW + 2)
        self.assertEqual(self.calls, [])
        again.poll(NOW + 3)
        saved = alerts.read_state(again.state_file)
        self.assertEqual(len(saved["pending"]), 1)
        saved["attempting"] = {self.calls[0]["key"]: NOW + 3}
        alerts.write_private(again.state_file, saved)
        last = self.watcher()
        for step in (4, 5, 6):
            last.poll(NOW + step)
        self.assertEqual([i["question"] for i in self.calls], ["One?", "Two?"])
        self.assertTrue(any("interrupted" in line for line in self.logs))

    def test_first_read_failure_does_not_swallow_new_arrivals(self):
        source = alerts.FeedSource(self.feed([], updated="2027-01-15T08:00:00Z"))
        watcher = self.watcher(source)
        watcher.poll(NOW)
        self.feed([Feed.entry, dict(Feed.entry, number=2, at="2027-01-15T10:00:01Z")])
        watcher.poll(NOW + 2)
        self.assertEqual(self.calls, [])
        watcher.poll(NOW + 3)
        self.assertEqual([i["key"] for i in self.calls], [self.cards()[1]["key"]])

    def test_launch_failure_retries_without_another_sound(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: One?")
        app = alerts.CardApp.for_watcher(watcher, False)
        self.addCleanup(app.close)
        with mock.patch.object(alerts.os.path, "isfile", return_value=True), \
                mock.patch.object(alerts.os, "access", return_value=True), \
                mock.patch.object(alerts.subprocess, "run", side_effect=[OSError(), mock.Mock()]) as launch:
            for step in (1, 2):
                watcher.poll(NOW + step)
                app.keep()
        self.assertEqual(launch.call_count, 2)
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(any("window failed" in line for line in self.logs))

    def test_busy_audio_keeps_updating_cards_without_queuing_other_sounds(self):
        isolate_outputs(self)
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state,
                                 caller, self.logs.append, audio=audio)
        with mock.patch.object(audio.pool, "submit") as submit:
            # Hold preparation pending without invoking the submitted callable.
            submit.return_value.done.return_value = False
            watcher.poll(NOW)
            say(self.db, "INKHOP ASK a: First?")
            watcher.poll(NOW + 1)
            watcher.poll(NOW + 2)
            say(self.db, "INKHOP DONE a\nINKHOP ASK b: Next?\nINKHOP COMPLETE c: Finished.")
            watcher.poll(NOW + 3)
            watcher.poll(NOW + 4)
            self.assertEqual(submit.call_count, 1)
            self.assertIs(audio.future, submit.return_value)
            self.assertEqual(submit.call_args.args[1], caller.prepare)  # guarded operation
            self.assertFalse(watcher.attempting)
            self.assertEqual([c["question"] for c in self.cards()], ["Next?", "Finished."])
            self.assertEqual(list(watcher.pending), [self.cards()[0]["key"]])
            watcher.shutdown()
            submit.return_value.result.assert_not_called()
            self.assertIsNone(audio.future)
            alerts.play.assert_not_called()
            self.assertFalse(alerts.subprocess.mock_calls)

    def test_failed_preflight_retries_but_playback_error_never_replays(self):
        isolate_outputs(self)
        source = alerts.FeedSource(self.feed([]))
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)
        present = caller.present

        def fail_first_check(item, path, seconds, current):
            if dispatch.call_count == 1:
                current = mock.Mock(side_effect=alerts.SourceError("busy"))
            return present(item, path, seconds, current)

        alerts.play.side_effect = [None, OSError("audio")]
        with mock.patch.object(alerts.time, "time", return_value=NOW), \
                mock.patch.object(caller, "prepare", return_value=1), \
                mock.patch.object(caller, "present", side_effect=fail_first_check) as dispatch:
            watcher.poll(NOW)
            self.feed([Feed.entry])
            watcher.poll(NOW + 1)
            watcher.poll(NOW + 2)
            self.assertEqual(audio.future.result(), 1)
            watcher.poll(NOW + 3)
            self.assertIs(audio.future.result(), alerts.NOT_STARTED)
            alerts.play.assert_not_called()
            watcher.poll(NOW + 4)
            self.assertTrue(watcher.pending)
            self.assertIsNone(audio.future)
            watcher.poll(NOW + 5)
            self.assertEqual(audio.future.result(), 1)
            watcher.poll(NOW + 6)
            with self.assertRaises(OSError):
                audio.future.result()
            watcher.poll(NOW + 7)
            self.assertFalse(watcher.pending)
            self.assertFalse(watcher.attempting)
            self.assertEqual(dispatch.call_count, 2)
            self.assertEqual(alerts.play.call_count, 2)
            self.assertFalse(alerts.subprocess.mock_calls)
            self.assertTrue(any("Playback failed" in line for line in self.logs))
            again = self.watcher(source)
            again.poll(NOW + 8)
            again.poll(NOW + 9)
            self.assertEqual(self.calls, [])

    def test_audio_slot_discards_stale_words_and_rechecks_after_chime(self):
        isolate_outputs(self)
        source = alerts.FeedSource(self.feed([]))
        caller = alerts.Caller(log=self.logs.append)
        audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(audio.close)
        self.assertIsInstance(audio.pool, InlineExecutor)
        watcher = alerts.Watcher([source], self.state, caller, self.logs.append, audio=audio)

        def chime(path, seconds):
            self.feed([])  # closed before speech

        alerts.play.side_effect = chime
        with mock.patch.object(alerts.time, "time", return_value=NOW), \
                mock.patch.object(caller, "prepare", return_value=1) as prepare:
            watcher.poll(NOW)
            self.feed([Feed.entry])
            watcher.poll(NOW + 1)
            watcher.poll(NOW + 2)
            self.assertEqual(audio.future.result(), 1)
            self.feed([dict(Feed.entry, question="Updated?")])
            watcher.poll(NOW + 3)
            self.assertEqual(self.cards()[0]["question"], "Updated?")
            self.assertTrue(watcher.pending)
            self.assertEqual(audio.future.result(), 1)
            self.assertEqual(prepare.call_args[0][0]["question"], "Updated?")
            alerts.play.assert_not_called()
            watcher.poll(NOW + 4)
            self.assertIsNone(audio.future.result())
            watcher.poll(NOW + 5)
            self.assertEqual(prepare.call_count, 2)
            self.assertEqual(alerts.play.call_count, 1)
            self.assertTrue(alerts.play.call_args[0][0].endswith(".aiff"))
            self.assertFalse(alerts.subprocess.mock_calls)
            self.assertEqual(self.cards(), [])
            self.assertFalse(watcher.pending)
            self.assertFalse(watcher.attempting)


class PlaybackFairness(Case):
    def setUp(self):
        isolate_outputs(self)
        super().setUp()
        clock = mock.patch.object(alerts, "time", mock.Mock())
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.local = alerts.DatabaseSource(self.path)
        self.remote = alerts.FeedSource(self.feed([]))
        caller = alerts.Caller(log=self.logs.append)
        preparation = mock.patch.object(caller, "prepare", return_value=1)
        self.prepare = preparation.start()
        self.addCleanup(preparation.stop)
        self.audio = alerts.AudioSlot(caller, lambda: False)
        self.addCleanup(self.audio.close)
        self.assertIsInstance(self.audio.pool, InlineExecutor)
        self.active = alerts.Watcher([self.local, self.remote], self.state, caller,
                                     self.logs.append, audio=self.audio)
        self.played = []
        alerts.play.side_effect = lambda path, seconds: self.played.append(
            (self.audio.prepared[0], "chime" if path.endswith(".aiff") else "speech"))
        self.poll(0)

    def poll(self, *steps):
        for step in steps:
            self.clock.time.return_value = NOW + step
            self.active.poll(NOW + step)
        self.assertFalse(alerts.subprocess.mock_calls)

    def test_two_failing_final_reads_yield_to_feed_then_recover_independently(self):
        post(self.db, message=card(1, question="First?"))
        post(self.db, message=card(2, question="Second?"))
        self.feed([dict(Feed.entry, switchLink="openbot://chat/local/agent-2")],
                  completions=[Completions.job])
        self.poll(1)
        first, second, feed, job = self.cards()
        a, b, good = (c["key"] for c in (first, second, feed))
        self.assertEqual(feed["link"], "openbot://chat/local/agent-2")
        self.assertTrue(job["completion"])
        original = self.active.inspect_playback
        failures = []

        def fail_local(source):
            if source is self.local:
                failures.append(self.audio.prepared[0])
                raise alerts.SourceError("busy only at playback")
            return original(source)

        with mock.patch.object(self.active, "inspect_playback", side_effect=fail_local):
            self.poll(2, 3, 4, 5)
            self.assertEqual(failures, [a, b])
            self.assertFalse(self.played)
            self.poll(6, 7)
            self.assertEqual(failures, [a, b])
            self.assertEqual(self.played, [(good, "chime"), (good, "speech")])
            self.poll(8, 9, 10, 11, 12, 13, 14, 10 + alerts.SOUND_RETRY - 1)
            self.assertEqual(failures, [a, b, a, b])
            self.assertEqual(self.prepare.call_count, 5)
            self.assertIsNone(self.audio.future)
            self.assertEqual(self.cards(), [first, second, feed, job])
        saved = alerts.read_state(self.active.state_file)
        self.assertEqual(set(saved["called"]), {good})
        self.assertEqual(len(saved["pending"]), 4)  # two requests with one alias each
        self.assertFalse(saved["attempting"])
        self.assertFalse(saved["dismissed"])

        # A cross arrives during the first recovered check. The second row
        # keeps its own deadline, route and eligibility.
        due = 10 + alerts.SOUND_RETRY
        self.poll(due)
        self.assertEqual(self.audio.prepared[0], a)

        def dismiss_first(source):
            result = original(source)
            alerts.write_private(self.active.dismissed_file, {a: NOW + due + 1})
            return result

        with mock.patch.object(self.active, "inspect_playback", side_effect=dismiss_first):
            self.poll(due + 1)
            self.assertIs(self.audio.future.result(timeout=0), alerts.NOT_STARTED)
        self.poll(due + 2, due + 3, due + 4, due + 60)
        self.assertEqual(self.cards(), [second, feed, job])
        self.assertEqual(self.played, [(good, "chime"), (good, "speech"), (b, "chime"), (b, "speech")])
        self.assertEqual(set(alerts.by_key(self.active.dismissed)), {a})
        self.assertFalse(self.active.pending)
        self.assertFalse(self.active.retry_after)
        self.assertNotIn(a, self.active.called)
        self.assertNotIn(job["key"], self.active.called)

    def test_expired_pending_id_starts_with_two_reads_and_a_fresh_retry_budget(self):
        self.feed([Feed.entry])
        later = 4 + alerts.KEEP
        with mock.patch.object(self.active, "inspect_playback", side_effect=alerts.SourceError("busy")):
            self.poll(1, 2, 3, 4)
            self.assertTrue(self.active.retry_after)
            self.feed([Feed.entry], updated=datetime.fromtimestamp(NOW + later, timezone.utc).isoformat())
            self.poll(later)
            self.assertFalse(self.active.retry_after)
            self.assertIsNone(self.audio.future)
            self.poll(later + 1, later + 2, later + 3)
            self.assertIsNone(self.audio.future)
            self.assertFalse(self.played)
        self.poll(later + 4, later + 5, later + 6)
        key = self.cards()[0]["key"]
        self.assertEqual(self.played, [(key, "chime"), (key, "speech")])
        self.assertFalse(self.active.pending)

    def test_unsettled_dispatch_survives_history_expiry_without_replay(self):
        self.feed([Feed.entry])
        self.poll(1, 2, 3)
        key = self.cards()[0]["key"]
        later = 3 + alerts.KEEP
        self.feed([Feed.entry], updated=datetime.fromtimestamp(NOW + later, timezone.utc).isoformat())
        with mock.patch.object(self.audio.future, "done", return_value=False):
            self.poll(later)
            self.assertEqual(set(alerts.read_state(self.active.state_file)["attempting"]), {key})
            self.assertFalse(self.active.retry_after)
        self.poll(later + 1, later + 2, later + 3)
        self.prepare.assert_called_once()
        self.assertEqual(self.played, [(key, "chime"), (key, "speech")])
        self.assertEqual(set(self.active.called), {key})
        self.assertFalse(self.active.attempting)


class Sound(unittest.TestCase):
    item = {"caller": "Writer in #launch", "needs": "answer", "question": "Ready? [[volm 1]] $(whoami)"}

    def fake_run(self, fail_kokoro):
        def run(command, **kwargs):
            self.commands.append((command, kwargs))
            if fail_kokoro and command[0] != "/usr/bin/say":
                raise OSError("no kokoro")
        return run

    def setUp(self):
        self.commands = []

    def test_silent_touches_nothing(self):
        with mock.patch.object(alerts, "play") as play, mock.patch.object(alerts.subprocess, "run") as run:
            alerts.Caller(silent=True)(self.item)
        play.assert_not_called()
        run.assert_not_called()

    def test_kokoro_falls_back_to_mac_voice_without_shell(self):
        logs = []
        with mock.patch.object(alerts, "play") as play, mock.patch.object(alerts, "wave_seconds", return_value=1.0), \
                mock.patch.object(alerts.subprocess, "run", side_effect=self.fake_run(True)):
            alerts.Caller(voice="kokoro", kokoro_dir="/nowhere", log=logs.append)(self.item)
        command, options = self.commands[-1]
        self.assertEqual(command[0], "/usr/bin/say")
        self.assertNotIn("-f", command)
        self.assertNotIn("shell", options)
        self.assertNotIn(b"[[", options["input"])
        self.assertIn(b"$(whoami)", options["input"])           # plain words on standard input, never run
        self.assertNotIn("$(whoami)", " ".join(command))
        self.assertEqual(play.call_count, 2)                    # one chime, one speech
        self.assertEqual(len(logs), 1)

    def test_long_speech_is_replaced_by_a_short_line(self):
        with mock.patch.object(alerts, "play") as play, \
                mock.patch.object(alerts, "wave_seconds", side_effect=[45.0, 6.0]), \
                mock.patch.object(alerts.subprocess, "run", side_effect=self.fake_run(False)):
            alerts.Caller()(self.item)
        self.assertIn(b"question is long", self.commands[-1][1]["input"])
        self.assertEqual(play.call_args[0][1], 6.3)


class SingleWatcher(unittest.TestCase):
    def test_second_lock_fails_and_stop_is_quiet_when_off(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            first = alerts.lock(folder)
            self.assertIsNotNone(first)
            self.assertIsNone(alerts.lock(folder))
            first.close()
            self.assertEqual(alerts.stop(folder, wait=0), 0)

    def test_stop_asks_only_the_current_run_and_signals_nothing(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(alerts.os, "kill") as kill, \
                mock.patch("builtins.print"):
            running = alerts.lock(folder)
            running.write("token-now")
            running.flush()
            self.assertEqual(alerts.stop(folder, wait=0), 1)     # still running is reported
            self.assertTrue(alerts.requested(folder, "token-now"))
            self.assertFalse(alerts.requested(folder, "token-next"))
            running.close()
            kill.assert_not_called()

    def test_other_folders_keep_their_permissions(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(alerts.os, "chmod") as chmod:
            alerts.private_dir(folder)
            chmod.assert_not_called()
        self.assertNotIn("--state-dir", alerts.parser().format_help())


class Opened(Case):
    """A card leaves once its reader has been there. That is never an answer."""
    ask = "INKHOP ASK a: Pick one?"
    done = "INKHOP COMPLETE job: Draft ready."
    later = "2027-01-15T09:30:00.000Z"

    def setUp(self):
        super().setUp()
        self.db.executescript("""
            create table projection_channel_reads(channel_id, member_id, through_sequence);
            create table projection_thread_reads(thread_id, member_id, through_message_id, updated_at);
        """)

    def read_channel(self, sequence, member="member-1", channel_id="channel-1"):
        self.db.execute("delete from projection_channel_reads where channel_id=? and member_id=?",
                        (channel_id, member))
        self.db.execute("insert into projection_channel_reads values (?,?,?)", (channel_id, member, sequence))
        self.db.commit()

    def read_chat(self, message_id, member="member-1", thread=MAIN):
        self.db.execute("delete from projection_thread_reads where thread_id=? and member_id=?", (thread, member))
        self.db.execute("insert into projection_thread_reads values (?,?,?,?)", (thread, member, message_id, AT))
        self.db.commit()

    def shown(self):
        return sorted((i["question"], i["opened"]) for i in self.cards())

    def test_reading_a_channel_ends_the_result_and_keeps_the_question(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.ask)
        post(self.db, self.done)
        watcher.poll(NOW + 1)
        self.assertEqual(self.shown(), [("Draft ready.", False), ("Pick one?", False)])
        self.read_channel(0)
        watcher.poll(NOW + 2)
        self.assertEqual(self.shown(), [("Draft ready.", False), ("Pick one?", True)])
        self.read_channel(1)
        watcher.poll(NOW + 3)
        self.assertEqual(self.shown(), [("Pick one?", True)])
        post(self.db, "INKHOP DONE a")
        watcher.poll(NOW + 4)
        self.assertEqual(self.cards(), [])

    def test_reading_a_chat_counts_only_up_to_that_message(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, self.done)
        self.read_chat("m0")
        say(self.db, "INKHOP COMPLETE next: Second draft.", at=self.later)
        watcher.poll(NOW + 1)
        self.assertEqual(self.shown(), [("Second draft.", False)])
        self.read_chat("m1")
        watcher.poll(NOW + 2)
        self.assertEqual(self.cards(), [])

    def test_mark_unread_brings_a_read_card_back(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, "Hello")
        post(self.db, self.done)
        self.read_channel(1)
        watcher.poll(NOW + 1)
        self.assertEqual(self.cards(), [])
        self.read_channel(0)
        watcher.poll(NOW + 2)
        self.assertEqual(self.shown(), [("Draft ready.", False)])

    def test_marks_of_two_identities_prove_nothing(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.done)
        self.read_channel(0, member="local")
        self.read_channel(0)                     # nothing shows that this is the signed-out reader
        watcher.poll(NOW + 1)
        self.assertEqual(self.shown(), [("Draft ready.", False)])
        self.read_channel(0, member="member-2")
        watcher.poll(NOW + 2)
        self.assertEqual(self.shown(), [("Draft ready.", False)])

    def test_signed_out_marks_alone_count(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.done)
        self.read_channel(0, member="local")
        watcher.poll(NOW + 1)
        self.assertEqual(self.cards(), [])

    def test_a_tied_time_is_ordered_by_the_message_order(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, self.done)
        say(self.db, "INKHOP COMPLETE next: Second draft.")        # the same time, one place later
        self.read_chat("m0")
        watcher.poll(NOW + 1)
        self.assertEqual(self.shown(), [("Second draft.", False)])

    def test_an_uncertain_boundary_leaves_the_chat_mark_unapplied(self):
        for change in ("set message_id='m0'", "set ordinal=0"):      # the same ID, or the same place, twice
            with self.subTest(change=change):
                self.db.execute("delete from projection_thread_messages")
                say(self.db, self.done)
                say(self.db, "Hello")
                self.db.execute("update projection_thread_messages " + change + " where message_id='m1'")
                self.read_chat("m0")
                item, = self.items()
                self.assertFalse(item["opened"])

    def test_a_card_for_a_manual_choice_is_never_opened_by_a_read_mark(self):
        channel(self.db, "orphan", name="draft", parentChannelId="gone")
        post(self.db, self.ask, channel_id="orphan")
        self.read_channel(0, channel_id="orphan")
        item, = self.items()
        self.assertFalse(item["opened"])

    def test_visit_history_over_a_state_limit_is_ignored_and_delivery_goes_on(self):
        for limit, value in (("MAX_MARKS", 3), ("STATE_SPARE", alerts.STATE_BYTES)):
            with self.subTest(limit=limit):
                tables = {"opened": {"kept": NOW}, "dismissed": {"closed": NOW}, "imported": {}}
                before = json.loads(json.dumps(tables))
                with mock.patch.object(alerts, limit, value):
                    self.assertFalse(alerts.restore_marks(tables, {}, NOW, {"a": NOW, "b": NOW, "c": NOW}))
                self.assertEqual(tables, before)
        watcher = self.watcher()
        watcher.poll(NOW)
        alerts.write_private(watcher.opened_file, {"kept": NOW})
        watcher.poll(NOW + 1)
        alerts.write_private(watcher.opened_file, {"a": NOW, "b": NOW, "c": NOW})
        post(self.db, self.ask)
        with mock.patch.object(alerts, "MAX_MARKS", 3):
            for step in (2, 3, 4):
                watcher.poll(NOW + step)
        self.assertEqual(self.shown(), [("Pick one?", False)])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(list(alerts.read_state(watcher.state_file)["opened"]), ["kept"])
        self.assertEqual(sum("Visit history" in line for line in self.logs), 1)

    def test_openbot_without_read_marks_still_shows_every_card(self):
        self.db.executescript("drop table projection_channel_reads; drop table projection_thread_reads;")
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.done)
        watcher.poll(NOW + 1)
        self.assertEqual(self.shown(), [("Draft ready.", False)])

    def test_feed_flag_is_a_strict_boolean_on_questions_and_results(self):
        publish = FeedSnapshots.publish
        first, second, job = FeedSnapshots.first, FeedSnapshots.second, Completions.job
        rows = publish(self, [first, dict(second, opened=True)], completions=[dict(job, opened=True)]).read(NOW)
        self.assertEqual([row["opened"] for row in rows], [False, True, True])
        for value in (0, 1, None, "true", [], {}):
            with self.subTest(question=value), self.assertRaises(alerts.SourceError):
                publish(self, [first, dict(second, opened=value)]).read(NOW)
            with self.subTest(result=value), self.assertRaises(alerts.SourceError):
                publish(self, [first], completions=[dict(job, opened=value)]).read(NOW)

    def test_a_click_hides_the_result_keeps_the_question_and_its_only_call(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.ask)
        post(self.db, self.done)
        watcher.poll(NOW + 1)
        self.assertNotIn("opened", json.loads(pathlib.Path(watcher.state_file).read_text()))
        alerts.write_private(watcher.opened_file, {i["key"]: NOW + 1 for i in self.cards()})
        for step in (2, 3, 4):
            watcher.poll(NOW + step)
        self.assertEqual(self.shown(), [("Pick one?", True)])
        self.assertEqual([i["question"] for i in self.calls], ["Pick one?"])
        self.assertEqual(len(alerts.read_state(watcher.state_file)["opened"]), 2)
        self.assertFalse(alerts.read_state(watcher.state_file)["dismissed"])

    def test_an_opened_result_stays_away_after_a_restart_and_a_long_pause(self):
        post(self.db, self.done, at="2027-01-20T09:00:00.000Z")
        start = datetime(2027, 1, 20, 10, 0, tzinfo=timezone.utc).timestamp()
        watcher = self.watcher()
        watcher.poll(start)
        card, = self.cards()
        alerts.write_private(watcher.opened_file, {card["key"]: start})
        watcher.poll(start + 1)
        self.assertEqual(self.cards(), [])
        os.remove(watcher.opened_file)
        again = self.watcher()
        again.poll(start + 6 * 86400)
        self.assertEqual(self.cards(), [])
        self.assertIn(card["key"], alerts.read_state(again.state_file)["opened"])

    def test_a_damaged_click_file_never_stops_cards_or_calls(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        with open(watcher.opened_file, "w") as handle:
            handle.write("{")
        post(self.db, self.ask)
        for step in (1, 2, 3):
            watcher.poll(NOW + step)
        self.assertEqual(self.shown(), [("Pick one?", False)])
        self.assertEqual(len(self.calls), 1)

    def test_the_card_window_gets_the_click_file_last(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, self.done)
        watcher.poll(NOW + 1)
        app = alerts.CardApp.for_watcher(watcher, False)
        self.addCleanup(app.close)
        with mock.patch.object(alerts.os.path, "isfile", return_value=True), \
                mock.patch.object(alerts.os, "access", return_value=True), \
                mock.patch.object(alerts.subprocess, "run") as launch:
            app.keep()
        words, = launch.call_args.args
        self.assertEqual(words, ["/usr/bin/open", "-n", "-g", alerts.APP_PATH, "--args", watcher.cards_file,
                                 watcher.dismissed_file, alerts.SAMPLES,
                                 os.path.join(self.state, "alive.json"), watcher.opened_file])


class RouteProof(Case):
    """What the card window needs to know before it may press anything in OpenBot."""

    def written(self, *sources):
        watcher = self.watcher(*sources)
        watcher.poll(NOW)
        watcher.poll(NOW + 1)
        return [(card["serverName"], card["own"], card["threadUnique"]) for card in self.cards()]

    def thread(self, thread_id, title, parent="channel-1"):
        channel(self.db, thread_id, name=title, parentChannelId=parent)

    def test_database_cards_are_from_this_mac(self):
        post(self.db, "INKHOP ASK a: Pick one?")
        self.assertEqual(self.written(), [("Local", True, False)])     # no thread, so no thread title

    def test_a_thread_title_counts_as_unique_only_when_no_other_thread_has_it(self):
        self.thread("thread-1", "Plan")
        post(self.db, "INKHOP ASK a: Pick one?", channel_id="thread-1")
        self.assertEqual([row["threadUnique"] for row in self.items()], [True])
        self.thread("thread-2", " Plan ")                 # spacing does not make it another title
        self.assertEqual([row["threadUnique"] for row in self.items()], [False])

    def test_the_same_title_in_another_channel_does_not_count(self):
        channel(self.db, "channel-2", name="other")
        self.thread("thread-1", "Plan")
        self.thread("thread-2", "Plan", parent="channel-2")
        post(self.db, "INKHOP ASK a: Pick one?", channel_id="thread-1")
        self.assertEqual([row["threadUnique"] for row in self.items()], [True])

    def test_a_channel_name_counts_as_unique_only_when_no_other_channel_has_it(self):
        self.thread("thread-1", "Plan")
        post(self.db, "INKHOP ASK a: Pick one?", channel_id="thread-1")
        self.assertEqual([row["channelUnique"] for row in self.items()], [True])
        name = self.items()[0]["channel"]
        channel(self.db, "channel-9", name=name)
        self.assertEqual([row["channelUnique"] for row in self.items()], [False])

    def test_two_unicode_spellings_of_one_channel_name_are_not_unique(self):
        post(self.db, "INKHOP ASK a: Pick one?")
        self.db.execute("delete from projection_channels where channel_id = 'channel-1'")
        channel(self.db, "channel-1", name="Caf\u00e9")
        self.assertEqual([row["channelUnique"] for row in self.items()], [True])
        channel(self.db, "channel-9", name="Cafe\u0301")
        self.assertEqual([row["channelUnique"] for row in self.items()], [False])

    def test_the_feed_says_whether_a_channel_name_is_unique(self):
        strict = dict(Feed.entry, identity="request-v1:" + "a" * 64)
        for sent, kept in ((True, True), (False, False), (None, False)):
            entry = dict(strict) if sent is None else dict(strict, channelUnique=sent)
            rows = alerts._feed_rows([entry], strict=True)
            self.assertIs(list(rows.values() if isinstance(rows, dict) else rows)[0]["channelUnique"], kept)
        with self.assertRaises(ValueError):
            alerts._feed_rows([dict(strict, channelUnique="yes")], strict=True)

    def sidebar(self, layout=None, pins=None):
        for name, data in (("layout", layout), ("pins", pins)):
            with open(os.path.join(os.path.dirname(alerts.DatabaseSource(self.path).path),
                                   "openbot-sidebar-%s-v1.json" % name), "w", encoding="utf-8") as handle:
                handle.write(data if isinstance(data, str) else json.dumps(data))

    def ways(self):
        return [(row["folders"], row["pinned"]) for row in self.items()]

    def test_database_cards_carry_their_folders_and_pin(self):
        post(self.db, "INKHOP ASK a: Pick one?")
        self.assertEqual(self.ways(), [([], False)])      # no sidebar files
        layout = {"sections": [{"id": "s1", "name": "Outer"}, {"id": "s2", "name": "Inner", "parentId": "s1"}],
                  "agentAssignments": {"channel-1": "s2"}}
        self.sidebar(layout, {"members": {"owner": {"items": [{"kind": "agent", "id": "channel-1"}]}}})
        self.assertEqual(self.ways(), [(["Outer", "Inner"], False)])
        self.sidebar(layout, {"members": {"owner": {"items": [{"kind": "channel", "id": "channel-1"}],
                                                    "folderItems": []}}})
        self.assertEqual(self.ways(), [(["Outer", "Inner"], True)])
        watcher = self.watcher()
        watcher.poll(NOW)
        watcher.poll(NOW + 1)
        self.assertEqual([(card["folders"], card["pinned"]) for card in self.cards()], [(["Outer", "Inner"], True)])
        channel(self.db, "channel-9", name=self.items()[0]["channel"])
        self.assertEqual(self.ways(), [([], False)])      # two channels of this name: no way to either

    def test_broken_sidebar_files_give_no_way_and_no_failure(self):
        post(self.db, "INKHOP ASK a: Pick one?")
        loop = {"sections": [{"id": "s1", "name": "A", "parentId": "s1"}], "agentAssignments": {"channel-1": "s1"}}
        for broken in ("{", "[]", loop, {"sections": [1]}, {"agentAssignments": []},
                       {"sections": [{"id": "s1", "name": 7}], "agentAssignments": {"channel-1": "s1"}}):
            with self.subTest(layout=broken):
                self.sidebar(broken, {"members": []})
                self.assertEqual(self.ways(), [([], False)])

    def test_the_feed_carries_folders_and_pin(self):
        strict = dict(Feed.entry, identity="request-v1:" + "a" * 64)
        for sent, kept in (({}, ([], False)), ({"folders": ["A", "B"], "pinned": True}, (["A", "B"], True)),
                           ({"folders": ['Say "hi"']}, (['Say \\"hi\\"'], False)),
                           ({"folders": ["A", ""]}, ([], False))):
            with self.subTest(sent=sent):
                rows = alerts._feed_rows([dict(strict, **sent)], strict=True)
                row = list(rows.values() if isinstance(rows, dict) else rows)[0]
                self.assertEqual((row["folders"], row["pinned"]), kept)
        for wrong in ({"folders": "A"}, {"folders": [1]}, {"folders": ["a"] * 4}, {"folders": ["\ud800"]},
                      {"pinned": "yes"}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                alerts._feed_rows([dict(strict, **wrong)], strict=True)

    def test_feed_cards_carry_their_own_server_name_and_title_proof(self):
        entry = dict(Feed.entry, serverName="Studio", channelThread="Plan", threadUnique=True)
        source = alerts.FeedSource(self.feed([entry]))
        self.assertEqual(self.written(source), [("Studio", False, True)])

    def test_a_feed_without_the_fields_proves_nothing(self):
        source = alerts.FeedSource(self.feed([Feed.entry]))
        self.assertEqual(self.written(source), [("", False, False)])

    def test_the_strict_feed_refuses_wrong_field_types(self):
        for field, value in (("serverName", 7), ("threadUnique", "yes"), ("threadUnique", 1)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                alerts._feed_rows([dict(Feed.entry, **{field: value})], strict=True)


class CardLifecycle(Case):
    def app(self):
        watcher = self.watcher()
        watcher.poll(NOW)
        post(self.db, "INKHOP ASK a: Pick one?")
        watcher.poll(NOW + 1)
        app = alerts.CardApp(os.path.join(self.folder, "InkHop Cards.app"), watcher, self.logs.append)
        os.makedirs(os.path.dirname(app.binary))
        with open(app.binary, "w"):
            pass
        os.chmod(app.binary, 0o700)
        self.addCleanup(app.close)
        return app

    def test_the_sign_of_life_is_private_renewed_and_removed(self):
        app = self.app()
        path = os.path.join(self.state, "alive.json")
        with mock.patch.object(alerts, "ALIVE_EVERY", 0.01), mock.patch.object(alerts.subprocess, "run"):
            app.keep()
            with open(path) as handle:
                first = json.load(handle)
            self.assertEqual((first["pid"], first["started"]), (os.getpid(), app.started))
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            for _ in range(500):
                with open(path) as handle:
                    if json.load(handle)["at"] > first["at"]:
                        break
                alerts.time.sleep(0.01)
            else:
                self.fail("The sign of life was not renewed.")
            app.close()
        self.assertFalse(os.path.exists(path))

    def test_a_held_lock_means_one_window_and_no_second_start(self):
        import fcntl
        app = self.app()
        path = os.path.join(self.state, "cards.lock")
        self.assertFalse(alerts.card_window_runs(path))
        with open(path, "a") as window, mock.patch.object(alerts.subprocess, "run") as launch:
            fcntl.flock(window, fcntl.LOCK_EX)
            self.assertTrue(alerts.card_window_runs(path))
            app.keep()
            launch.assert_not_called()

    def test_a_window_that_stays_is_reported_at_shutdown(self):
        app = self.app()
        with mock.patch.object(alerts.subprocess, "run"):
            app.keep()
        with mock.patch.object(alerts, "CLOSE_WAIT", 0.05), mock.patch.object(app, "running", return_value=True):
            app.close()
        self.assertIn("The card window did not confirm shutdown.", self.logs)

    def test_a_window_that_leaves_is_started_again_after_fresh_cards(self):
        app = self.app()
        with mock.patch.object(alerts.subprocess, "run") as launch, \
                mock.patch.object(alerts, "LAUNCH_GRACE", 0):
            app.keep()
            app.keep()
            self.assertIsNone(app.watcher.cards)
            app.watcher.poll(NOW + 2)
            app.keep()
        self.assertEqual(launch.call_count, 2)
        self.assertIn("The card window exited unexpectedly. Retrying.", self.logs)

    def test_no_app_means_one_plain_line(self):
        app = self.app()
        os.unlink(app.binary)
        with mock.patch.object(alerts.subprocess, "run") as launch:
            app.keep()
            app.keep()
        launch.assert_not_called()
        self.assertEqual([line for line in self.logs if "build-app" in line],
                         ["No cards: run build-app first (see README). Calls still work."])


class BuildApp(unittest.TestCase):
    """The build with every Mac tool replaced. Nothing is compiled or signed here."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = os.path.join(folder.name, "Applications", "InkHop Cards.app")
        self.state = os.path.join(folder.name, "state")
        self.certificate = False
        self.failing = None
        self.build = 0
        self.commands = []

    def tool(self, command, **options):
        self.commands.append(command)
        name = os.path.basename(command[0])
        if name == "codesign":
            name = {"--force": "sign", "-d": "read", "--verify": "verify"}[command[1]]
        if name == self.failing:
            return subprocess.CompletedProcess(command, 1, "", "no")
        words = ""
        if name == "sign":              # remember in the app itself how it was signed
            with open(os.path.join(command[-1], "Contents", "signer"), "w") as out:
                out.write(command[command.index("--sign") + 1])
        if name == "swiftc":
            self.build += 1
            with open(command[-1], "w") as out:
                out.write("build %d" % self.build)
        elif name == "security" and self.certificate:
            words = '  1) 0123 "%s"\n' % alerts.CERT_NAME
        elif name == "read":
            with open(os.path.join(command[-1], "Contents", "signer")) as handle:
                ad_hoc = handle.read() == "-"
            words = ('# designated => cdhash H"ab"\n' if ad_hoc
                     else 'designated => identifier "x" and certificate leaf = H"ab"\n')
        return subprocess.CompletedProcess(command, 0, words, "")

    def run_build(self):
        with mock.patch.object(alerts.subprocess, "run", side_effect=self.tool), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            code = alerts.build_app("/src/cards.swift", self.app, self.state)
        return code, out.getvalue() + err.getvalue()

    def installed(self):
        with open(os.path.join(self.app, "Contents", "MacOS", "inkhop-cards")) as handle:
            return handle.read()

    def leftovers(self):
        return os.listdir(os.path.dirname(self.app))

    def signer(self):
        return [c[c.index("--sign") + 1] for c in self.commands if "--sign" in c]

    def test_without_a_certificate_the_app_is_ad_hoc_and_updates_in_place(self):
        for number in (1, 2):
            code, words = self.run_build()
            self.assertEqual((code, self.installed()), (0, "build %d" % number))
            self.assertIn("asks for the Accessibility permission again", words)
        self.assertEqual(self.signer(), ["-", "-"])
        self.assertEqual(self.leftovers(), ["InkHop Cards.app"])
        with open(os.path.join(self.app, "Contents", "Info.plist"), "rb") as handle:
            info = plistlib.load(handle)
        self.assertEqual((info["CFBundleIdentifier"], info["LSUIElement"]), (alerts.APP_ID, True))

    def test_a_certificate_signs_and_the_update_must_match_the_installed_app(self):
        self.certificate = True
        self.assertEqual(self.run_build()[0], 0)
        self.assertEqual(self.run_build()[0], 0)
        self.assertEqual(self.signer(), [alerts.CERT_NAME] * 2)
        self.assertTrue(any("--verify" in c and c[2].startswith("-R=identifier") for c in self.commands))

    def test_a_mismatch_keeps_the_old_app(self):
        self.certificate = True
        self.run_build()
        self.failing = "verify"
        code, words = self.run_build()
        self.assertEqual((code, self.installed(), self.leftovers()), (1, "build 1", ["InkHop Cards.app"]))
        self.assertIn("InkHop Cards was not changed", words)

    def test_a_signed_build_never_replaces_an_unsigned_app(self):
        self.run_build()
        self.certificate = True
        code, words = self.run_build()
        self.assertEqual((code, self.installed(), self.leftovers()), (1, "build 1", ["InkHop Cards.app"]))
        self.assertIn("Move %s to the Trash" % self.app, words)

    def test_an_unsigned_build_never_replaces_a_signed_app(self):
        self.certificate = True
        self.run_build()
        self.certificate, self.failing = False, "verify"     # an ad hoc build cannot meet the installed rule
        self.assertEqual(self.run_build()[0], 1)
        self.assertEqual(self.installed(), "build 1")

    def old_folder(self, name):
        folder = os.path.join(os.path.dirname(self.app), name)
        os.makedirs(os.path.join(folder, "old.app"))
        with open(os.path.join(folder, "mine.txt"), "w") as out:
            out.write("keep")
        return folder

    def test_folders_of_others_survive_a_good_and_a_failed_build(self):
        self.run_build()
        folders = [self.old_folder(".InkHop Cards.build"), self.old_folder(".InkHop Cards.build-other")]
        for failing, code in ((None, 0), ("swiftc", 1)):
            self.failing = failing
            self.assertEqual(self.run_build()[0], code)
            for folder in folders:
                self.assertEqual(sorted(os.listdir(folder)), ["mine.txt", "old.app"])
            self.assertEqual(len(self.leftovers()), 3)

    def test_a_missing_app_with_a_kept_old_one_stops_and_names_it(self):
        folder = self.old_folder(".InkHop Cards.build-other")
        code, words = self.run_build()
        self.assertEqual((code, self.commands), (1, []))
        self.assertIn(os.path.join(folder, "old.app"), words)
        self.assertFalse(os.path.exists(self.app))
        self.assertEqual(sorted(os.listdir(folder)), ["mine.txt", "old.app"])

    def test_another_app_under_that_name_stays(self):
        os.makedirs(os.path.join(self.app, "Contents"))
        with open(os.path.join(self.app, "Contents", "Info.plist"), "wb") as out:
            plistlib.dump({"CFBundleIdentifier": "org.example.other"}, out)
        code, words = self.run_build()
        self.assertEqual(code, 1)
        self.assertIn("left alone", words)
        with open(os.path.join(self.app, "Contents", "Info.plist"), "rb") as handle:
            self.assertEqual(plistlib.load(handle)["CFBundleIdentifier"], "org.example.other")
        self.assertEqual(self.leftovers(), ["InkHop Cards.app"])

    def test_a_certificate_that_cannot_sign_never_falls_back(self):
        self.run_build()
        self.certificate, self.failing = True, "sign"
        self.assertEqual(self.run_build()[0], 1)
        self.assertEqual((self.installed(), self.signer()), ("build 1", ["-", alerts.CERT_NAME]))

    def test_a_failed_compile_keeps_the_old_app(self):
        self.run_build()
        self.failing = "swiftc"
        self.assertEqual(self.run_build()[0], 1)
        self.assertEqual((self.installed(), self.leftovers()), ("build 1", ["InkHop Cards.app"]))

    def test_a_swap_that_fails_puts_the_old_app_back(self):
        self.run_build()
        rename = os.rename

        def broken(source, target):
            if source.endswith("new.app"):
                raise OSError("no")
            rename(source, target)

        with mock.patch.object(alerts.os, "rename", side_effect=broken):
            self.assertEqual(self.run_build()[0], 1)
        self.assertEqual((self.installed(), self.leftovers()), ("build 1", ["InkHop Cards.app"]))

    def test_no_build_while_the_alerts_or_a_window_run(self):
        import fcntl
        watcher = alerts.lock(self.state)
        self.assertEqual(self.run_build()[0], 1)
        watcher.close()
        with open(os.path.join(self.state, "cards.lock"), "a") as window:
            fcntl.flock(window, fcntl.LOCK_EX)
            self.assertEqual(self.run_build()[0], 1)
        self.assertEqual(self.commands, [])
        self.assertFalse(os.path.exists(self.app))

    def test_a_linked_app_is_left_alone(self):
        os.makedirs(os.path.dirname(self.app))
        os.symlink("/nowhere", self.app)
        self.assertEqual(self.run_build()[0], 1)
        self.assertEqual(self.commands, [])

    def test_build_app_is_a_command_for_macos_only(self):
        self.assertEqual(alerts.parser().parse_args(["build-app"]).command, "build-app")
        with mock.patch.object(alerts.sys, "platform", "linux"), \
                mock.patch.object(alerts, "build_app") as build, \
                mock.patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(alerts.main(["build-app"]), 2)
        build.assert_not_called()


LOCAL = sys.modules["inkhop_local"]          # the add-on loads it from its own folder
COLOUR, LATER = "#AA3300", "2027-01-15T09:05:00.000Z"
PLACES = {"launch": {"chime": "Glass", "voice": "Karen", "drawing": "rocket"}, "*": {"drawing": "plain"}}


def coloured(*parts, colour=COLOUR):
    """A question as an agent writes it: one-line formulas in one colour."""
    return " ".join("$\\textcolor{%s}{\\textsf{%s}}$" % (colour, part) for part in parts)


def typed(state, *words):
    """One command as it is typed, with this state folder and a clock that stands still."""
    with mock.patch.object(alerts, "DEFAULT_STATE", state), \
            mock.patch.object(alerts.time, "time", return_value=NOW), \
            mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
            mock.patch("sys.stderr", new_callable=io.StringIO) as err:
        code = alerts.main(list(words))
    return code, (out.getvalue() + err.getvalue()).strip()


def local(text):
    """This time of the day on this computer, as a number."""
    return time.mktime(time.strptime("2027-01-15 " + text, "%Y-%m-%d %H:%M"))


class OwnSettings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "settings.json")

    def write(self, data, mode=0o600):
        with open(self.path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else json.dumps(data).encode())
        os.chmod(self.path, mode)

    def wrong(self, **options):
        with self.assertRaises(LOCAL.SettingsError) as caught:
            LOCAL.read_settings(self.path, **options)
        return str(caught.exception)

    def test_without_the_file_nothing_is_set(self):
        self.assertEqual(LOCAL.read_settings(self.path), LOCAL.Settings())
        self.assertEqual(self.wrong(needed=True), "%s is missing or not a normal file." % self.path)

    def test_a_full_file(self):
        self.write({"fetch": ["/usr/bin/ssh", "my-server", "cat open.json"], "fetchEvery": 20,
                    "lists": {"work": "/tmp/work.json"}, "questionColour": COLOUR, "volume": 0.3,
                    "voiceCommand": ["/usr/local/bin/voice"], "speechRate": 175, "quietHours": ["22:00", "07:00"],
                    "quietUnlessUsed": 0, "places": PLACES})
        self.assertEqual(LOCAL.read_settings(self.path), LOCAL.Settings(
            fetch=("/usr/bin/ssh", "my-server", "cat open.json"), fetch_every=20,
            lists=(("work", "/tmp/work.json"),), question_colour=COLOUR, volume=0.3,
            voice_command=("/usr/local/bin/voice",), speech_rate=175, quiet_hours=(1320, 420), quiet_unless_used=0,
            places=PLACES))

    def test_each_wrong_value_is_named(self):
        for name, values in (
                ("fetch", ("ssh my-server", [], ["ssh"], ["/usr/bin/ssh", ""])),
                ("fetchEvery", (14, 901, 60.5, True)),
                ("lists", ({"Work": "/x"}, {"work": "x.json"}, {"w%d" % n: "/x" for n in range(9)})),
                ("questionColour", ("red", "#AA330")), ("volume", (1.1, "1", True)), ("voiceCommand", ("say",)),
                ("speechRate", (79,)), ("quietUnlessUsed", (241,)),
                ("quietHours", (["22:00"], ["07:00", "07:00"], ["24:00", "07:00"], "22:00")),
                ("places", ([], {"": {}}, {"launch": {"sound": "Ping"}}, {"launch": {"chime": "../Ping"}},
                            {"launch": {"voice": "-o /tmp/x"}}, {"launch": {"drawing": "a/b"}}))):
            for value in values:
                with self.subTest(name=name, value=value):
                    self.write({name: value})
                    self.assertTrue(self.wrong().startswith("settings.json: %s " % name))

    def test_a_file_that_is_wrong_as_a_whole(self):
        for data, words in ((b"[]", "has to be one JSON object."), (b"{", "is not valid JSON"),
                            (b'{"fetch": "\xff"}', "is not valid JSON"),
                            (b'{"volume": 1, "volume": 0.5}', "an entry is there twice"),
                            (b'{"sound": 1}', 'settings.json: unknown entry "sound".'),
                            (b" " * LOCAL.SETTINGS_BYTES + b"{}", "is larger than 64 KiB.")):
            with self.subTest(words=words):
                self.write(data)
                self.assertIn(words, self.wrong())
        self.write({}, mode=0o620)                    # someone else could name a program here
        self.assertIn("chmod 600", self.wrong())
        self.write({}, mode=0o644)
        self.assertEqual(LOCAL.read_settings(self.path), LOCAL.Settings())

    def test_wrong_settings_start_nothing(self):
        self.write({"volume": 2})
        with mock.patch.object(alerts, "check") as check:
            self.assertEqual(typed(os.path.dirname(self.path), "check", "--settings", self.path),
                             (2, "settings.json: volume has to be a number from 0 to 1."))
        check.assert_not_called()


class Fetching(unittest.TestCase):
    """The fetch command is a stand-in. Nothing is started and nothing waits."""

    def setUp(self):
        self.now, self.trouble = 100.0, ""
        self.programs, self.kept, self.logs = [], [], []
        self.fetcher = LOCAL.Fetcher(("/usr/bin/ssh", "my-server"), 60, self.keep, self.logs.append,
                                     start=self.start, clock=lambda: self.now)
        self.addCleanup(self.fetcher.close)

    def keep(self, raw):
        self.kept.append(raw)
        return self.trouble

    def start(self, command, **options):
        program = mock.Mock(command=command, out=options["stdout"])
        program.poll.return_value = None
        program.kill.side_effect = lambda: setattr(program.poll, "return_value", -9)
        self.programs.append(program)
        return program

    def finish(self, words=b"", code=0):
        self.programs[-1].out.write(words)
        self.programs[-1].poll.return_value = code
        self.fetcher.tick()

    def next_round(self, words=b"", code=0):
        self.now += 60
        self.fetcher.tick()
        self.finish(words, code)

    def test_it_starts_at_once_and_then_once_a_minute(self):
        self.fetcher.tick()
        self.finish(b"one")
        self.assertEqual((self.programs[0].command, self.kept), (["/usr/bin/ssh", "my-server"], [b"one"]))
        self.now += 59
        self.fetcher.tick()
        self.assertEqual(len(self.programs), 1)
        self.now += 1
        self.fetcher.tick()
        self.assertEqual(len(self.programs), 2)

    def test_a_slow_or_endless_command_is_ended(self):
        self.fetcher.tick()
        self.now += 24
        self.fetcher.tick()
        self.assertEqual(self.logs, [])
        self.now += 1
        self.fetcher.tick()
        self.assertEqual(self.fetcher.trouble, "it took longer than 25 seconds")
        self.now += 35
        self.fetcher.tick()
        self.programs[1].out.truncate(LOCAL.FETCH_BYTES + 1)
        self.fetcher.tick()
        self.assertEqual(self.fetcher.trouble, "it is larger than 2 MiB")
        for program in self.programs:
            program.kill.assert_called_once_with()
        self.assertEqual(self.kept, [])

    def test_trouble_is_logged_once_and_so_is_its_end(self):
        self.fetcher.tick()
        self.finish(code=255)
        self.next_round(code=255)
        self.trouble = "it is not a valid list"
        self.next_round(b"no list")
        self.trouble = ""
        self.next_round(b"a list")
        self.assertEqual(self.logs, [
            "Your list could not be fetched: the command failed (255). The last good one stays.",
            "Your list could not be fetched: it is not a valid list. The last good one stays.",
            "Your list can be fetched again."])
        self.assertEqual(self.kept, [b"no list", b"a list"])

    def test_once_waits_for_the_end_or_a_stop(self):
        self.fetcher.start = mock.Mock(side_effect=FileNotFoundError)
        self.assertEqual(self.fetcher.once(), "the command did not start (FileNotFoundError)")
        self.fetcher.start, self.now = self.start, self.now + 60
        with mock.patch.object(LOCAL.time, "sleep",
                               side_effect=lambda _: setattr(self.programs[0].poll, "return_value", 0)) as sleep:
            self.assertEqual(self.fetcher.once(), "")
        sleep.assert_called_once_with(0.2)
        self.now += 60
        self.assertEqual(self.fetcher.once(lambda: True), "")
        self.fetcher.close()
        self.programs[1].kill.assert_called_once_with()


class KeptList(Case):
    def test_only_a_whole_and_recent_list_is_kept(self):
        path = os.path.join(self.state, "fetched.json")
        good = {"updated": "2027-01-15T09:59:00Z", "count": 1, "items": [Feed.entry]}

        def keep(data, target=path):
            with mock.patch.object(alerts.time, "time", return_value=NOW):
                return alerts.keep_list(data if isinstance(data, bytes) else json.dumps(data).encode(), target)

        self.assertEqual(keep(good), "")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        paused = " Feed updates paused. Check OpenBot"
        for data, trouble in ((dict(good, updated="2027-01-15T09:30:00Z"), "The feed is more than 20 minutes old"),
                              (dict(good, count=2), "it is not a valid list"), (b"{", "it is not a valid list"),
                              (dict(good, partial=True), "Incomplete feed." + paused),
                              (b" " * (alerts.FEED_MAX_BYTES + 1), "Feed exceeds 2 MiB." + paused)):
            with self.subTest(trouble=trouble):
                self.assertEqual(keep(data), trouble)
        with open(path) as handle:
            self.assertEqual(json.load(handle), good)          # the last good one stays
        self.assertTrue(keep(good, os.path.join(self.path, "x", "list.json")).startswith("it could not be saved ("))


class ColouredWords(unittest.TestCase):
    def test_which_words_ask(self):
        for text, expected in (
                ("Hello. " + coloured("May we start with", "the 12 metrics?") + " Thanks.",
                 ["May we start with the 12 metrics?"]),
                (coloured("First?") + "\n" + coloured("Second?"), ["First?", "Second?"]),
                (coloured("First?") + " or " + coloured("Second?"), ["First?", "Second?"]),
                (coloured(r"Is 50\% for A\&B fine?"), ["Is 50% for A&B fine?"]),
                (coloured("Small letters?", colour="#aa3300"), ["Small letters?"]),
                (coloured("Another colour", colour="#0033AA"), []), (coloured(" "), []), ("No colour", []), (None, []),
                ("`%s`" % coloured("Example?"), []), ("```\n%s\n```" % coloured("Example?"), []),
                ("```\n" + coloured("Example?"), [])):
            with self.subTest(text=text):
                self.assertEqual(LOCAL.coloured_questions(text, COLOUR), expected)
        self.assertEqual(LOCAL.coloured_questions(coloured("Any?"), ""), [])

    def test_what_they_need(self):
        for words, needs in (("May we start?", "approval"), ("Do you approve it?", "approval"),
                             ("Can you review the draft?", "review"), ("Is the maybe list right?", "answer")):
            self.assertEqual(LOCAL.need(words), needs, words)

    def test_only_a_passage_with_a_question_mark_asks(self):
        for text, expected in (
                (coloured("The build is ready."), []),
                (coloured("Done, nothing for", "you to do."), []),
                (coloured("May we start?"), ["May we start?"]),
                (coloured("May we install", "the new build", "on your Mac?"), ["May we install the new build on your Mac?"]),
                (coloured("Which one?", "I advise the first."), ["Which one? I advise the first."]),
                (coloured("The build is ready.") + "\n" + coloured("May we install it?"), ["May we install it?"]),
                (coloured("May we install it?") + " Note: " + coloured("Nothing is installed."), ["May we install it?"]),
                (coloured("The build is ready.", "May we install it?"), ["The build is ready. May we install it?"]),
                (coloured("May we ...?"), ["May we ...?"]),
                (coloured("Can you review ...?"), ["Can you review ...?"]),
                (coloured("The build is ready.") + " Questions?", [])):
            with self.subTest(text=text):
                self.assertEqual(LOCAL.coloured_questions(text, COLOUR), expected)


class ColouredQuestions(Case):
    def read(self, colour=COLOUR):
        return alerts.DatabaseSource(self.path, colour).read(NOW)

    def questions(self):
        return sorted(i["question"] for i in self.read())

    def person(self, text="Yes", at=LATER, thread=MAIN, **fields):
        store(self.db, {"text": text, "createdAt": at, "status": "completed", "source": "user",
                        "senderMember": {"id": "member-1"}, **fields}, "user", thread)

    def side_thread(self, archived_at=None):
        self.db.execute("insert into projection_threads values (?,?,?)", ("side", AGENT, "Side"))
        self.db.execute("insert into projection_agent_threads values (?,?,?)", ("side", "Side", archived_at))
        self.db.commit()

    def test_chat_thread_and_channel(self):
        self.side_thread()
        say(self.db, "Draft ready. " + coloured("May I publish it?"))
        say(self.db, coloured("Can you review it?"), thread="side")
        post(self.db, coloured("Which colour?"))
        rows = {i["question"]: (i["caller"], i["place"], i["needs"], i["link"], i["channel"]) for i in self.read()}
        link = "openbot://chat/local/agent-1"
        self.assertEqual(rows, {
            "May I publish it?": ("chat with Writer", "Writer", "approval", link, ""),
            "Can you review it?": ("thread with Writer", "thread with Writer", "review", link + "?thread=side", ""),
            "Which colour?": ("Writer in #launch", "launch", "answer", link, "launch")})
        self.assertEqual(self.read(""), [])

    def test_only_a_later_message_of_a_person_in_that_place_closes_it(self):
        say(self.db, coloured("May I publish it?"))
        post(self.db, coloured("Which colour?"))
        both = ["May I publish it?", "Which colour?"]
        self.person("From before", at="2027-01-15T08:00:00.000Z")
        self.person("Request from OpenBot teammate Editor", senderMember=None)
        self.person("A routine", source="routine")
        self.person("A routine", itemType="routine")
        say(self.db, "More news", at=LATER)
        post(self.db, "More news", agent=OTHER, at=LATER)
        self.assertEqual(self.questions(), both)
        self.person()
        self.assertEqual(self.questions(), both[1:])
        post(self.db, "Blue", kind="user", agent="member-1", at=LATER)
        self.assertEqual(self.questions(), [])

    def test_in_a_side_thread_your_own_message_needs_no_member(self):
        self.side_thread()
        say(self.db, coloured("Which colour?"), thread="side")
        self.person("Request from OpenBot teammate Editor", thread="side", senderMember=None)
        self.assertEqual(self.questions(), ["Which colour?"])
        self.person("Blue", thread="side", senderMember=None)
        self.assertEqual(self.questions(), [])

    def test_the_newest_question_of_each_agent_counts(self):
        post(self.db, coloured("Old words?"))
        post(self.db, coloured("Blue or green?"), agent=OTHER, at=LATER)
        post(self.db, coloured("First?") + "\n" + coloured("Second?"), at=LATER)
        post(self.db, "Only news", at=LATER)
        self.assertEqual(self.questions(), ["Blue or green?", "First?", "Second?"])

    def test_the_same_words_elsewhere_are_one_card_and_one_answer(self):
        say(self.db, coloured("May I publish it?"))
        post(self.db, coloured("May I publish it?"), at="2027-01-15T09:01:00.000Z")
        row, = self.read()
        self.assertEqual((row["place"], len(row["aliases"])), ("Writer", 1))
        post(self.db, "Yes", kind="user", agent="member-1", at=LATER)
        self.assertEqual(self.read(), [])
        say(self.db, coloured("May I publish it?"), at="2027-01-15T09:06:00.000Z")     # asked anew, after the answer
        self.assertEqual(self.questions(), ["May I publish it?"])

    def their_card(self, request="r1", **fields):
        """OTHER's channel question, then a question card of AGENT in the same channel with the same words."""
        post(self.db, coloured("May I delete it?"), agent=OTHER)
        post(self.db, message=card(request, question="May I delete it?", **fields))

    def test_another_askers_answered_card_leaves_your_question(self):
        self.their_card(resolution={"status": "answered"})
        row, = self.read()
        self.assertEqual((row["question"], row["caller"].split(" ")[0]), ("May I delete it?", "Editor"))

    def test_another_askers_card_does_not_take_over_and_still_rings(self):
        watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))
        watcher.poll(NOW)
        post(self.db, coloured("May I delete it?"), agent=OTHER)
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        post(self.db, message=card("r1", question="May I delete it?"))
        watcher.poll(NOW + 3)
        watcher.poll(NOW + 4)
        self.assertEqual((len(self.calls), len(self.cards())), (2, 2))

    def test_a_card_that_was_not_answered_leaves_the_coloured_question(self):
        for status in ("expired", "cancelled", None):
            with self.subTest(status=status):
                self.db.execute("delete from projection_thread_messages")
                self.db.execute("delete from projection_thread_activities")
                say(self.db, coloured("May I publish it?"))
                prompt(self.db, "r1", question="May I publish it?")
                activity(self.db, "prompt.resolved", 2, "r1", **({"status": status} if status else {}))
                self.assertEqual(self.questions(), ["May I publish it?"])

    def test_a_new_card_after_a_crossed_and_typed_answer_shows_and_rings(self):
        watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))
        watcher.poll(NOW)
        post(self.db, coloured("May I publish it?"))
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        old, = self.cards()
        alerts.write_private(watcher.dismissed_file, {old["key"]: NOW + 2})
        post(self.db, "Yes", kind="user", agent="member-1", at=LATER)
        watcher.poll(NOW + 3)
        post(self.db, coloured("May I publish it?"), at="2027-01-15T09:06:00.000Z")
        post(self.db, message=card("r1", question="May I publish it?"))
        watcher.poll(NOW + 4)
        watcher.poll(NOW + 5)
        new, = self.cards()
        self.assertNotEqual(new["key"], old["key"])
        self.assertEqual([i["question"] for i in self.calls], ["May I publish it?"] * 2)

    def test_the_same_words_again_in_that_place_do_not_ring_again(self):
        watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))
        watcher.poll(NOW)
        say(self.db, coloured("May I publish it?"))
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        say(self.db, "Reminder. " + coloured("May I publish it?"), at=LATER)
        watcher.poll(NOW + 3)
        watcher.poll(NOW + 4)
        self.assertEqual([i["question"] for i in self.calls], ["May I publish it?"])
        self.assertEqual(len(self.cards()), 1)

    def test_what_is_not_a_question_to_you(self):
        channel(self.db, "old", name="old", archived=True)
        self.side_thread(archived_at=AT)
        line = coloured("No?")
        post(self.db, line, channel_id="old")
        post(self.db, line, superseded=True)
        post(self.db, line, status="streaming")
        post(self.db, line, kind="user", agent="member-1")
        say(self.db, line, thread="side")
        say(self.db, line, thread=SESSION)                    # the channel history is the source for these
        say(self.db, line, status="streaming")
        say(self.db, line, author="user")
        say(self.db, line, at="2026-12-01T09:00:00.000Z")     # older than the window
        self.assertEqual(self.read(), [])

    def test_a_statement_in_your_colour_makes_no_card_and_no_call(self):
        watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))
        watcher.poll(NOW)
        say(self.db, coloured("The build is ready."))
        post(self.db, coloured("Nothing for you", "to do."), agent=OTHER)
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 2)
        self.assertEqual((self.questions(), self.cards(), self.calls), ([], [], []))

    def test_a_later_statement_does_not_replace_an_open_question(self):
        post(self.db, coloured("May I publish it?"))
        say(self.db, coloured("Which colour?"))
        post(self.db, coloured("Still working on it."), at=LATER)
        say(self.db, coloured("Still working on it."), at=LATER)
        self.assertEqual(self.questions(), ["May I publish it?", "Which colour?"])

    def test_explicit_ask_lines_and_question_cards_need_no_question_mark(self):
        say(self.db, "INKHOP ASK r1: Say which colour you want")
        prompt(self.db, "r2", question="Pick the size")
        self.assertEqual(self.questions(), ["Pick the size", "Say which colour you want"])

    def test_a_statement_card_already_shown_leaves_at_the_next_poll_without_a_call(self):
        for paused in (False, True):            # also when its call was still waiting for the end of a pause
            with self.subTest(paused=paused):
                self.setUp()
                watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))
                watcher.poll(NOW)
                if paused:
                    self.assertEqual(typed(self.state, "pause", "30")[0], 0)
                say(self.db, coloured("The build is ready."))
                post(self.db, coloured("May I publish it?"), agent=OTHER)
                every = lambda text, colour: [text.split("textsf{")[1].split("}")[0]]        # the rule before
                with mock.patch.object(alerts, "coloured_questions", every):
                    watcher.poll(NOW + 1)
                    watcher.poll(NOW + 2)
                self.assertEqual(sorted(c["question"] for c in self.cards()),
                                 ["May I publish it?", "The build is ready."])
                if paused:
                    self.assertEqual(typed(self.state, "on")[0], 0)
                before = len(self.calls)
                watcher = self.watcher(alerts.DatabaseSource(self.path, COLOUR))      # restarted with the new rule
                watcher.poll(NOW + 3)
                self.assertEqual([c["question"] for c in self.cards()], ["May I publish it?"])
                watcher.poll(NOW + 4)
                watcher.poll(NOW + 5)
                said = [c["question"] for c in self.calls]
                self.assertNotIn("The build is ready.", said[before:])
                if paused:
                    self.assertNotIn("The build is ready.", said)
                else:
                    self.assertEqual(len(said), before)


class QuietTimes(Case):
    def test_hours_can_go_over_midnight(self):
        for hours, inside, outside in (
                ((1320, 420), ("22:00", "23:59", "00:00", "06:59"), ("21:59", "07:00", "12:00")),
                ((540, 600), ("09:00", "09:59"), ("08:59", "10:00", "23:00")), ((), (), ("03:00",))):
            for text in inside + outside:
                self.assertEqual(LOCAL.in_quiet_hours(hours, local(text)), text in inside, (hours, text))

    def test_a_mac_in_use(self):
        minute = 60 * 10 ** 9
        for minutes, idle, used in ((10, 10 * minute - 1, True), (10, 10 * minute, False), (0, 0, False)):
            run = mock.Mock(return_value=mock.Mock(stdout=b'  "HIDIdleTime" = %d\n' % idle))
            self.assertIs(LOCAL.used_within(minutes, run), used)
        for run in (mock.Mock(return_value=mock.Mock(stdout=b"")), mock.Mock(side_effect=OSError),
                    mock.Mock(side_effect=subprocess.TimeoutExpired("ioreg", 10))):
            self.assertFalse(LOCAL.used_within(10, run))            # unknown counts as not in use

    def test_a_damaged_note_silences_nothing(self):
        path = os.path.join(self.folder, "control.json")
        self.assertEqual(LOCAL.read_control(path, NOW), (False, True))
        for text, expected in (('{"pausedUntil": 0}', (True, True)), ('{"pausedUntil": %d}' % (NOW + 1), (True, True)),
                               ('{"pausedUntil": %d}' % NOW, (False, True)), ('{"voice": false}', (False, False)),
                               ('{"pausedUntil": "x"}', (False, True)), ('{"pausedUntil": true}', (False, True)),
                               ("[]", (False, True)), ("{", (False, True))):
            with open(path, "w") as handle:
                handle.write(text)
            self.assertEqual(LOCAL.read_control(path, NOW), expected, text)

    def test_calls_wait_only_when_they_have_to(self):
        path = os.path.join(self.folder, "control.json")
        settings = LOCAL.Settings(quiet_hours=(1320, 420), quiet_unless_used=10)
        used = mock.Mock(return_value=False)
        self.assertTrue(LOCAL.calls_wait(settings, path, local("23:00"), used))
        used.assert_called_once_with(10)
        used.return_value = True
        self.assertFalse(LOCAL.calls_wait(settings, path, local("23:00"), used))
        used.reset_mock()
        self.assertFalse(LOCAL.calls_wait(settings, path, local("12:00"), used))
        alerts.write_private(path, {"pausedUntil": 0})
        self.assertTrue(LOCAL.calls_wait(settings, path, local("23:00"), used))
        used.assert_not_called()

    def ask_three(self, waiting):
        self.waiting = waiting
        watcher = alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, self.calls.append, self.logs.append,
                                 waits=lambda now: self.waiting)
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?\nINKHOP ASK b: Second?\nINKHOP ASK c: Third?")
        for step in range(1, 6):
            watcher.poll(NOW + step)
        self.assertEqual(len(self.cards()), 3)
        return watcher

    def test_what_waits_gets_one_call_afterwards(self):
        watcher = self.ask_three(waiting=True)
        self.assertEqual((self.calls, watcher.held), ([], True))
        self.waiting = False
        for step in range(6, 9):
            watcher.poll(NOW + step)
        call, = self.calls
        self.assertEqual([i["question"] for i in (call, *call["more"])], ["First?", "Second?", "Third?"])
        self.assertFalse(watcher.held)

    def test_without_waiting_each_question_calls(self):
        self.ask_three(waiting=False)
        self.assertEqual([i["question"] for i in self.calls], ["First?", "Second?", "Third?"])
        self.assertFalse(any("more" in i for i in self.calls))

    def test_pause_off_on_and_voice(self):
        def note():
            return LOCAL.read_control(os.path.join(self.state, "control.json"), NOW)
        for words, minutes in ((("pause", "30"), 30), (("pause",), 60)):
            until = time.strftime("%H:%M", time.localtime(NOW + minutes * 60))
            self.assertEqual(typed(self.state, *words), (0, "No calls until %s. The cards still come." % until))
            self.assertEqual(note(), (True, True))
        self.assertEqual(typed(self.state, "voice", "off"), (0, "Calls are only a chime. The words are on the cards."))
        self.assertEqual(note(), (True, False))                  # the pause stays
        self.assertEqual(typed(self.state, "on"), (0, "Calls are on."))
        self.assertEqual(note(), (False, False))
        self.assertEqual(typed(self.state, "off"), (0, "No calls until you say on. The cards still come."))
        self.assertEqual(typed(self.state, "voice", "on"), (0, "Calls speak the question."))
        self.assertEqual(note(), (True, True))

    def test_skip_closes_finished_jobs_and_no_question(self):
        self.assertEqual(typed(self.state, "skip"), (1, "Alerts are not running."))
        watcher = self.watcher()
        watcher.poll(NOW)
        say(self.db, "INKHOP ASK a: First?")
        say(self.db, "INKHOP COMPLETE job-1: Draft ready.")
        watcher.poll(NOW + 1)
        watcher.poll(NOW + 1.5)
        rung = len(self.calls)
        self.assertEqual(rung, 1)
        running = alerts.lock(self.state)
        self.assertEqual(typed(self.state, "skip"),
                         (0, "Finished-job cards leave in a few seconds. Question cards stay until you close "
                             "each with its cross. Nothing is answered."))
        running.close()
        watcher.poll(NOW + 2)
        self.assertEqual([(c["question"], c["completion"]) for c in self.cards()], [("First?", False)])
        self.assertEqual(len(self.items()), 2)                   # the source is never changed
        self.assertEqual(len(self.calls), rung)


class OwnSounds(unittest.TestCase):
    row = {"caller": "Writer", "needs": "answer", "question": "Ready?", "place": "launch"}

    def setUp(self):
        self.commands, self.logs = [], []

    def call(self, row=None, fail=lambda command: False, speaks=True, chime=None, **settings):
        """The files that would have been played."""
        def run(command, **options):
            self.commands.append((command, options))
            if fail(command):
                raise subprocess.CalledProcessError(1, command)
        caller = alerts.Caller(chime=chime, log=self.logs.append, settings=LOCAL.Settings(**settings),
                               speaks=lambda: speaks)
        with mock.patch.object(alerts, "play") as play, mock.patch.object(alerts, "wave_seconds", return_value=1.0), \
                mock.patch.object(alerts.subprocess, "run", side_effect=run):
            caller(row or self.row)
        return [call[0][0] for call in play.call_args_list]

    def test_a_place_has_its_own_chime_and_voice(self):
        self.assertEqual(self.call(places=PLACES, speech_rate=175)[0], "/System/Library/Sounds/Glass.aiff")
        command, options = self.commands[0]
        self.assertEqual((command[0], command[-4:]), ("/usr/bin/say", ["-r", "175", "-v", "Karen"]))
        self.assertEqual(options["input"], b"Writer needs your answer: Ready?")
        self.assertEqual(self.call(places=PLACES, chime="Tink")[0], "/System/Library/Sounds/Tink.aiff")

    def test_a_missing_voice_falls_back_to_the_normal_one(self):
        self.assertEqual(len(self.call(places=PLACES, fail=lambda command: "-v" in command)), 2)
        self.assertEqual(["-v" in command for command, _ in self.commands], [True, False])
        self.assertEqual(self.logs, ["The voice Karen did not work, so the normal voice of this Mac is used."])

    def test_your_voice_command_comes_first(self):
        own = ("/usr/local/bin/voice",)
        with mock.patch.object(alerts, "spoken", side_effect=[True, False]) as spoken:
            self.call(voice_command=own)
            self.assertEqual(self.commands, [])
            self.call(voice_command=own)
        self.assertEqual(spoken.call_args_list[0][0][:2], (own, "Writer needs your answer: Ready?"))
        self.assertEqual([command[0] for command, _ in self.commands], ["/usr/bin/say"])
        self.assertEqual(self.logs, ["Your voice command did not work, so another voice is used."])

    def test_a_voice_command_has_to_print_a_sound(self):
        def sound(count):
            def write(out):
                with wave.open(out, "wb") as made:
                    made.setnchannels(1)
                    made.setsampwidth(2)
                    made.setframerate(22050)
                    made.writeframes(b"\0\0" * count)
            return write

        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "voice.wav")
            for write, good in ((sound(10), True), (sound(0), False), (lambda out: out.write(b"no sound"), False),
                                (lambda out: None, False)):
                def run(command, stdout, **options):
                    self.commands.append((command, options))
                    write(stdout)
                with mock.patch.object(LOCAL.subprocess, "run", side_effect=run):
                    self.assertIs(LOCAL.spoken(("/usr/local/bin/voice",), "Ready?", target), good)
            with mock.patch.object(LOCAL.subprocess, "run", side_effect=subprocess.TimeoutExpired("voice", 40)):
                self.assertFalse(LOCAL.spoken(("/usr/local/bin/voice",), "Ready?", target))
        command, options = self.commands[0]
        self.assertEqual((command, options["input"], options["timeout"]), (["/usr/local/bin/voice"], b"Ready?", 40))
        self.assertNotIn("shell", options)

    def test_your_volume_changes_the_samples(self):
        def convert(command, **options):
            with wave.open(command[-1], "wb") as made:
                made.setnchannels(1)
                made.setsampwidth(2)
                made.setframerate(44100)
                made.writeframes(array.array("h", [1000, -1000, 0, 32767]).tobytes())
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(LOCAL.subprocess, "run", side_effect=convert):
            target = os.path.join(folder, "soft.wav")
            LOCAL.quieter("/System/Library/Sounds/Glass.aiff", target, 0.5)
            with wave.open(target, "rb") as sound:
                self.assertEqual(list(array.array("h", sound.readframes(4))), [500, -500, 0, 16383])

    def test_chime_and_voice_are_both_made_quieter(self):
        made = []

        def quieter(source, target, volume):
            made.append((os.path.basename(source), os.path.basename(target), volume))
            with open(target, "wb"):
                pass
        with mock.patch.object(alerts, "quieter", side_effect=quieter):
            played = [os.path.basename(path) for path in self.call(places=PLACES, volume=0.3)]
        self.assertEqual(made, [("Glass.aiff", "chime.wav", 0.3), (played[1], played[1], 0.3)])
        self.assertEqual(played[0], "chime.wav")
        with mock.patch.object(alerts, "quieter", side_effect=OSError):
            self.assertEqual(self.call(places=PLACES, volume=0.3)[0], "/System/Library/Sounds/Glass.aiff")
        self.assertEqual(self.logs, ["A sound could not be made quieter (OSError)."] * 2)

    def test_voice_off_is_one_chime(self):
        self.assertEqual(len(self.call(speaks=False)), 1)
        self.assertEqual(self.commands, [])

    def test_one_call_says_how_many_more_wait(self):
        for count, words in ((1, b" One more waits on the cards."), (2, b" 2 more wait on the cards.")):
            self.call(dict(self.row, more=[self.row] * count))
            self.assertTrue(self.commands[-1][1]["input"].endswith(words))


class OwnPlaces(Case):
    def test_a_place_without_an_own_look_keeps_one_by_its_name(self):
        self.assertEqual(LOCAL.own_place(PLACES, "launch"), PLACES["launch"])
        other = LOCAL.own_place(PLACES, "somewhere")
        self.assertEqual(other, LOCAL.own_place(PLACES, "somewhere"))
        self.assertEqual(other["drawing"], "plain")
        self.assertIn(other["chime"], LOCAL.SPARE["chime"])
        self.assertIn(other["voice"], ("Samantha", "Tessa", "Moira"))        # Karen is taken
        self.assertEqual(LOCAL.own_place({}, "launch"), {})

    def test_each_card_names_its_drawing(self):
        say(self.db, "INKHOP ASK a: In the chat?")
        post(self.db, "INKHOP ASK b: In the channel?")
        for places, chat, launch in ((PLACES, "plain", "rocket"), ({}, "", "")):
            alerts.Watcher([alerts.DatabaseSource(self.path)], self.state, self.calls.append, self.logs.append,
                           settings=LOCAL.Settings(places=places)).poll(NOW)
            art = {c["question"]: c["art"] for c in self.cards()}
            if places:
                self.assertEqual(art, {"In the chat?": chat, "In the channel?": launch})
            else:                                       # none named: each card gets a picture of its own
                self.assertEqual(len(set(art.values())), 2)
                for name in art.values():
                    self.assertRegex(name, r"\Ag-[0-9a-f]{20}\Z")


class CardPictures(Case):
    """The picture that the watcher draws for a card without a drawing of your own."""

    def poll(self, *entries, settings=LOCAL.Settings(), completions=()):
        source = alerts.FeedSource(self.feed(entries, completions=list(completions)))
        alerts.Watcher([source], self.state, self.calls.append, self.logs.append, settings=settings).poll(NOW)
        return self.cards()

    def pictures(self):
        folder = os.path.join(self.state, "art")
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def drawn(self, *entries, **how):
        """What the drawing was asked for, one row for each picture."""
        with mock.patch.object(alerts, "draw_picture", wraps=alerts.draw_picture) as draw:
            self.poll(*entries, **how)
        return [call.args for call in draw.call_args_list]

    def test_a_card_gets_a_private_page_that_the_card_window_accepts(self):
        secret = dict(Feed.entry, question="Zebra secret: may we delete it?")
        card, = self.poll(secret)
        self.assertRegex(card["art"], r"\Ag-[0-9a-f]{20}\Z")
        self.assertEqual(self.pictures(), [card["art"] + ".html"])
        path = os.path.join(self.state, "art", card["art"] + ".html")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode), 0o700)
        with open(path, "rb") as handle:
            raw = handle.read()
        page = raw.decode("utf-8")
        self.assertLessEqual(len(raw), 512 * 1024)
        self.assertEqual(page.count("<head>"), 1)
        for never in ("http-equiv", "<script", "http:", "https:", "Zebra", "secret"):
            self.assertNotIn(never, page)

    def test_what_is_needed_decides_the_scene(self):
        entries = [dict(Feed.entry, number=n, needs=need) for n, need in
                   enumerate(("approval", "answer", "review"))]
        asked = self.drawn(*entries, completions=[Completions.job])
        self.assertEqual(sorted(row[2] for row in asked), ["answer", "approve", "done", "review"])
        for card_id, place, _, work, teams in asked:
            self.assertIn(card_id, [c["key"] for c in self.cards()])
            self.assertIn(work, [c["question"] for c in self.cards()])
            self.assertEqual(teams, {})

    def test_the_same_card_is_drawn_once(self):
        first, = self.poll(Feed.entry)
        self.assertEqual(self.drawn(Feed.entry), [])
        self.assertEqual(self.cards()[0]["art"], first["art"])

    def test_another_question_or_team_is_another_picture_and_the_old_file_goes(self):
        first, = self.poll(Feed.entry)
        second, = self.poll(dict(Feed.entry, question="Publish it now?"))
        third, = self.poll(dict(Feed.entry, question="Publish it now?"),
                           settings=LOCAL.Settings(teams={"launch": "mug"}))
        self.assertEqual(len({first["art"], second["art"], third["art"]}), 3)
        self.assertEqual(self.pictures(), [third["art"] + ".html"])

    def test_only_its_own_unused_pictures_are_removed(self):
        card, = self.poll(Feed.entry)
        folder = os.path.join(self.state, "art")
        yours = ["rocket.html", "g-short.html", "g-" + "a" * 20 + ".png", "g-" + "b" * 20 + ".html"]
        for name in yours + ["g-" + "c" * 20 + ".html"]:
            with open(os.path.join(folder, name), "w"):
                pass
        self.poll(settings=LOCAL.Settings(places={"elsewhere": {"drawing": "g-" + "b" * 20}}))
        self.assertEqual(self.cards(), [])
        self.assertEqual(self.pictures(), sorted(yours))
        self.assertNotIn(card["art"] + ".html", self.pictures())

    def test_the_object_comes_from_whole_words_and_delete_comes_first(self):
        pictures = sys.modules["inkhop_pictures"]
        for words, kind in (("May I delete the public repo?", "bin"), ("Remove the old package?", "bin"),
                            ("Is this the latest one?", "sheet"), ("A contest in a discarded dustbin", "sheet"),
                            ("May I run the tests?", "flask"), ("Publishing it now?", "rocket"),
                            ("May I install the update?", "box"), ("Which icons?", "tiles"),
                            ("It costs credits", "coin")):
            with self.subTest(words=words):
                self.assertEqual(next(k for k, p in pictures.TOPICS if re.search(p, words.lower())), kind)

    def test_a_new_drawing_version_draws_an_existing_card_again(self):
        first, = self.poll(Feed.entry)
        with mock.patch.object(alerts, "PICTURE_VERSION", alerts.PICTURE_VERSION + 1):
            second, = self.poll(Feed.entry)
        self.assertNotEqual(first["art"], second["art"])
        self.assertEqual(self.pictures(), [second["art"] + ".html"])

    def test_your_own_drawing_comes_first(self):
        card, = self.poll(Feed.entry, settings=LOCAL.Settings(places={"*": {"drawing": "rocket"}}))
        self.assertEqual(card["art"], "rocket")
        self.assertEqual(self.pictures(), [])

    def test_a_picture_that_cannot_be_made_never_costs_a_card(self):
        too_big = "<head>" + "x" * alerts.PICTURE_BYTES
        broken = (mock.Mock(side_effect=ValueError), mock.Mock(return_value="<head>" * 2),
                  mock.Mock(return_value='<head><meta http-equiv="refresh">'),
                  mock.Mock(return_value=too_big), mock.Mock(return_value=None), None)
        for number, draw in enumerate(broken):
            self.state = os.path.join(self.folder, "state-%d" % number)    # no page saved by an earlier case
            with self.subTest(draw=draw), mock.patch.object(alerts, "draw_picture", draw):
                card, = self.poll(Feed.entry)
                self.assertEqual((card["art"], card["question"]), ("", Feed.entry["question"]))
                self.assertEqual(self.pictures(), [])

    def test_a_folder_that_cannot_be_written_never_costs_a_card(self):
        os.makedirs(self.state, mode=0o700, exist_ok=True)
        with open(os.path.join(self.state, "art"), "w"):
            pass                                        # a file where the folder would be
        card, = self.poll(Feed.entry)
        self.assertEqual(card["art"], "")

    def test_teams_come_from_the_settings_and_are_checked(self):
        path = os.path.join(self.folder, "settings.json")
        self.assertEqual(LOCAL.Settings().teams, {})
        for teams, good in (({"shop": "mug"}, True), ({"shop": "unicorn"}, False), ({"": "mug"}, False), ([], False)):
            alerts.write_private(path, {"teams": teams})
            with self.subTest(teams=teams):
                if good:
                    self.assertEqual(LOCAL.read_settings(path).teams, teams)
                else:
                    self.assertRaises(LOCAL.SettingsError, LOCAL.read_settings, path)
        self.assertEqual(sorted(LOCAL.CHARACTERS), sorted(sys.modules["inkhop_pictures"].CAST))

    @unittest.skipUnless(hasattr(tokenize, "FSTRING_START"), "older Pythons refuse this by themselves")
    def test_the_mac_python_can_read_every_module(self):
        """Python 3.9 takes no backslash and no outer quote inside the braces of an f-string."""
        folder = os.path.dirname(ADDON)
        for name in sorted(n for n in os.listdir(folder) if n.endswith(".py")):
            outer = []
            with tokenize.open(os.path.join(folder, name)) as handle:
                for part in tokenize.generate_tokens(handle.readline):
                    if outer and part.type in (tokenize.STRING, tokenize.FSTRING_START):
                        self.assertNotIn("\\", part.string, (name, part.start))
                        self.assertFalse(part.string.lstrip("rfbRFB").startswith(outer[-1]), (name, part.start))
                    if part.type == tokenize.FSTRING_START:
                        outer.append(part.string.lstrip("rfbRFB"))
                    elif part.type == tokenize.FSTRING_END:
                        outer.pop()

    def test_every_module_is_packaged(self):
        folder = os.path.dirname(ADDON)
        with open(os.path.join(folder, "pyproject.toml"), encoding="utf-8") as handle:
            listed = re.search(r"py-modules = \[(.*)\]", handle.read()).group(1)
        self.assertEqual(sorted(re.findall(r'"(\w+)"', listed)),
                         sorted(name[:-3] for name in os.listdir(folder)
                                if name.endswith(".py") and name != "trial.py"))    # not installed, see README


class FurtherLists(Case):
    def work(self, items, updated="2027-01-15T09:59:00Z", **extra):
        path = os.path.join(self.folder, "work.json")
        with open(path, "w") as handle:
            json.dump({"updated": updated, "count": len(items), "items": items, **extra}, handle)
        return path

    def both(self, *items, **extra):
        return alerts.FeedSource(self.feed(items, **extra)), alerts.FeedSource(self.work(items, **extra), "work")

    def test_the_same_number_in_two_lists_is_two_questions(self):
        sources = self.both(Feed.entry)
        (one,), (other,) = [source.read(NOW) for source in sources]
        self.assertEqual([source.name for source in sources], ["feed", "list-work"])
        self.assertEqual(other["key"], "list-work:" + one["key"][len("feed-v2:"):])
        self.assertNotIn("legacy", other)
        watcher = self.watcher(*sources)
        watcher.poll(NOW)
        self.assertEqual(len(self.cards()), 2)
        alerts.write_private(watcher.dismissed_file, {other["key"]: NOW + 1})
        watcher.poll(NOW + 1)
        self.assertEqual([c["key"] for c in self.cards()], [one["key"]])

    def test_finished_jobs_of_two_lists_stay_apart(self):
        (one,), (other,) = [source.read(NOW) for source in self.both(completions=[Completions.job])]
        self.assertTrue(other["key"].startswith("complete:"))
        self.assertNotEqual(one["key"], other["key"])

    def test_trouble_in_one_list_leaves_the_other_alone(self):
        watcher = self.watcher(*self.both(Feed.entry))
        watcher.poll(NOW)
        self.work([Feed.entry], updated="2027-01-15T08:00:00Z")
        watcher.poll(NOW + 1)
        self.assertEqual(sorted(c["stale"] for c in self.cards()), [False, True])
        self.assertEqual(len(self.logs), 1)

    def test_the_name_of_a_place_in_a_list(self):
        side = "openbot://chat/local/agent-1?thread=t1"
        for changes, place in (({}, "launch"), ({"channelName": "", "by": "Writer"}, "Writer"),
                               ({"channelName": "", "where": "chat with Writer"}, "chat with Writer"),
                               ({"channelName": "", "by": "Writer", "where": "Plan (Writer)", "link": side},
                                "Plan (Writer)")):
            with self.subTest(place=place):
                row, = alerts.FeedSource(self.feed([dict(Feed.entry, **changes)])).read(NOW)
                self.assertEqual(row["place"], place)


class LoginItem(unittest.TestCase):
    """launchctl is a stand-in, and the folder is a temporary one."""
    words = ["/usr/bin/python3", "/src/inkhop_alerts.py", "run"]

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.agents = os.path.join(folder.name, "LaunchAgents")
        self.path = os.path.join(self.agents, LOCAL.LABEL + ".plist")
        self.user = "gui/%d" % os.getuid()
        self.commands, self.pauses, self.refusals = [], [], 0

    def launchctl(self, command, **options):
        self.commands.append(command[1:])
        refused = command[1] == "bootstrap" and self.refusals > 0
        self.refusals -= refused
        return mock.Mock(returncode=5 if refused else 0)

    def item(self, on=True):
        LOCAL.login_item(on, self.words, "/state/alerts.log", agents=self.agents, run=self.launchctl,
                         pause=self.pauses.append)

    def test_on_writes_one_file_and_loads_it(self):
        self.item()
        with open(self.path, "rb") as handle:
            self.assertEqual(plistlib.load(handle), {
                "Label": LOCAL.LABEL, "ProgramArguments": self.words, "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
                "EnvironmentVariables": {"PYTHONUNBUFFERED": "1"},
                "StandardOutPath": "/state/alerts.log", "StandardErrorPath": "/state/alerts.log"})
        self.assertEqual(self.commands, [["bootout", self.user + "/" + LOCAL.LABEL], ["bootstrap", self.user, self.path]])
        self.assertEqual((os.listdir(self.agents), self.pauses), ([LOCAL.LABEL + ".plist"], []))

    def test_one_refusal_is_tried_again_and_two_put_the_earlier_item_back(self):
        self.refusals = 1
        self.item()
        self.assertEqual((self.pauses, os.path.exists(self.path)), ([2], True))
        with open(self.path, "rb") as handle:
            earlier = handle.read()
        self.refusals = 2
        with self.assertRaises(LOCAL.LoginError) as caught:
            self.item()
        self.assertIn("System Settings", str(caught.exception))
        with open(self.path, "rb") as handle:
            self.assertEqual(handle.read(), earlier)

    def test_a_file_that_is_not_inkhops_is_left_alone(self):
        os.makedirs(self.agents)
        own = os.path.join(os.path.dirname(self.agents), "own.plist")
        for name, data in ((self.path, plistlib.dumps({"Label": "org.example.other"})), (self.path, b"damaged"),
                           (own, plistlib.dumps({"Label": LOCAL.LABEL}))):
            with open(name, "wb") as out:
                out.write(data)
            if name == own:
                os.symlink(own, self.path)
            for on in (True, False):
                with self.assertRaises(LOCAL.LoginError) as caught:
                    self.item(on)
                self.assertEqual(str(caught.exception), "%s is not InkHop's. It is left alone." % self.path)
            os.unlink(self.path)                      # raises when it was not left there
        self.assertEqual(self.commands, [])

    def test_off_removes_only_that_file(self):
        self.item()
        other = os.path.join(self.agents, "org.example.other.plist")
        with open(other, "wb") as out:
            out.write(b"other")
        self.commands.clear()
        self.item(on=False)
        self.item(on=False)                           # nothing left to remove, and that is fine
        self.assertEqual(self.commands, [["bootout", self.user + "/" + LOCAL.LABEL]] * 2)
        self.assertEqual(os.listdir(self.agents), ["org.example.other.plist"])


class OwnCommands(Case):
    def test_wrong_words_are_refused(self):
        for words, hint in ((("pause", "soon"), "pause takes minutes, such as: pause 30"),
                            (("pause", "0"), "pause takes minutes"), (("voice",), "voice takes on or off"),
                            (("login", "maybe"), "login takes on or off"), (("stop", "now"), "stop takes no further word"),
                            (("run", "fast"), "run takes no further word")):
            with self.subTest(words=words), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                with self.assertRaises(SystemExit) as caught:
                    alerts.main(list(words))
                self.assertEqual(caught.exception.code, 2)
                self.assertIn(hint, err.getvalue())

    def test_the_settings_name_the_lists(self):
        args = alerts.parser().parse_args(["run"])
        settings = LOCAL.Settings(fetch=("/usr/bin/ssh",), lists=(("work", "/tmp/work.json"),), question_colour=COLOUR)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state):
            database, feed, work = alerts.sources(args, settings)
        self.assertEqual((database.name, database.colour), ("database", COLOUR))
        self.assertEqual((feed.name, feed.path), ("feed", os.path.join(self.state, "fetched.json")))
        self.assertEqual((work.name, work.path), ("list-work", "/tmp/work.json"))
        self.assertEqual([source.name for source in alerts.sources(args)], ["database"])

    def test_a_fetched_list_and_a_feed_are_refused_together(self):
        path = os.path.join(self.folder, "settings.json")
        alerts.write_private(path, {"fetch": ["/usr/bin/ssh", "my-server"]})
        self.assertEqual(typed(self.state, "check", "--settings", path, "--feed", "/tmp/open.json"),
                         (2, "settings.json fetches a list already. Leave out --feed, or name the file under lists."))

    def test_check_reports_a_failed_fetch(self):
        args = alerts.parser().parse_args(["check", "--no-db"])
        settings = LOCAL.Settings(fetch=("/usr/bin/ssh", "my-server"))
        fetcher = mock.Mock()
        alerts.private_dir(self.state)
        alerts.write_private(os.path.join(self.state, "fetched.json"),
                             {"updated": "2027-01-15T09:59:00Z", "count": 0, "items": []})
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts, "Fetcher", return_value=fetcher), \
                mock.patch.object(alerts.time, "time", return_value=NOW), mock.patch("builtins.print") as output:
            for trouble, code in (("the command failed (255)", 1), ("", 0)):
                fetcher.once.return_value = trouble
                self.assertEqual(alerts.check(args, settings), code)
        output.assert_any_call("feed: 0 open questions, 0 completed")

    def test_the_login_item_runs_with_the_same_options(self):
        def words(*options):
            return alerts.run_words(alerts.parser().parse_args(["login", "on", *options]))
        self.assertEqual(words(), ["run"])
        self.assertEqual(words("--silent", "--no-cards", "--chime", "Tink", "--settings", "~/own.json",
                               "--feed", "open.json"),
                         ["run", "--silent", "--no-cards", "--chime=Tink", "--feed=" + os.path.abspath("open.json"),
                          "--settings=" + os.path.expanduser("~/own.json")])

    def test_login_needs_the_alerts_to_be_off(self):
        running = alerts.lock(self.state)
        with mock.patch.object(alerts.sys, "platform", "darwin"), mock.patch.object(alerts, "login_item") as item:
            self.assertEqual(typed(self.state, "login", "on"),
                             (1, "Stop the alerts first. macOS then starts them itself."))
            item.assert_not_called()
            running.close()
            self.assertEqual(typed(self.state, "login", "on"), (0, "Alerts start at login, and they are on now."))
            item.assert_called_once_with(True, [sys.executable, os.path.abspath(ADDON), "run"],
                                         os.path.join(self.state, "alerts.log"), replace=False,
                                         program=[sys.executable, os.path.abspath(ADDON)])
            item.side_effect = LOCAL.LoginError("It is left alone.")
            self.assertEqual(typed(self.state, "login", "off"), (1, "It is left alone."))
        with mock.patch.object(alerts.sys, "platform", "linux"):
            self.assertEqual(typed(self.state, "login", "on"), (2, "Alerts run on macOS only."))

    def test_a_long_log_is_emptied(self):
        path = os.path.join(self.folder, "alerts.log")
        alerts.shorten(path)                          # not there yet, and that is fine
        with open(path, "w") as handle:
            handle.write("x" * 10)
        for most, size in ((10, 10), (9, 0)):
            alerts.shorten(path, most)
            self.assertEqual(os.path.getsize(path), size)


if __name__ == "__main__":
    unittest.main()
