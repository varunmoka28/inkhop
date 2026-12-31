# Inkhop alerts for OpenBot on Mac

When an agent or channel asks you something, your Mac chimes once, says who is asking and reads the question. A quiet card with a moving icon stays until the question is closed or you dismiss the card.

A **Completed** card shows a finished job in silence. Completion cards are part of release 0.3.0. The setup below uses `main`.

This add-on is optional. Installing Inkhop does not turn it on, and nothing makes a sound until you start it. The card window has had only a partial, silent try on a real Mac: the cards showed and the cross worked. Sound, clicking a card and the watcher have not been tried there. The later repair that stops the cards from taking the keyboard has not been tried on a Mac at all.

## What you need

- A Mac with OpenBot.
- Apple's Command Line Tools, which give you `git`, `python3` and `swiftc` (the tool that builds the card window). To install them: `xcode-select --install`.

## Set up

1. Get the files:

   ```
   git clone --branch main https://github.com/varunmoka28/inkhop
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

4. Add the rule below to each agent that should be able to call you or report a finished job.

5. Turn alerts on. Leave this Terminal window open:

   ```
   python3 inkhop_alerts.py run
   ```

   For cards without any sound: `python3 inkhop_alerts.py run --silent`.

**Stop:** press Ctrl+C in that window, or run `python3 inkhop_alerts.py stop` from the same folder. Nothing starts again on its own unless you turn on the login start below.

## Start at login (optional)

```
python3 inkhop_alerts.py login on
python3 inkhop_alerts.py login off
```

- Stop a running watcher first. `login on` starts the watcher now and at every login. Add the options you use with `run`, for example `login on --silent`.
- It writes one file, `~/Library/LaunchAgents/io.github.varunmoka28.inkhop.cards.plist`, which runs this copy of the files. If you move the folder, run `login on` again.
- A fuller InkHop has its own login file, `io.github.varunmoka28.inkhop.alerts.plist`. `login on` and `off` never change it. While it exists, `login on` refuses, so that two watchers do not run.
- When macOS refuses the new login item, your earlier file is put back.
- What the watcher says goes to `alerts.log` in the state folder.
- Not tried on a Mac.

## Mascot pictures (optional)

Without this step, cards show one of five moving icons. With it, a card shows a mascot that fits the sender and the kind of request. Build the card window (step 2) from the same version of the files.

1. Save `inkhop-mascots.zip` from the [mascots-v1.0.0 release](https://github.com/varunmoka28/inkhop/releases/tag/mascots-v1.0.0).
2. From the `inkhop` folder, not `addons/openbot-mac`, run:

   ```
   python3 market/mascots/prepare.py /path/to/inkhop-mascots.zip
   ```

   It checks the file against a fixed fingerprint before it unpacks into `market/mascots/pack`.

- **Who:** for alerts from the OpenBot database, the agent's provider and model choose the mascot. When they name none of the mascots, and for feed entries, each caller gets a fixed one.
- **What:** `approval`, `review`, `question` (for `answer`) or `completed`.
- The mascot pictures have not been tried on a Mac.

## The rule for your agents

Copy this into an agent's instructions:

> When you cannot continue without me, end your message with one line of its own, outside any code block, exactly like this:
> `INKHOP ASK <id> [approval]: <one short question>`
> Use `[approval]`, `[review]` or `[answer]`. Use a new short id for every new question, for example `deploy-2`. Keep the same id if you repeat a question. When I have answered it, or it no longer matters, write on its own line `INKHOP DONE <id>` in the same chat or channel. Do not use these lines for progress or status.

> When a requested job is finished, end your final answer in the original chat, thread or channel with one unindented line outside quotes and code blocks. Use `INKHOP COMPLETE <id>: <short summary>`. For example, `INKHOP COMPLETE draft-3: The revised draft is ready.` Use a fresh id for each job and reuse it only to correct the summary. Start the job id with an ASCII letter. Use only ASCII letters, digits and hyphens, 1 to 64 characters total. Write a nonblank result on one line using up to 120 printable characters, including spaces and punctuation.

What happens:

- A final `COMPLETE` line shows one silent card per place, agent and job id. A correction updates the card. Ordinary status text never creates one. `COMPLETE` leaves questions alone and `DONE` leaves completed jobs alone, even with matching ids.

- A new `ASK` line calls you once and shows a card. Sending the same id again with new words updates the card without a second call.
- `DONE` with the same id, from the same agent in the same chat or channel, removes the card. Your reply alone does not, so unrelated chat never closes a question. Another agent using the same id does not close it.
- Only finished, ordinary answers count. Progress notes, plans, unfinished, replaced or deleted messages and archived chats or channels are ignored.
- A question card from OpenBot also calls you with its question. It leaves when OpenBot records it as answered, cancelled or expired. A question marked private, hidden, sensitive or redacted, or one that asks for a secret, is never shown or read out: the card and the voice use a general line and name no caller or place. An `INKHOP ASK` line in a message marked that way is ignored. The same applies to questions that a fuller InkHop saved as private.
- The database is read back 7 days.

## Optional feed file

If another computer keeps a list of open questions and syncs it to your Mac, add `--feed /path/to/open.json`. Use `--no-db` to watch only that file. The add-on can also fetch the list itself, see below.

```json
{"updated": "2027-01-15T10:00:00Z", "count": 1, "items": [
  {"where": "#launch", "place": "channel-1", "at": "2027-01-15T09:59:00Z",
   "question": "May I publish the draft?", "needs": "approval", "by": "Writer",
   "link": "openbot://chat/local/agent-1", "channelName": "launch", "channelThread": "", "number": 4}
], "completions": [
  {"completionId": "draft-3", "summary": "The revised draft is ready.", "by": "Writer",
   "where": "#launch", "place": "channel-1", "at": "2027-01-15T09:58:00Z",
   "channelName": "launch", "channelThread": "", "link": "openbot://chat/local/agent-1"}
]}
```

Keep `items` for questions (use `[]` when empty). The separate `completions` list is optional. The same job id and result rules apply to `completionId` and `summary`. In a `--feed` file, invalid entries are ignored. Each job requires both fields, a stable `place` and `by`, display name `where` and an ISO date and time in `at` (for example `2027-01-15T10:58:00.125+01:00`). Give each thread its own place. The last valid entry for the same place, author and id wins. Use the same optional routing fields as questions. Remove finished jobs from the feed when their cards should disappear.

For feeds covering multiple servers, include a stable server ID in every `place`, for example `server-a/channel-1/thread-2` and `server-b/channel-1/thread-2`. Otherwise dismissing one job can permanently hide another with the same author and job ID. Changing a display name or link does not reset a dismissal.

Channel routes require a nonblank `channelName`. Select the channel manually after clicking. If a nonempty name becomes blank after cleanup, or a nonblank `channelThread` has no usable channel name, the reader skips the completion and keeps the question without a direct link. For direct chats, omit both fields or leave them empty. The reader then uses `link` and ignores `switchLink`.

For questions, `summary` metadata is ignored. Reserve `completionId` for jobs. Entries in `items` with that field or a completion label in `type`, `kind` or `needs` are skipped. For each question, `where`, `place` and `question` are required. Give each item a `number` that stays the same: `place`, `by` and `number` then identify it, even if the words change. Without a number, edited words or edited terms (listed below) count as a new question. A channel item may add `switchLink`, a second `openbot://chat/...` address that is used for the click when valid. An item that leaves the list closes its card. `updated` must be rewritten at least every 20 minutes, even when nothing changed.

A question may also carry `for`, `purpose`, `cost`, `advice`, `options`, `option`, `yes` and `no`. They are added to the card text and are not read aloud. The card window shows four lines, so long text is cut on screen.

Only the text fields are used. A link must be an `openbot://chat/...` address; anything else is ignored. The feed cannot choose sounds, pictures, files or commands. Use only a file from a writer you trust, because questions are read aloud. If the feed and the local database list the same question, you hear it twice.

## Fetch the list from your own server (optional)

Create `~/Library/Application Support/Inkhop Alerts/settings.json`, readable and writable by you only (`chmod 600`):

```json
{"fetch": ["/usr/bin/ssh", "-o", "BatchMode=yes", "my-server", "cat /path/to/open.json"], "fetchEvery": 60}
```

- `fetch` is a program with its full path, then its words. It runs without a shell and prints the list in the form above. It has 25 seconds and 2 MiB.
- `fetchEvery` is the pause in seconds between starts, 15 to 900. Without it, 60.
- A list that is broken, incomplete, has even one invalid entry in `items` or `completions`, or is more than 20 minutes old is not kept. The last good one stays, and its cards are marked `(not refreshed)` once it is too old.
- The list is saved as `fetched.json` beside the settings. Do not name the same file with `--feed`, or you hear each question twice.
- Other entries in the file are ignored and named once when the watcher starts. `--settings /path` reads another file.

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

- The card window also starts with the five arguments that a fuller InkHop watcher passes, and then ends with that watcher. It shows no picture for its cards when the samples folder is `-`, and does not remember clicks.
- **Agent chat or thread:** one click opens it in OpenBot.
- **Channel:** OpenBot has no direct link to a channel. A click shows the exact channel and thread name. Choose **Open OpenBot**, check that you are on the right server, then select that channel yourself. The button opens the lead agent's chat when that link is known. Nothing is pressed for you.
- A question stays until closed. A completion stays while its source lists it within the database window or in the current feed. The cross hides that reminder only. It does not answer or approve anything.
- No Accessibility permission is needed.
- Database links use this Mac’s `local` server. A feed can supply a server-specific chat link.

## When something is wrong

| What you see | What it means |
|---|---|
| `Alerts are already running.` | Only one watcher runs at a time. Stop it first. |
| `OpenBot database not found` | Pass `--db /path/to/openbot.db`, or use `--feed` with `--no-db`. |
| `Could not read the OpenBot database` | It may be busy, or an OpenBot update changed it. The last cards stay. |
| `Cannot read .../state.json` | The saved state is damaged. It is left as it is and nothing starts. Keep a copy, then move it away. |
| `The feed is more than 20 minutes old.` | The syncing stopped. No new calls from the feed until it is fresh. |
| `No cards: build cards.swift first` | Do step 2. |
| `Kokoro did not work` | Check the two paths. The Mac voice is used meanwhile. |
| No sound for an old question | On purpose: questions already open when you start get a card, not a call. |
| No call for a repeated question | Each id rings once, and stays remembered for 7 days after it closes or you dismiss it. Use a new id for a new question. |
| `Stop requested, but alerts are still running.` | A call was still playing. Run stop again, or press Ctrl+C. |

## Privacy

- The database is opened read only. The add-on opens no network connection of its own and sends nothing; a `fetch` command that you name does what you wrote there. With the Kokoro voice, your own model files run on your Mac.
- It reads agent messages, channel and agent names and question cards from the last 7 days, and each agent's provider and model to choose its mascot. It uses only the marker lines and card questions, never your answers.
- Completion summaries appear on screen and in `check` output, up to 120 characters. Keep secrets out of them. The question is read aloud and shown on screen. Use `--silent` when others can hear, and remember screen sharing.
- State is in `~/Library/Application Support/Inkhop Alerts/`, readable by your account only. The folder is fixed. Crosses and private marks that a fuller InkHop saved there are applied where the question can be matched; its other marks are never deleted. `state.json` and `dismissed.json` retain dismissed job identifiers as hashes indefinitely so corrections stay hidden across restarts. They also hold question ids (they include chat ids), not the question text. `cards.json` holds visible questions and completion summaries and is removed when you stop normally.

## Not in this version

A fuller InkHop does these; this add-on does not:

- Mascot pictures in a window that a fuller InkHop drives: it starts its own app and names no mascot.
- A feed's `historical` (stay quiet) and `opened` flags.
- The identity and row checks of the version 1 feed (`schemaVersion`).
- Retiring a message that was edited after it asked.
- Pairing the duplicate copies of one question, and holding back ambiguous ones. A cross or private mark that depends on this may not match, so a crossed card can return.
- Sound retries, a final check before speaking, volume, voice command and speech rate.
- Quiet hours, per place settings, pause and skip.
- Opening the exact channel or thread from a card, and Clear for seen cards.
- Places, teams, drawn pictures and agent facts on cards, counts of hidden or unreviewed questions.
- Refusing a list older than the last one, a signed app, folding and moving cards, restarting a stalled card window.

## Limits

- Only OpenBot on Mac. Other chat apps, including Grok, are not supported.
- It depends on how OpenBot stores chats. That is not a public interface, so an update can break it.
- Question cards and `INKHOP ASK` lines are detected. Command or file approval pop-ups, sign-in cards and other OpenBot requests are not, unless the agent also writes an `ASK` line.
- The same question in both the feed and the local database is announced twice. The same job in both sources gets two silent cards. Use one source per job.
- A question written while the watcher is off gets a card on the next start, not a call.
