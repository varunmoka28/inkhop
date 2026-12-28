# Inkhop alerts for OpenBot on Mac

When an agent or channel asks you something, your Mac chimes once, says who is asking and reads the question. A quiet card with a moving icon stays until the question is closed or you dismiss the card.

This add-on is optional. Installing Inkhop does not turn it on, and nothing makes a sound until you start it. It has not yet been checked on a real Mac.

## What you need

- A Mac with OpenBot.
- Apple's Command Line Tools, which give you `git`, `python3` and `swiftc` (the tool that builds the card window). To install them: `xcode-select --install`.

## Set up

1. Get the files:

   ```
   git clone --branch v0.2.0 https://github.com/varunmoka28/inkhop
   cd inkhop/addons/openbot-mac
   ```

2. Build the card window:

   ```
   swiftc cards.swift -o inkhop-cards
   ```

3. Look first, without sound or cards:

   ```
   python3 inkhop_alerts.py check
   ```

4. Add the rule below to each agent that should be able to call you.

5. Turn alerts on. Leave this Terminal window open:

   ```
   python3 inkhop_alerts.py run
   ```

   For cards without any sound: `python3 inkhop_alerts.py run --silent`.

**Stop:** press Ctrl+C in that window, or run `python3 inkhop_alerts.py stop` from the same folder. Nothing starts again on its own.

## The rule for your agents

Copy this into an agent's instructions:

> When you cannot continue without me, end your message with one line of its own, outside any code block, exactly like this:
> `INKHOP ASK <id> [approval]: <one short question>`
> Use `[approval]`, `[review]` or `[answer]`. Use a new short id for every new question, for example `deploy-2`. Keep the same id if you repeat a question. When I have answered it, or it no longer matters, write on its own line `INKHOP DONE <id>` in the same chat or channel. Do not use these lines for progress or status.

What happens:

- A new `ASK` line calls you once and shows a card. Sending the same id again with new words updates the card without a second call.
- `DONE` with the same id, from the same agent in the same chat or channel, removes the card. Your reply alone does not, so unrelated chat never closes a question. Another agent using the same id does not close it.
- Only finished, ordinary answers count. Progress notes, plans, unfinished, replaced or deleted messages and archived chats or channels are ignored.
- A question card from OpenBot also calls you with its question. It leaves when OpenBot records it as answered, cancelled or expired. A card that asks for a secret is never read out: you hear a general line, as you do when the question text is not stored.
- The database is read back 7 days.

## Optional feed file

If another computer keeps a list of open questions and syncs it to your Mac, add `--feed /path/to/open.json`. Use `--no-db` to watch only that file. The add-on does not do the syncing.

```json
{"updated": "2027-01-15T10:00:00Z", "count": 1, "items": [
  {"where": "#launch", "place": "channel-1", "at": "2027-01-15T09:59:00Z",
   "question": "May I publish the draft?", "needs": "approval", "by": "Writer",
   "link": "openbot://chat/local/agent-1", "channelName": "launch", "channelThread": "", "number": 4}
]}
```

This is an example. `where`, `place` and `question` are required. Give each item a `number` that stays the same: `place`, `by` and `number` then identify it, even if the words change. Without a number, edited words count as a new question. A channel item may add `switchLink`, a second `openbot://chat/...` address that is used for the click when valid. An item that leaves the list closes its card. `updated` must be rewritten at least every 20 minutes, even when nothing changed.

Only the text fields are used. A link must be an `openbot://chat/...` address; anything else is ignored. The feed cannot choose sounds, pictures, files or commands. Use only a file from a writer you trust, because its words are read aloud. If the feed and the local database list the same question, you hear it twice.

## Sound

- One chime (Ping, Glass or Tink, fixed per caller; or pick one with `--chime`), then speech. It follows your Mac's sound output and volume settings.
- The default voice is the Mac's own.
- A call longer than about 29 seconds is replaced by a short line that tells you to read the card.
- **Kokoro Heart, if you want it:** install [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) in its own Python environment, with the Python version that project asks for. Get `kokoro-v1.0.onnx` and `voices-v1.0.bin` yourself and put them in one folder. Then:

  ```
  python3 inkhop_alerts.py run --voice kokoro --kokoro-python ~/kokoro-env/bin/python --kokoro-dir ~/kokoro-models
  ```

  Voice `af_heart`, speed 1.0, US English. Kokoro is a speech model that runs on your Mac. The add-on downloads nothing. If Kokoro fails, the Mac voice is used.

## Cards

- **Agent chat or thread:** one click opens it in OpenBot.
- **Channel:** OpenBot has no direct link to a channel. A click shows the exact channel and thread name. Choose **Open OpenBot**, check that you are on the right server, then select that channel yourself. The button opens the lead agent's chat when that link is known. Nothing is pressed for you.
- The card stays until the question is closed. The cross hides that reminder only. It does not answer or approve anything.
- No Accessibility permission is needed.
- Links name the server `local`, so they are meant for questions from this Mac's OpenBot.

## When something is wrong

| What you see | What it means |
|---|---|
| `Alerts are already running.` | Only one watcher runs at a time. Stop it first. |
| `OpenBot database not found` | Pass `--db /path/to/openbot.db`, or use `--feed` with `--no-db`. |
| `Could not read the OpenBot database` | It may be busy, or an OpenBot update changed it. The last cards stay. |
| `The feed is more than 20 minutes old.` | The syncing stopped. No new calls from the feed until it is fresh. |
| `No cards: build cards.swift first` | Do step 2. |
| `Kokoro did not work` | Check the two paths. The Mac voice is used meanwhile. |
| No sound for an old question | On purpose: questions already open when you start get a card, not a call. |
| No call for a repeated question | Each id rings once, and stays remembered for 7 days after it closes or you dismiss it. Use a new id for a new question. |
| `Stop requested, but alerts are still running.` | A call was still playing. Run stop again, or press Ctrl+C. |

## Privacy

- The database is opened read only. The add-on uses no network and sends nothing. With the Kokoro voice, your own model files run on your Mac.
- It reads agent messages, channel and agent names and question cards from the last 7 days. It uses only the marker lines and card questions, never your answers.
- The question is read aloud and shown on screen. Use `--silent` when others can hear, and remember screen sharing.
- State is in `~/Library/Application Support/Inkhop Alerts/`, readable by your account only. The folder is fixed. `state.json` and `dismissed.json` hold question ids (they include chat ids), not the question text. `cards.json` holds the text of open questions and is removed when you stop normally.

## Limits

- Only OpenBot on Mac. Other chat apps, including Grok, are not supported.
- It depends on how OpenBot stores chats. That is not a public interface, so an update can break it.
- Question cards and `INKHOP ASK` lines are detected. Command or file approval pop-ups, sign-in cards and other OpenBot requests are not, unless the agent also writes an `ASK` line.
- The same question in both the feed and the local database is announced twice.
- A question written while the watcher is off gets a card on the next start, not a call.
