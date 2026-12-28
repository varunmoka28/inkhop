"""Silent checks for the OpenBot Mac alerts add-on. No sound, no window, no real database.

Run from the repository root: python3 -m unittest tests.test_alerts
"""
import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

ADDON = os.path.join(os.path.dirname(__file__), "..", "addons", "openbot-mac", "inkhop_alerts.py")
SPEC = importlib.util.spec_from_file_location("inkhop_alerts", ADDON)
alerts = importlib.util.module_from_spec(SPEC)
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


def activity(db, kind, sequence, request, turn="turn-1", thread=MAIN):
    db.execute("insert into projection_thread_activities values (?,?,?,?,?,?)",
               (thread, turn, kind, json.dumps({"turnId": turn, "requestId": request}), AT, sequence))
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

    def feed(self, items, updated="2027-01-15T09:59:00Z"):
        path = os.path.join(self.folder, "open.json")
        with open(path, "w") as handle:
            json.dump({"updated": updated, "count": len(items), "items": items}, handle)
        return path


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


if __name__ == "__main__":
    unittest.main()
