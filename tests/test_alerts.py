"""Silent checks for the OpenBot Mac alerts add-on. No sound, no window, no real database.

Run from the repository root: python3 -m unittest tests.test_alerts
"""
import contextlib
import importlib.util
import io
import json
import os
import plistlib
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

ADDON_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "addons", "openbot-mac"))
if ADDON_DIR not in sys.path:
    sys.path.insert(0, ADDON_DIR)
ADDON = os.path.join(ADDON_DIR, "inkhop_alerts.py")
SPEC = importlib.util.spec_from_file_location("inkhop_alerts", ADDON)
alerts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(alerts)
import inkhop_identity
import inkhop_local
import inkhop_pictures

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


def card(request, turn="turn-1", question="Pick one?", resolution=None, secret=False, at=AT, **flags):
    """A question_prompt message as OpenBot stores it."""
    return {"text": "INKHOP ASK never: from prompt text", "createdAt": at, "status": "completed",
            "itemType": "question_prompt", "turnId": turn,
            "questionPrompt": {"requestId": request, "resolution": resolution, "questions": [
                {"id": "q", "header": "Choice", "question": question, "isSecret": secret, "options": None}]}, **flags}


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

    def feed(self, items, updated="2027-01-15T09:59:00Z", **extra):
        path = os.path.join(self.folder, "open.json")
        with open(path, "w") as handle:
            json.dump({"updated": updated, "count": len(items), "items": items, **extra}, handle)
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

    def test_removed_markers_neither_ask_nor_close(self):
        say(self.db, "INKHOP ASK live: Still open?")
        post(self.db, "INKHOP ASK shared: Channel open?")
        for flag in ("deleted", "superseded", "archived"):
            ask = "INKHOP ASK %s: Gone?" % flag
            for text in (ask, "INKHOP DONE live"):
                store(self.db, {"text": text, "createdAt": AT, "status": "completed", flag: True}, "assistant", MAIN)
            for text in (ask, "INKHOP DONE shared"):
                post(self.db, text, **{flag: True})                                        # flag on the entry
                post(self.db, message={"text": text, "createdAt": AT, "status": "completed", flag: True})
        self.assertEqual(sorted(i["question"] for i in self.items()), ["Channel open?", "Still open?"])

    def test_removed_prompts_do_not_ring(self):
        for number, flag in enumerate(("deleted", "superseded", "archived")):
            prompt(self.db, number, **{flag: True})
            post(self.db, message=card(10 + number), **{flag: True})
            post(self.db, message=dict(card(20 + number), **{flag: True}))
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

    def test_a_live_replacement_survives_the_removed_prompt(self):
        for number, flag in enumerate(("deleted", "superseded", "archived")):
            turn = "turn-%d" % number
            prompt(self.db, number, turn=turn, question="Old %s?" % flag, **{flag: True})
            prompt(self.db, number, turn=turn, question="New %s?" % flag)
            post(self.db, message=card(10 + number, turn=turn, question="Old channel %s?" % flag), **{flag: True})
            post(self.db, message=card(10 + number, turn=turn, question="New channel %s?" % flag))
        self.assertEqual(sorted(i["question"] for i in self.items()), sorted(
            "New %s%s?" % (where, flag) for where in ("", "channel ")
            for flag in ("deleted", "superseded", "archived")))

    def test_a_removed_prompt_without_resolution_blocks_its_stale_event(self):
        for number, flag in enumerate(("deleted", "superseded", "archived")):
            bare = card(number, **{flag: True})
            del bare["questionPrompt"]["resolution"]
            store(self.db, bare, "assistant", MAIN)
            activity(self.db, "prompt.requested", number, number)
            channel_bare = card(10 + number)
            del channel_bare["questionPrompt"]["resolution"]
            post(self.db, message=channel_bare, **{flag: True})
            activity(self.db, "prompt.requested", 10 + number, 10 + number, thread=SESSION)
        self.assertEqual(self.items(), [])

    def test_a_removed_channel_prompt_is_not_revived_by_its_thread_copy(self):
        prompt(self.db, 0, thread=SESSION, superseded=True)
        post(self.db, message=card(0), superseded=True)
        activity(self.db, "prompt.requested", 1, 0, thread=SESSION)
        self.assertEqual(self.items(), [])

    def test_a_removed_thread_copy_does_not_hide_the_live_channel_prompt(self):
        prompt(self.db, 0, thread=SESSION, superseded=True)
        post(self.db, message=card(0, question="Ship it?"))
        self.assertEqual([i["question"] for i in self.items()], ["Ship it?"])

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

    def test_check_reports_both_kinds(self):
        say(self.db, "INKHOP ASK a: Ready?\n" + self.line)
        args = mock.Mock(no_db=False, db=self.path, feed=None)
        with mock.patch.object(alerts.time, "time", return_value=NOW), mock.patch("builtins.print") as output:
            self.assertEqual(alerts.check(args), 0)
        output.assert_any_call("database: 1 open questions, 1 completed")
        output.assert_any_call("  Completed: chat with Writer: Draft ready.")

    def test_check_names_asks_where_a_person_wrote_since(self):
        def later(minute):
            return "2027-01-15T09:%02d:00.000Z" % minute

        def typed(text, minute, **fields):
            store(self.db, dict({"text": text, "createdAt": later(minute), "status": "completed", "source": "user"},
                                **fields), "user", MAIN)

        def printed():
            args = mock.Mock(no_db=False, db=self.path, feed=None)
            with mock.patch.object(alerts.time, "time", return_value=NOW), mock.patch("builtins.print") as output:
                self.assertEqual(alerts.check(args), 0)
            return [c.args[0].split("INKHOP DONE ")[1] for c in output.call_args_list if "INKHOP DONE" in c.args[0]]

        typed("Good morning", 0, senderMember={"id": "person"})
        say(self.db, "INKHOP ASK a: Which colour?", at=later(1))
        post(self.db, "INKHOP ASK b: Which size?", at=later(1))
        typed("Report", 2)                                                       # a routine or a teammate
        post(self.db, "Working on it", at=later(2))                              # an agent
        self.assertEqual(printed(), [])
        typed("Fix the door first", 3, senderMember={"id": "person"})
        self.assertEqual(printed(), ["a"])
        post(self.db, "Large", kind="user", agent="person", at=later(3))
        self.assertEqual(sorted(printed()), ["a", "b"])
        post(self.db, "INKHOP ASK c: Which handle?", at=later(3))
        post(self.db, "Round", kind=None, agent="local-user:1", at=later(4))      # a person without a kind
        self.assertEqual(sorted(printed()), ["a", "b", "c"])
        post(self.db, "INKHOP DONE c", at=later(4))
        say(self.db, "INKHOP ASK a: Which colour for the door?", at=later(4))     # asked again after those words
        self.assertEqual(printed(), ["b"])
        post(self.db, "INKHOP DONE b", at=later(4))
        self.assertEqual(printed(), [])
        self.assertEqual([i["question"] for i in self.items()], ["Which colour for the door?"])

    def test_unusable_database_channel_keeps_manual_choice_without_lead(self):
        channel(self.db, "blank", name="   ", leadAgentId=AGENT)
        channel(self.db, "hidden", name="[[draft]]", leadAgentId=AGENT)
        channel(self.db, "child", name="draft", parentChannelId="hidden")
        for cid in ("blank", "hidden", "child", "channel-1"):
            post(self.db, "INKHOP ASK a: Ready?\n" + self.line, channel_id=cid)
        items = self.items()
        for completed in (False, True):
            routes = [(i["channel"], i["thread"], i["link"]) for i in items if ("summary" in i) == completed]
            self.assertCountEqual(routes, [("", "", "")] * 3 + [("launch", "", self.job["link"])])

    def test_channel_route_requires_a_usable_name(self):
        for name, thread in ((None, "draft"), ("", "draft"), (" ", "draft"), ("[[volm 1]]", "draft"),
                             (7, "draft"), (" ", ""), ("[[draft]]", "")):
            route = dict(channelName=name, channelThread=thread, switchLink=self.job["switchLink"])
            path = self.feed([dict(Feed.entry, **route)], completions=[dict(self.job, **route)])
            question, = alerts.FeedSource(path).read(NOW)
            self.assertEqual((question["question"], question["link"]), ("May I?", ""))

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

    def test_long_question_is_whole_on_the_card_and_short_in_speech(self):
        long = "q" * 400 + "?"
        found = alerts.FeedSource(self.feed([dict(self.entry, question=long)])).read(NOW)[0]
        self.assertEqual(found["body"], long)
        self.assertLessEqual(len(found["question"]), alerts.QUESTION_CHARS)

    def test_terms_stay_out_of_speech_and_keep_their_labels(self):
        entry = dict(self.entry, question="May I?", yes="go", no="stop")
        found = alerts.FeedSource(self.feed([entry])).read(NOW)[0]
        self.assertEqual(found["question"], "May I?")
        self.assertEqual(found["body"], "May I?\nYes means: go\nNo means: stop")

    def test_long_names_places_and_questions_keep_separate_cards(self):
        def key(**changes):
            return alerts.FeedSource(self.feed([dict(self.entry, **changes)])).read(NOW)[0]["key"]
        for field, length in (("by", 40), ("place", 200)):
            self.assertNotEqual(key(**{field: "x" * length + "a"}), key(**{field: "x" * length + "b"}), field)
            self.assertNotEqual(key(**{field: "x" * length}), key(**{field: "x" * length + "b"}), field)
        self.assertNotEqual(key(number="9" * 40 + "1"), key(number="9" * 40 + "2"))
        self.assertNotEqual(key(number=None, question="q" * 250 + "a"), key(number=None, question="q" * 250 + "b"))
        self.assertTrue(key(by="x" * 39).startswith("feed-v2:"))

    def test_unnumbered_questions_with_different_terms_keep_separate_cards(self):
        entry = dict(self.entry, number=None, question="Approve the order?")
        for field in ("for", "purpose", "cost", "advice", "options", "option", "yes", "no"):
            with self.subTest(field=field):
                self.state = os.path.join(self.folder, "both-" + field)
                path = self.feed([dict(entry, **{field: "10"}), dict(entry, **{field: "100"})])
                watcher = self.watcher(alerts.FeedSource(path))
                watcher.poll(NOW)
                self.assertEqual(len(self.cards()), 2)

    def test_dismissed_terms_do_not_hide_a_later_question_with_other_terms(self):
        entry = dict(self.entry, number=None, question="Approve the order?")
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        self.feed([dict(entry, cost="10")])
        watcher.poll(NOW + 5)
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({self.cards()[0]["mark"]: NOW + 6}, handle)
        watcher.poll(NOW + 10)
        self.assertEqual(self.cards(), [])
        self.feed([dict(entry, cost="100")])
        watcher.poll(NOW + 15)
        watcher.poll(NOW + 20)
        self.assertEqual([c["question"] for c in self.cards()], ["Approve the order?\nCost: 100"])

    def test_terms_leave_numbered_and_term_free_keys_unchanged(self):
        def key(**changes):
            return alerts.FeedSource(self.feed([dict(self.entry, **changes)])).read(NOW)[0]["key"]
        self.assertEqual(key(cost="10"), key(cost="100"))
        self.assertTrue(key(cost="10").startswith("feed-v2:"))
        base = key(number=None)
        self.assertEqual(key(number=None, cost=" ", advice=7, options=["a"]), base)
        self.assertEqual(key(number=None, cost="10  EUR"), key(number=None, cost="10 EUR"))
        self.assertNotEqual(key(number=None, cost="10"), key(number=None, advice="10"))

    def test_old_dismissals_at_the_cut_length_hide_nothing(self):
        text = "q" * 250
        cases = {"by": (dict(self.entry, by="x" * 40 + "a"), dict(self.entry, by="x" * 40 + "b"),
                        "feed:c1:%s:#1" % ("x" * 40)),
                 "place": (dict(self.entry, place="p" * 200 + "a"), dict(self.entry, place="p" * 200 + "b"),
                           "feed:%s::#1" % ("p" * 200)),
                 "number": (dict(self.entry, number="9" * 40 + "a"), dict(self.entry, number="9" * 40 + "b"),
                            "feed:c1::#" + "9" * 40),
                 "text": (dict(self.entry, number=None, question=text + "a"),
                          dict(self.entry, number=None, question=text + "b"),
                          "feed:c1::q" + alerts.digest(text))}
        for field, (first, second, old) in cases.items():
            with self.subTest(field=field):
                self.state = os.path.join(self.folder, field)
                self.calls.clear()
                os.makedirs(self.state)
                with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
                    json.dump({old: NOW}, handle)
                path = self.feed([first, second])
                watcher = self.watcher(alerts.FeedSource(path))
                watcher.poll(NOW)
                self.assertEqual(len(self.cards()), 2)

    def test_dismissing_one_long_name_leaves_the_other_after_restart(self):
        first = dict(self.entry, by="x" * 40 + " east", question="Deploy east?")
        second = dict(self.entry, by="x" * 40 + " west", question="Deploy west?")
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        self.feed([first])
        watcher.poll(NOW + 5)
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({self.cards()[0]["key"]: NOW + 6}, handle)
        watcher.poll(NOW + 10)
        self.feed([first, second])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW + 15)
        self.assertEqual([c["question"] for c in self.cards()], ["Deploy west?"])

    def test_colons_never_make_two_questions_share_one_dismissal(self):
        west = dict(self.entry, place="ops:west", by="Sam", number=7, question="Deploy west?")
        other = dict(self.entry, place="ops", by="west:Sam", number=7, question="Delete the logs?")
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        self.feed([west])
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({self.cards()[0]["key"]: NOW + 11}, handle)
        self.feed([west, other])
        watcher.poll(NOW + 15)
        watcher.poll(NOW + 20)
        self.assertEqual([c["question"] for c in self.cards()], ["Delete the logs?"])
        self.assertEqual([i["question"] for i in self.calls], ["Deploy west?", "Delete the logs?"])

    def test_an_old_colliding_dismissal_hides_neither_question_on_any_read(self):
        west = dict(self.entry, place="ops:west", by="Sam", number=7, question="Deploy west?")
        other = dict(self.entry, place="ops", by="west:Sam", number=7, question="Delete the logs?")
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        with open(os.path.join(self.state, "dismissed.json"), "w") as handle:
            json.dump({"feed:ops:west:Sam:#7": NOW}, handle)     # saved by the old code; could mean either one
        self.feed([west, other])
        watcher.poll(NOW + 5)
        self.assertEqual(len(self.cards()), 2)

    def test_a_key_without_colons_migrates_old_dismissals(self):
        found = alerts.FeedSource(self.feed([dict(self.entry, by="Sam")])).read(NOW)[0]
        self.assertTrue(found["key"].startswith("feed-v2:"))
        self.assertEqual(found["legacy"], "feed:c1:Sam:#1")

    def test_a_repeated_item_rings_with_the_words_on_its_card(self):
        path = self.feed([])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        self.feed([dict(self.entry, question="Old words?"), dict(self.entry, question="New words?")])
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        self.assertEqual([i["question"] for i in self.calls], ["New words?"])
        self.assertEqual([c["question"] for c in self.cards()], ["New words?"])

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


class Mascots(Case):
    def setUp(self):
        super().setUp()
        self.pack = os.path.join(self.folder, "pack")
        patch = mock.patch.object(alerts, "PACK", self.pack)
        patch.start()
        self.addCleanup(patch.stop)

    def install(self):
        for sender in alerts.SENDERS:
            os.makedirs(os.path.join(self.pack, sender))
            for action in alerts.ACTIONS:
                open(os.path.join(self.pack, sender, action + ".gif"), "w").close()

    def runs(self, provider, model):
        self.db.execute("update projection_agents set agent_json=? where agent_id=?",
                        (json.dumps({"name": "Writer", "provider": provider, "model": model}), AGENT))
        self.db.commit()

    def shown(self, *sources):
        self.watcher(*sources).poll(NOW)
        return sorted(c["mascot"] for c in self.cards())

    def test_provider_and_model_name_the_sender(self):
        for provider, model, sender in (("claude", "claude-sonnet-5-6", "claude"), ("codex", "gpt-6.3-astra", "codex"),
                                        ("copilot", "claude-opus-5-6", "copilot"),
                                        ("opencode", "opencode/qwen3-coder", "qwen"),
                                        ("cursor", "gpt-5", "gpt"), ("grok", "", "grok"),
                                        ("opencode", "opencode/nemotron-3.5-lightning-free", ""), (None, None, "")):
            self.assertEqual(alerts.model_sender({"provider": provider, "model": model}), sender, (provider, model))

    def test_database_cards_use_the_agents_model_and_the_request(self):
        self.install()
        self.runs("codex", "gpt-6.3-astra")
        say(self.db, "INKHOP ASK a [approval]: One?\nINKHOP ASK r [review]: Two?\nINKHOP ASK q: Three?")
        post(self.db, "INKHOP COMPLETE job-1: Done.")
        self.assertEqual(self.shown(), ["codex/approval", "codex/completed", "codex/question", "codex/review"])

    def test_feed_cannot_name_a_picture_and_keeps_one_sender_per_caller(self):
        self.install()
        entry = dict(Feed.entry, needs="../../x", mascot="../../x/y", sender="../..", model="claude",
                     provider="claude")
        path = self.feed([dict(entry, number=n, by="Writer") for n in (1, 2)])
        first, second = self.shown(alerts.FeedSource(path))
        sender, action = first.split("/")
        self.assertEqual((second, action), (first, "question"))
        self.assertEqual(sender, alerts.SENDERS[int(alerts.digest("Writer in #launch"), 16) % len(alerts.SENDERS)])

    def test_without_the_pack_cards_still_carry_mascot_and_icon_fallback(self):
        self.runs("claude", "claude-sonnet-5-6")
        say(self.db, "INKHOP ASK a: One?")
        self.assertEqual(self.shown(), ["claude/question"])
        self.assertIn(self.cards()[0]["icon"], alerts.ICONS)

    def test_card_window_allows_the_same_names(self):
        with open(os.path.join(os.path.dirname(ADDON), "cards.swift"), encoding="utf-8") as handle:
            source = handle.read()
        for name, values in (("mascotSenders", alerts.SENDERS), ("mascotActions", alerts.ACTIONS)):
            listed = source.split("let %s = [" % name)[1].split("]")[0]
            self.assertEqual(tuple(json.loads("[%s]" % listed)), values)


class Privacy(Case):
    def test_flagged_questions_name_nothing(self):
        flags = ("private", "isPrivate", "hidden", "isHidden", "sensitive", "isSensitive", "redacted", "isRedacted")
        for number, flag in enumerate(flags):
            prompt(self.db, number, question="Secret words %d?" % number, **{flag: True})
        prompt(self.db, 90, question="Internal copy flagged?", thread=SESSION, visibility="private")
        post(self.db, message=card(90, question="Internal copy flagged?"))
        post(self.db, message=card(91, question="Envelope flagged?"), sensitive=True)
        post(self.db, "INKHOP ASK go: A private line?", hidden=True)
        found = self.items()
        self.assertEqual(len(found), len(flags) + 2)
        for i in found:
            self.assertEqual((i["question"], i["caller"], i["link"], i["channel"], i["thread"]),
                             (alerts.GENERIC_PROMPT, "OpenBot", "", "", ""))

    def test_flagged_feed_rows_name_nothing(self):
        row = {"where": "#launch", "place": "p1", "question": "Secret words?", "by": "Writer", "cost": "9"}
        done = {"completionId": "job-1", "summary": "Private result.", "by": "Writer", "where": "#launch",
                "place": "p1", "at": "2027-01-15T09:00:00Z", "private": True}
        path = self.feed([dict(row, redacted=True)], completions=[done])
        found = alerts.FeedSource(path).read(NOW)
        self.assertEqual([(i["question"], i["caller"], i.get("body")) for i in found],
                         [(alerts.GENERIC_PROMPT, "OpenBot", None)])

    def test_an_agent_question_shows_every_term_and_a_private_one_shows_none(self):
        row = {"where": "#launch", "place": "p1", "question": "May I create the agent 2_Review Helper?",
               "by": "Writer", "number": 2, "cost": "99", "yes": "It checks. " * 40 + "End.", "channelName": "launch"}
        shown = alerts.shown_facts(alerts._feed_item(row))
        self.assertIn("Cost: 99", shown)
        self.assertIn("Full Yes means: It checks.", shown)
        self.assertTrue(shown.endswith("End."))
        hidden = alerts._feed_item(dict(row, private=True))
        self.assertNotIn("extraFacts", hidden)
        self.assertNotIn("99", alerts.shown_facts(hidden))

    def test_the_saved_private_table_is_applied(self):
        prompt(self.db, 0, question="Remembered as private?")
        post(self.db, "INKHOP ASK go: Also private?")
        row = {"where": "#launch", "place": "p1", "question": "May I create the agent 2_Review Helper?",
               "by": "Writer", "number": 2, "cost": "99", "yes": "spends 99", "serverName": "Remote",
               "channelName": "launch", "folders": ["PrivateFolder"], "pinned": True}
        private = {alerts.local_key("native", ("thread", MAIN), "turn-1", "n0"): NOW,
                   alerts.local_key("ask", "channel", "channel-1", AGENT, "go"): NOW,
                   "feed-v2:" + alerts.question_identity('["p1","Writer"]', 2): NOW}
        os.makedirs(self.state)
        with open(os.path.join(self.state, "state.json"), "w") as handle:
            json.dump({"called": {}, "dismissed": {}, "private": private}, handle)
        watcher = self.watcher(alerts.DatabaseSource(self.path), alerts.FeedSource(self.feed([row])))
        watcher.poll(NOW)
        cards = self.cards()
        self.assertEqual(len(cards), 3)
        for c in cards:
            self.assertEqual(c["question"], alerts.GENERIC_PROMPT)
            self.assertNotIn("99", c["question"])
            self.assertNotIn("Writer", c["title"])
            self.assertEqual((c["serverName"], c["folders"], c["pinned"], c["link"]), ("", [], False, ""))
            self.assertNotIn("agentName", c)
            self.assertNotIn("agentFacts", c)

    def test_private_feed_card_hides_origin_and_v1_rejects_all_privacy_flags(self):
        row = {"where": "#launch", "place": "p1", "question": "Secret?", "by": "Writer", "cost": "9",
               "serverName": "Remote", "channelName": "launch", "folders": ["TeamA"], "pinned": True, "private": True}
        watcher = self.watcher(alerts.FeedSource(self.feed([row])))
        watcher.poll(NOW)
        c = self.cards()[0]
        self.assertEqual((c["question"], c["serverName"], c["folders"], c["pinned"], c["channel"], c["link"]),
                         (alerts.GENERIC_PROMPT, "", [], False, "", ""))
        self.assertNotIn("Writer", c["title"])
        # Version 1 feeds reject every privacy flag and visibility=private.
        base = {"where": "#launch", "place": "srv/c1", "at": "2027-01-15T09:59:00Z",
                "identity": "request-v1:" + ("b" * 64), "question": "Ship?", "needs": "approval",
                "by": "Writer", "historical": False, "link": "openbot://chat/srv/agent-1",
                "channelName": "launch", "channelThread": ""}
        for extra in ({"isPrivate": True}, {"secret": True}, {"isHidden": True}, {"isSensitive": True},
                      {"isRedacted": True}, {"visibility": "private"}):
            with self.subTest(extra=extra):
                payload = {"schemaVersion": 1, "updated": "2027-01-15T10:00:00Z", "partial": False,
                           "count": 1, "hiddenCount": 0, "openCount": 1, "reviewCount": 0,
                           "items": [dict(base, **extra)], "completions": []}
                path = os.path.join(self.folder, "v1priv.json")
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)
                with self.assertRaises(alerts.SourceError):
                    alerts.FeedSource(path).read(NOW)

    def test_private_feed_question_with_cost_or_long_text_stays_redacted_when_flag_drops(self):
        costed = {"where": "#launch", "place": "p1", "question": "Approve the order?",
                  "by": "Writer", "number": 10, "cost": "42 EUR"}
        long_q = {"where": "#launch", "place": "p1", "question": "Secret detail " + ("x" * 260) + "?",
                  "by": "Writer", "number": 11}
        path = self.feed([dict(costed, private=True), dict(long_q, private=True)])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        # Re-sent without the privacy flag: must still hide full text, cost, and sender.
        self.feed([costed, long_q])
        watcher.poll(NOW + 5)
        cards = self.cards()
        self.assertEqual(len(cards), 2)
        for c in cards:
            self.assertEqual(c["question"], alerts.GENERIC_PROMPT)
            self.assertNotIn("42 EUR", c["question"])
            self.assertNotIn("Secret detail", c["question"])
            self.assertNotIn("Writer", c["title"])
            self.assertEqual((c["channel"], c["link"]), ("", ""))

    def test_private_feed_card_does_not_use_saved_asker_face(self):
        faces_dir = os.path.join(self.state, "faces")
        os.makedirs(faces_dir)
        # Invented 1x1 PNG bytes.
        png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
               b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82")
        with open(os.path.join(faces_dir, "writer-face.png"), "wb") as handle:
            handle.write(png)
        with open(os.path.join(faces_dir, "faces.json"), "w", encoding="utf-8") as handle:
            json.dump({"channels": {}, "agents": {"writer": "writer-face.png"}}, handle)
        priv = {"where": "chat with Writer", "place": "p1", "question": "Secret?", "by": "Writer",
                "number": 20, "private": True}
        pub = {"where": "chat with Writer", "place": "p2", "question": "Public?", "by": "Writer",
               "number": 21}
        watcher = self.watcher(alerts.FeedSource(self.feed([priv, pub])))
        watcher.poll(NOW)
        cards = {c["question"]: c for c in self.cards()}
        priv_art = os.path.join(self.state, "art", cards[alerts.GENERIC_PROMPT]["art"] + ".html")
        pub_art = os.path.join(self.state, "art", cards["Public?"]["art"] + ".html")
        with open(priv_art, encoding="utf-8") as handle:
            self.assertNotIn("data:image/png;base64,", handle.read())
        with open(pub_art, encoding="utf-8") as handle:
            self.assertIn("data:image/png;base64,", handle.read())


class FullerMarks(Case):
    def test_its_crosses_apply_and_state_tables_stay_valid(self):
        prompt(self.db, 0, question="Crossed there?")
        old = NOW - 30 * 86400
        dismissed = {alerts.local_key("native", ("thread", MAIN), "turn-1", "n0"): NOW, "feed:elsewhere::#1": old}
        os.makedirs(self.state)
        with open(os.path.join(self.state, "state.json"), "w") as handle:
            json.dump({"called": {"ask:unmatched": NOW}, "dismissed": dismissed}, handle)
        self.watcher(alerts.DatabaseSource(self.path)).poll(NOW)
        self.assertEqual(self.cards(), [])
        with open(os.path.join(self.state, "state.json")) as handle:
            saved = json.load(handle)
        self.assertNotIn("feed:elsewhere::#1", saved["dismissed"])
        self.assertIn("ask:unmatched", saved["called"])

    def test_an_unreadable_state_is_never_overwritten(self):
        os.makedirs(self.state)
        path = os.path.join(self.state, "state.json")
        for damaged in (b"{half", b"[]", b'{"called": {}}', b'{"called": {}, "dismissed": {"a": "x"}}'):
            with open(path, "wb") as handle:
                handle.write(damaged)
            with self.assertRaises(alerts.StateError):
                self.watcher(alerts.DatabaseSource(self.path))
            err = io.StringIO()
            with mock.patch.object(alerts, "DEFAULT_STATE", self.state), contextlib.redirect_stderr(err), \
                    mock.patch.object(alerts.signal, "signal"):
                args = alerts.parser().parse_args(["run", "--db", self.path, "--no-cards", "--silent"])
                self.assertEqual(alerts.run(args), 1)
                self.assertEqual(alerts.check(args), 1)
            self.assertTrue(err.getvalue().strip())
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), damaged)


class Fetching(Case):
    def listing(self, **more):
        now = datetime.now(timezone.utc).isoformat()
        row = {"where": "a channel", "place": "p1", "question": "May it go on?", "by": "Helper", "number": 1}
        return json.dumps(dict({"updated": now, "items": [row]}, **more)).encode()

    def settings(self, data, mode=0o600):
        path = os.path.join(self.folder, "settings.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.chmod(path, mode)
        return path

    def test_settings_fetch_is_read_and_unknown_entries_are_refused(self):
        found = alerts.read_settings(self.settings({"fetch": ["/bin/cat", "x"], "fetchEvery": 30, "teams": {"ops": "gear"}}))
        self.assertEqual((found.fetch, found.fetch_every, found.teams), (("/bin/cat", "x"), 30, {"ops": "gear"}))
        self.assertEqual(alerts.read_settings(os.path.join(self.folder, "none.json")), alerts.Settings())
        with self.assertRaises(alerts.SettingsError):
            alerts.read_settings(self.settings({"unknownKey": 1}))

    def test_unsafe_or_wrong_settings_are_refused(self):
        for data, mode in (({"fetch": ["cat"]}, 0o600), ({"fetch": "/bin/cat"}, 0o600),
                           ({"fetch": ["/bin/cat"], "fetchEvery": 1}, 0o600), ({"fetch": ["/bin/cat"]}, 0o622)):
            with self.assertRaises(alerts.SettingsError):
                alerts.read_settings(self.settings(data, mode))

    def test_a_fetched_list_becomes_cards_and_a_bad_one_keeps_the_last(self):
        source, target = os.path.join(self.folder, "answer"), os.path.join(self.folder, "fetched.json")
        with open(source, "wb") as handle:
            handle.write(self.listing())
        said = []
        fetcher = alerts.Fetcher((sys.executable, "-c", "import sys; sys.stdout.write(open(sys.argv[1]).read())",
                                  source), 60, lambda raw: alerts.keep_list(raw, target), said.append)
        self.assertEqual(fetcher.once(), "")
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o600)
        items = alerts.FeedSource(target).read(datetime.now(timezone.utc).timestamp())
        self.assertEqual([i["question"] for i in items], ["May it go on?"])
        for bad in (b"not json", self.listing(partial=True), self.listing(count=2),
                    self.listing(updated="2000-01-01T00:00:00Z")):
            with open(source, "wb") as handle:
                handle.write(bad)
            fetcher._next = 0
            self.assertTrue(fetcher.once())
            self.assertEqual(len(alerts.FeedSource(target).read(datetime.now(timezone.utc).timestamp())), 1)
        self.assertTrue(said)

    def test_a_command_that_fails_is_reported(self):
        fetcher = alerts.Fetcher((sys.executable, "-c", "raise SystemExit(3)"), 60,
                                 lambda raw: alerts.keep_list(raw, os.path.join(self.folder, "fetched.json")),
                                 lambda text: None)
        self.assertEqual(fetcher.once(), "the command failed (3)")

    def test_one_invalid_row_refuses_the_whole_list(self):
        target, now = os.path.join(self.folder, "fetched.json"), datetime.now(timezone.utc).timestamp()
        self.assertEqual(alerts.keep_list(self.listing(), target), "")
        good = json.loads(self.listing())
        for bad in ({"items": [{"title": "x"}]}, {"items": good["items"] + [{"title": "x"}]},
                    {"completions": [{"completionId": "job-1"}]}):
            raw = json.dumps(dict(good, **bad)).encode()
            self.assertTrue(alerts.keep_list(raw, target))
            self.assertEqual([i["question"] for i in alerts.FeedSource(target).read(now)], ["May it go on?"])
        said = []
        fetcher = alerts.Fetcher((sys.executable, "-c", "print(%r)" % raw.decode()), 60,
                                 lambda data: alerts.keep_list(data, target), said.append)
        fetcher.once()
        self.assertIn("not a valid list", said[0])
        # One private completed job in an unversioned fetched list is skipped without blocking the list.
        priv_job = {"completionId": "job-9", "summary": "Secret.", "by": "Writer", "where": "#launch",
                    "place": "p1", "at": "2027-01-15T09:00:00Z", "private": True}
        self.assertEqual(alerts.keep_list(json.dumps(dict(good, completions=[priv_job])).encode(), target), "")
        self.assertEqual([i["question"] for i in alerts.FeedSource(target).read(now)], ["May it go on?"])
        # Oversized non-finite JSON numbers like 1e999 are rejected cleanly.
        bad_num = self.listing().replace(b'"number": 1', b'"number": 1e999')
        self.assertEqual(alerts.keep_list(bad_num, target), "it is not a valid list")
        bad_path = os.path.join(self.folder, "badnum.json")
        with open(bad_path, "wb") as handle:
            handle.write(bad_num)
        with self.assertRaises(alerts.SourceError):
            alerts.FeedSource(bad_path).read(now)

    def test_the_first_fetch_obeys_stop_and_ends_what_it_started(self):
        mark = os.path.join(self.folder, "child")
        script = ("import subprocess,sys,time; "
                  "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                  "open(sys.argv[1], 'w').write(str(child.pid)); time.sleep(60)")
        fetcher = alerts.Fetcher((sys.executable, "-c", script, mark), 60,
                                 lambda raw: alerts.keep_list(raw, os.path.join(self.folder, "fetched.json")),
                                 lambda text: None)
        began = time.monotonic()
        fetcher.once(lambda: os.path.exists(mark) and os.path.getsize(mark) > 0)
        self.assertLess(time.monotonic() - began, 10)
        with open(mark) as handle:
            child = int(handle.read())
        for _ in range(50):                  # the orphan is a zombie until init collects it
            try:
                with open("/proc/%d/stat" % child) as handle:
                    if handle.read().rsplit(")", 1)[1].split()[0] == "Z":
                        break
            except (FileNotFoundError, ProcessLookupError):   # it can end between open and read
                break
            time.sleep(0.1)
        else:
            os.kill(child, 9)
            self.fail("the command's own child is still running")

    def test_check_uses_fetch_from_settings_as_the_only_source(self):
        source = os.path.join(self.folder, "answer")
        with open(source, "wb") as handle:
            handle.write(self.listing())
        path = self.settings({"fetch": [sys.executable, "-c",
                                        "import sys; sys.stdout.write(open(sys.argv[1]).read())", source]})
        out = io.StringIO()
        with mock.patch.object(alerts, "DEFAULT_STATE", self.folder), contextlib.redirect_stdout(out):
            self.assertEqual(alerts.main(["check", "--no-db", "--settings", path]), 0)
        self.assertIn("feed: 1 open questions", out.getvalue())


class Login(Case):
    def test_login_item_runs_the_watcher_and_is_removed_again(self):
        ran, agents = [], os.path.join(self.folder, "agents")

        def fake(command, **kwargs):
            ran.append(command[1])
            return mock.Mock(returncode=0)

        alerts.login_item(True, ["/usr/bin/python3", "x.py", "run"], "log", agents=agents, run=fake)
        with open(os.path.join(agents, inkhop_local.LABEL + ".plist"), "rb") as handle:
            saved = plistlib.load(handle)
        self.assertEqual(saved["ProgramArguments"], ["/usr/bin/python3", "x.py", "run"])
        self.assertTrue(saved["RunAtLoad"])
        alerts.login_item(False, [], "log", agents=agents, run=fake)
        self.assertEqual(os.listdir(agents), [])
        self.assertEqual(ran, ["bootout", "bootstrap", "bootout"])

    def test_a_failed_start_leaves_the_earlier_file(self):
        ran, agents = [], os.path.join(self.folder, "agents")

        def works(command, **kwargs):
            return mock.Mock(returncode=0)

        def fails(command, **kwargs):
            ran.append(command[1])
            return mock.Mock(returncode=1 if command[1] == "bootstrap" else 0)

        with self.assertRaises(alerts.LoginError):
            alerts.login_item(True, ["new"], "log", agents=agents, run=fails, pause=lambda s: None)
        self.assertEqual(os.listdir(agents), [])
        alerts.login_item(True, ["/usr/bin/python3", "/tmp/a.py", "run"], "log", agents=agents, run=works,
                          program=["/usr/bin/python3", "/tmp/a.py"])
        path = os.path.join(agents, inkhop_local.LABEL + ".plist")
        with open(path, "rb") as handle:
            before = handle.read()
        ran.clear()
        with self.assertRaises(alerts.LoginError):
            alerts.login_item(True, ["/usr/bin/python3", "/tmp/a.py", "run", "--silent"], "log",
                              agents=agents, run=fails, pause=lambda s: None,
                              program=["/usr/bin/python3", "/tmp/a.py"])
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(os.listdir(agents), [inkhop_local.LABEL + ".plist"])
        # The last bootstrap restarts the restored earlier login item.
        self.assertEqual(ran, ["bootout", "bootstrap", "bootstrap", "bootstrap"])
        # A timeout during bootstrap also restores and restarts the earlier file.
        ran.clear()
        def times_out(command, **kwargs):
            ran.append(command[1])
            if command[1] == "bootstrap" and ran.count("bootstrap") == 1:
                raise alerts.subprocess.TimeoutExpired(command, 30)
            return mock.Mock(returncode=0)
        with self.assertRaises(alerts.LoginError):
            alerts.login_item(True, ["/usr/bin/python3", "/tmp/a.py", "run", "--silent"], "log",
                              agents=agents, run=times_out, pause=lambda s: None,
                              program=["/usr/bin/python3", "/tmp/a.py"])
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual(ran, ["bootout", "bootstrap", "bootstrap"])

    def test_login_refuses_another_copy_unless_replace_requested(self):
        ran, agents = [], os.path.join(self.folder, "agents")

        def works(command, **kwargs):
            ran.append(command[1])
            return mock.Mock(returncode=0)

        alerts.login_item(True, ["/other/venv/bin/inkhop-notifications", "run"], "log", agents=agents, run=works,
                          program=["/other/venv/bin/inkhop-notifications"])
        ran.clear()
        with self.assertRaisesRegex(alerts.LoginError, "--replace-login"):
            alerts.login_item(True, ["/usr/bin/python3", "/mine/inkhop_alerts.py", "run"], "log",
                              agents=agents, run=works, program=["/usr/bin/python3", "/mine/inkhop_alerts.py"])
        with self.assertRaisesRegex(alerts.LoginError, "--replace-login"):
            alerts.login_item(False, [], "log", agents=agents, run=works,
                              program=["/usr/bin/python3", "/mine/inkhop_alerts.py"])
        self.assertEqual(ran, [])
        # With replace=True, takeover succeeds.
        alerts.login_item(True, ["/usr/bin/python3", "/mine/inkhop_alerts.py", "run"], "log",
                          agents=agents, run=works, replace=True,
                          program=["/usr/bin/python3", "/mine/inkhop_alerts.py"])
        self.assertEqual(ran, ["bootout", "bootstrap"])

    def test_login_on_refuses_damaged_state(self):
        os.makedirs(self.state)
        with open(os.path.join(self.state, "state.json"), "wb") as handle:
            handle.write(b"{broken")
        err = io.StringIO()
        args = alerts.parser().parse_args(["login", "on"])
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts, "login_item") as li, contextlib.redirect_stderr(err):
            self.assertEqual(alerts.login(args, False), 1)
        li.assert_not_called()
        self.assertTrue(err.getvalue().strip())

    def test_a_foreign_login_file_is_left_alone(self):
        path = os.path.join(self.folder, inkhop_local.LABEL + ".plist")
        with open(path, "w") as handle:
            handle.write("not ours")
        with self.assertRaises(alerts.LoginError):
            alerts.login_item(False, [], "log", agents=self.folder, run=self.fail)
        self.assertTrue(os.path.exists(path))

    def test_the_login_item_keeps_the_typed_options(self):
        args = alerts.parser().parse_args(["login", "on", "--silent", "--settings", "mine.json"])
        self.assertEqual(alerts.run_words(args), ["run", "--silent", "--settings=" + os.path.abspath("mine.json")])


class StartMode(Case):
    def test_started_with_full_settings_runs_with_all_fields(self):
        path = os.path.join(self.folder, "settings.json")
        with open(path, "w") as handle:
            json.dump({"fetch": ["/bin/cat"], "quietHours": ["00:00", "07:00"], "volume": 0.3}, handle)
        os.chmod(path, 0o600)
        with mock.patch.object(alerts, "DEFAULT_STATE", self.folder), mock.patch.object(alerts.sys, "platform", "darwin"), \
                mock.patch.object(alerts, "run", return_value=0) as run, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(alerts.main(["run"]), 0)
        settings = run.call_args.kwargs["settings"]
        self.assertEqual((settings.fetch, settings.quiet_hours, settings.volume), (("/bin/cat",), (0, 420), 0.3))

    def test_state_tables_are_preserved_across_polls(self):
        os.makedirs(self.state)
        with open(os.path.join(self.state, "state.json"), "w") as handle:
            json.dump({"called": {}, "dismissed": {}, "opened": {"k": NOW}, "private": {"p": NOW}}, handle)
        self.watcher(alerts.FeedSource(self.feed([]))).poll(NOW)
        with open(os.path.join(self.state, "state.json")) as handle:
            saved = json.load(handle)
        self.assertEqual((saved["opened"], saved["private"]), ({"k": NOW}, {"p": NOW}))

    def test_card_window_has_full_r2_and_mascot_hooks(self):
        with open(os.path.join(os.path.dirname(ADDON), "cards.swift"), encoding="utf-8") as handle:
            source = handle.read()
        for words in ("arguments.count == 6", '"cards.lock"', "arguments[4]", "arguments[5]",
                      "func mascotPicture(", "final class Starter:", "applicationDidFinishLaunching",
                      "Seen, still open", "Clear", "Show ", "choose("):
            self.assertIn(words, source)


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


class ChannelRoutingAndSeen(Case):
    def test_sidebar_folders_pinned_and_unique_flags(self):
        folder = os.path.dirname(self.path)
        with open(os.path.join(folder, "openbot-sidebar-layout-v1.json"), "w", encoding="utf-8") as handle:
            json.dump({"sections": [{"id": "f1", "name": "Projects"}],
                       "agentAssignments": {"channel-1": "f1"}}, handle)
        with open(os.path.join(folder, "openbot-sidebar-pins-v1.json"), "w", encoding="utf-8") as handle:
            json.dump({"members": {"owner": {"items": [{"kind": "channel", "id": "channel-1"}]}}}, handle)
        post(self.db, "INKHOP ASK r1: Ready?")
        watcher = self.watcher(alerts.DatabaseSource(self.path))
        watcher.poll(NOW)
        card = self.cards()[0]
        self.assertEqual(card["channel"], "launch")
        self.assertEqual(card["serverName"], "Local")
        self.assertTrue(card["own"])
        self.assertTrue(card["channelUnique"])
        self.assertEqual(card["folders"], ["Projects"])
        self.assertTrue(card["pinned"])

    def test_opened_and_restore_hidden_questions(self):
        post(self.db, "INKHOP ASK s1: Ready?")
        watcher = self.watcher(alerts.DatabaseSource(self.path))
        watcher.poll(NOW)
        key = self.cards()[0]["key"]
        # Opening marks the card as seen (opened=True) without dismissing it.
        with open(os.path.join(self.state, "opened.json"), "w", encoding="utf-8") as handle:
            json.dump({key: NOW + 1}, handle)
        watcher.poll(NOW + 5)
        self.assertTrue(self.cards()[0]["opened"])
        # Dismissing hides it and increments localHiddenCount.
        with open(os.path.join(self.state, "dismissed.json"), "w", encoding="utf-8") as handle:
            json.dump({key: NOW + 6}, handle)
        watcher.poll(NOW + 10)
        self.assertEqual(self.cards(), [])
        with open(os.path.join(self.state, "cards.json"), encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved["status"]["localHiddenCount"], 1)
        # Writing restore.json brings the dismissed question back without ringing again.
        with open(os.path.join(self.state, "restore.json"), "w", encoding="utf-8") as handle:
            json.dump({"all": NOW + 11}, handle)
        watcher.poll(NOW + 15)
        self.assertEqual(len(self.cards()), 1)
        self.assertEqual(self.calls, [])


class FeedV1AndHistory(Case):
    def v1(self, updated="2027-01-15T10:00:00Z", items=(), completions=(), **extra):
        payload = {"schemaVersion": 1, "updated": updated, "partial": False,
                   "count": len(items), "hiddenCount": 0, "openCount": len(items), "reviewCount": 0,
                   "items": list(items), "completions": list(completions)}
        payload.update(extra)
        path = os.path.join(self.folder, "v1.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        return path

    def row(self, hexchar="a", **extra):
        base = {"where": "#launch", "place": "srv/c1", "at": "2027-01-15T09:59:00Z",
                "identity": "request-v1:" + (hexchar * 64), "question": "Ship it?",
                "needs": "approval", "by": "Writer", "historical": False,
                "link": "openbot://chat/srv/agent-1", "channelName": "launch", "channelThread": ""}
        base.update(extra)
        return base

    def test_v1_historical_opened_and_older_snapshot_refusal(self):
        path = self.v1(updated="2027-01-15T09:55:00Z", items=[])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        # Historical question stays visible and quiet; opened flag propagates.
        self.v1(updated="2027-01-15T09:58:00Z", items=[self.row("a", historical=True, opened=True)])
        watcher.poll(NOW + 5)
        watcher.poll(NOW + 10)
        self.assertEqual(len(self.cards()), 1)
        self.assertTrue(self.cards()[0]["opened"])
        self.assertEqual(self.calls, [])
        # Older timestamp is refused; last good card stays marked stale.
        self.v1(updated="2027-01-15T09:56:00Z", items=[])
        watcher.poll(NOW + 15)
        self.assertEqual(len(self.cards()), 1)
        self.assertTrue(self.cards()[0]["stale"])
        # Unversioned replacement after v1 is also refused.
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"updated": "2027-01-15T09:59:00Z", "items": []}, handle)
        watcher.poll(NOW + 20)
        self.assertEqual(len(self.cards()), 1)
        self.assertTrue(self.cards()[0]["stale"])

    def test_v1_hidden_and_review_counts_and_check_exit_code(self):
        path = self.v1(updated=datetime.now(timezone.utc).isoformat(),
                       items=[], hiddenCount=2, openCount=2, reviewCount=1)
        out = io.StringIO()
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), contextlib.redirect_stdout(out):
            code = alerts.main(["check", "--no-db", "--feed", path])
        self.assertEqual(code, 1)
        self.assertIn("2 hidden open questions", out.getvalue())
        self.assertIn("1 awaiting review", out.getvalue())

    def test_edited_messages_are_retired(self):
        post(self.db, "INKHOP ASK e1: Ready?", edited=True)
        post(self.db, "INKHOP ASK e2: Also edited?", editedAt="2027-01-15T09:05:00.000Z")
        post(self.db, "INKHOP ASK e3: Clean?")
        self.assertEqual([i["question"] for i in self.items()], ["Clean?"])


class SoundAndControls(Case):
    def test_quiet_hours_over_midnight_and_own_place(self):
        # 22:00..07:00 over midnight
        with mock.patch.object(inkhop_local.time, "localtime", return_value=time.struct_time((2027, 1, 15, 23, 30, 0, 0, 15, 0))):
            self.assertTrue(inkhop_local.in_quiet_hours((22 * 60, 7 * 60), NOW))
        with mock.patch.object(inkhop_local.time, "localtime", return_value=time.struct_time((2027, 1, 15, 12, 0, 0, 0, 15, 0))):
            self.assertFalse(inkhop_local.in_quiet_hours((22 * 60, 7 * 60), NOW))
        places = {"Launch": {"chime": "Glass", "voice": "Karen", "drawing": "rocket"}, "*": {"drawing": "plain"}}
        self.assertEqual(inkhop_local.own_place(places, "Launch"), {"chime": "Glass", "voice": "Karen", "drawing": "rocket"})
        other = inkhop_local.own_place(places, "Design")
        self.assertEqual(other["drawing"], "plain")
        self.assertIn(other["chime"], inkhop_local.SPARE["chime"])
        self.assertIn(other["voice"], inkhop_local.SPARE["voice"])

    def test_pause_off_on_voice_and_skip_controls(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(alerts.control("pause", "30", self.state), 0)
            paused, speaks = inkhop_local.read_control(os.path.join(self.state, "control.json"), time.time())
            self.assertTrue(paused)
            self.assertTrue(speaks)
            self.assertEqual(alerts.control("voice", "off", self.state), 0)
            paused, speaks = inkhop_local.read_control(os.path.join(self.state, "control.json"), time.time())
            self.assertFalse(speaks)
            self.assertEqual(alerts.control("off", None, self.state), 0)
            self.assertTrue(inkhop_local.read_control(os.path.join(self.state, "control.json"), time.time())[0])
            self.assertEqual(alerts.control("on", None, self.state), 0)
            self.assertFalse(inkhop_local.read_control(os.path.join(self.state, "control.json"), time.time())[0])
        # skip closes finished-job cards only, and only while a watcher holds watch.lock.
        with open(os.path.join(self.state, "cards.json"), "w") as handle:
            json.dump({"cards": [{"mark": "complete:a@" + "0" * 16, "completion": True},
                                 {"mark": "feed-v2:b@" + "0" * 16, "completion": False}]}, handle)
        lock_handle = alerts.lock(self.state)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(alerts.skip(self.state), 0)
            with open(os.path.join(self.state, "dismissed.json")) as handle:
                self.assertEqual(list(json.load(handle)), ["complete:a@" + "0" * 16])
        finally:
            lock_handle.close()


class ColouredListsPicturesAndAgentCard(Case):
    def test_coloured_questions_and_person_reply(self):
        text = r"$\textcolor{#D9480F}{\textsf{May I deploy}}$ $\textcolor{#D9480F}{\textsf{now?}}$"
        self.assertEqual(inkhop_local.coloured_questions(text, "#D9480F"), ["May I deploy now?"])
        self.assertEqual(inkhop_local.need("May I deploy now?"), "approval")
        post(self.db, text)
        found = alerts.DatabaseSource(self.path, colour="#D9480F").read(NOW)
        self.assertEqual([(i["question"], i["needs"]) for i in found], [("May I deploy now?", "approval")])
        # A person's later reply in the channel closes the coloured question.
        seq = self.db.execute("select coalesce(max(sequence), 0) from projection_channel_messages").fetchone()[0] + 1
        self.db.execute("insert into projection_channel_messages (channel_id, sequence, message_json) values (?, ?, ?)", (
            "channel-1", seq, json.dumps({"author": {"kind": "member", "id": "user-1"},
                                          "message": {"createdAt": "2027-01-15T09:10:00.000Z", "text": "Yes"}})))
        self.db.commit()
        self.assertEqual(alerts.DatabaseSource(self.path, colour="#D9480F").read(NOW), [])

    def test_extra_local_lists_keep_separate_keys(self):
        row = {"where": "#ops", "place": "p1", "question": "Go?", "by": "Writer", "number": 1}
        a = os.path.join(self.folder, "a.json")
        b = os.path.join(self.folder, "b.json")
        for p in (a, b):
            with open(p, "w", encoding="utf-8") as handle:
                json.dump({"updated": "2027-01-15T09:59:00Z", "items": [row]}, handle)
        items_a = alerts.FeedSource(a, "work").read(NOW)
        items_b = alerts.FeedSource(b, "home").read(NOW)
        self.assertNotEqual(items_a[0]["key"], items_b[0]["key"])
        self.assertTrue(items_a[0]["key"].startswith("list-work:"))

    def test_pictures_draw_and_agent_creation_card(self):
        html = inkhop_pictures.draw("card-1", "Design", "approve", "Publish the release?", {"design": "pencil"})
        self.assertIn("<svg", html)
        self.assertNotIn("<script", html.lower())
        self.assertEqual(html.count("<head>"), 1)
        row = {"where": "#launch", "place": "srv/c1", "question": "May I create the agent 2_Review Helper?",
               "by": "Captain", "channelName": "launch", "yes": "adds one helper using GPT on your plan limits"}
        path = self.feed([row])
        watcher = self.watcher(alerts.FeedSource(path))
        watcher.poll(NOW)
        card = self.cards()[0]
        self.assertEqual(card["agentName"], "2_Review Helper")
        self.assertIn("Channel: launch", card["agentFacts"])
        self.assertIn("Asked by: Captain", card["agentFacts"])
        self.assertNotIn("Model: not seen", card["agentFacts"])
        self.assertNotIn("Cost: not seen", card["agentFacts"])


class PackagingBuildAndFixes(Case):
    def test_package_metadata_and_installed_paths(self):
        with open(os.path.join(ADDON_DIR, "pyproject.toml"), encoding="utf-8") as handle:
            pyproject = handle.read()
        self.assertIn('version = "3.1.0"', pyproject)
        self.assertIn('license = "MIT"', pyproject)
        self.assertIn('inkhop-notifications = "inkhop_alerts:installed_main"', pyproject)
        self.assertIn('"share/inkhop-notifications" = ["cards.swift"]', pyproject)
        self.assertTrue(alerts.card_source(True).endswith(os.path.join("share", "inkhop-notifications", "cards.swift")))
        self.assertEqual(alerts.card_source(False), os.path.join(ADDON_DIR, "cards.swift"))
        with open(os.path.join(ADDON_DIR, "cards.swift"), encoding="utf-8") as handle:
            swift = handle.read()
        self.assertIn("picture.animates = !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion", swift)

    def test_build_app_refuses_while_watcher_runs(self):
        handle = alerts.lock(self.state)
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = alerts.build_app(os.path.join(ADDON_DIR, "cards.swift"),
                                        app=os.path.join(self.folder, "InkHop Cards.app"), state_dir=self.state)
            self.assertEqual(code, 1)
            self.assertIn("Stop the alerts first", err.getvalue())
        finally:
            handle.close()

    def test_fetcher_closes_process_group_on_interrupt_and_run_handles_sighup(self):
        # Ctrl+C during check/once kills the whole fetch process group in finally, and run handles SIGHUP.
        mark = os.path.join(self.folder, "grandchild")
        script = ("import subprocess,sys,time; "
                  "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                  "open(sys.argv[1], 'w').write(str(child.pid)); time.sleep(60)")
        fetcher = alerts.Fetcher((sys.executable, "-c", script, mark), 60, lambda raw: "", lambda text: None)

        def interrupt_once_started():
            if os.path.exists(mark) and os.path.getsize(mark) > 0:
                raise KeyboardInterrupt()
            return False

        with self.assertRaises(KeyboardInterrupt):
            fetcher.once(interrupt_once_started)
        self.assertIsNone(fetcher.process)
        with open(mark, encoding="utf-8") as handle:
            child = int(handle.read())
        for _ in range(50):
            try:
                with open("/proc/%d/stat" % child, encoding="utf-8") as handle:
                    if handle.read().rsplit(")", 1)[1].split()[0] == "Z":
                        break
            except FileNotFoundError:
                break
            time.sleep(0.1)
        else:
            os.kill(child, 9)
            self.fail("grandchild survived KeyboardInterrupt in Fetcher.once()")

        # Verify run() registers SIGHUP alongside SIGINT and SIGTERM.
        registered = []
        with mock.patch.object(alerts, "DEFAULT_STATE", self.state), \
                mock.patch.object(alerts.signal, "signal", side_effect=lambda sig, fn: registered.append(sig)), \
                mock.patch.object(alerts, "Watcher", side_effect=alerts.Stop()):
            args = alerts.parser().parse_args(["run", "--db", self.path, "--no-cards", "--silent"])
            self.assertEqual(alerts.run(args), 0)
        self.assertIn(alerts.signal.SIGINT, registered)
        self.assertIn(alerts.signal.SIGTERM, registered)
        if hasattr(alerts.signal, "SIGHUP"):
            self.assertIn(alerts.signal.SIGHUP, registered)


if __name__ == "__main__":
    unittest.main()
