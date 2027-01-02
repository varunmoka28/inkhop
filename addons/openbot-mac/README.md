# InkHop Notifications for OpenBot on Mac

When an agent or channel asks you something, your Mac chimes once, says who is asking and reads the question. A quiet card names the place it comes from. A click takes you there. A channel card leaves when InkHop can see that you arrived, and a chat card moves to the menu-bar ↗ after macOS hands its link to OpenBot (also when OpenBot is on another Space). Select ↗ to show sent chat cards again. A question you read in OpenBot and have not answered stays folded under **Seen, still open**. Completed jobs get silent cards. Optional extras: a list fetched from another computer, questions found by their colour, quiet hours, a start at login, and a chime, a voice and a drawing for each place.

This standalone package is a draft. Two silent tries with made-up cards were done on one Mac; what is still open there stands under "Still to verify on a Mac". Installing it starts nothing.

The only source is `addons/openbot-mac/` in InkHop. Both ways to run it use the same watcher, identity and settings modules, Swift cards and private state. No icon generator, network service or third-party Python library is needed at runtime. The optional Kokoro voice has separate requirements.

## What you need

- A Mac with OpenBot.
- Python 3.9 or newer and Apple's Command Line Tools for the Swift compiler.
- A trusted, clean copy of this folder from a reviewed revision. Compare its full commit ID or archive checksum with the one supplied independently by the maintainer. Do not build an unknown download or a moving branch. Keep this folder free of private settings, feeds, models and binaries when packaging.

## Public files and maintainer release procedure

Use only these nine regular files from `addons/openbot-mac/` at the independently reviewed full commit ID in [InkHop on GitHub](https://github.com/varunmoka28/inkhop). Do not follow symlinks or package a working directory.

- `pyproject.toml`, `LICENSE`, `README.md`
- `inkhop_alerts.py`, `inkhop_identity.py`, `inkhop_local.py`, `inkhop_pictures.py`, `kokoro_say.py`, `cards.swift`

For maintainers, after the required reviews and approvals:

1. Export only those files into an empty private folder outside the checkout. Compare each byte for byte with that commit. Reject extra files, settings, drawings, local adapters, databases, state, models and binaries. Keep the tests in the repository.
2. In a separate build environment with approved, pinned build tools, run `python3 -I -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir "$OUT" "$SOURCE"`. Set both paths to absolute directories. Use an empty output folder. Record the Python, setuptools and wheel versions.
3. Inspect the single resulting wheel with `python3 -I -m zipfile -l "$WHEEL"`. Expect the five Python modules at top level, the Swift source under `.data/data/share/inkhop-notifications/` in the distribution's data tree and the distribution’s own `.dist-info` metadata and license. Reject extra payload, duplicate paths, links, traversal or unexpected entry points. Compare the five modules, Swift and license with the reviewed files. Check the README in METADATA, package version, empty runtime dependencies and the sole console entry `inkhop-notifications = inkhop_alerts:installed_main`.
4. Record the repository URL, full commit, add-on path, version, exact wheel filename, byte count and `shasum -a 256 "$WHEEL"` result together in a signed release manifest. An independent reviewer should verify that exact file outside the checkout using the procedure below, including a Mac check with nonprivate fixtures when authorized. Keep the reviewed bytes unchanged. A rebuild requires a new digest and review.
5. Release only with separate publication approval. Bind the release tag to that commit, supply the wheel and signed manifest together and verify the downloaded bytes against the signed digest. A filename or tag alone cannot authenticate a download.

## Install a reviewed wheel manually

Use one private folder for every version, `~/inkhop-notifications`, **outside the checkout**. Verify the manifest signature with the maintainer key obtained through a trusted independent channel. Match the repository, full reviewed revision, version and filename. Set `WHEEL` to the absolute wheel path, `SHA256` to the verified lowercase digest and `SOURCE` to the reviewed export. Stop on any error or mismatch. Never use sudo. With no verified wheel, use the reviewed source option below.

```sh
umask 077
printf '%s  %s\n' "${SHA256:?Set the verified digest}" "${WHEEL:?Set the wheel path}" | shasum -a 256 -c -
VENV="$HOME/inkhop-notifications"
python3 -I -m venv "$VENV"
"$VENV/bin/python" -I -m pip install --no-index --no-deps --force-reinstall "$WHEEL"
MODULES="$("$VENV/bin/python" -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))')"
cmp "$SOURCE/inkhop_alerts.py" "$MODULES/inkhop_alerts.py"
cmp "$SOURCE/inkhop_identity.py" "$MODULES/inkhop_identity.py"
cmp "$SOURCE/inkhop_local.py" "$MODULES/inkhop_local.py"
cmp "$SOURCE/inkhop_pictures.py" "$MODULES/inkhop_pictures.py"
cmp "$SOURCE/kokoro_say.py" "$MODULES/kokoro_say.py"
SWIFT="$VENV/share/inkhop-notifications/cards.swift"
APP="$VENV/bin/inkhop-notifications"
cmp "$SOURCE/cards.swift" "$SWIFT" && "$APP" build-app
printf 'Keep this command path for later: %s\n' "$APP"
```

`build-app` makes the card window as a small app, `~/Applications/InkHop Cards.app`, with the fixed ID `io.github.varunmoka28.inkhop.cards`. macOS starts it for the watcher, so the permission below belongs to that app and not to Python or Terminal. It leaves when the watcher stops, and only one runs. Read "A signature of your own" first if you want the permission to survive updates. No files need to be written beside installed Python modules. Use this dedicated environment only. Global, user-site and editable installs are outside this procedure.

Verify the version and installation location against the reviewed package. Check that the card app exists before starting. The last command prints open questions and summaries in your terminal, so run it in private.

```sh
"$VENV/bin/python" -I -m pip show inkhop-notifications
test -x "$HOME/Applications/InkHop Cards.app/Contents/MacOS/inkhop-cards" && "$APP" --help && "$APP" check
```

For a feed alone, append `--no-db --feed /path/to/open.json` to both `check` and `run`. To start manually, use `"$APP" run --silent` for cards only. Confirm a known open card appears in the right place and that dismissed cards stay hidden. Stop with Ctrl+C or `"$APP" stop`. Use `"$APP" run` for sound. Leave the terminal open. Nothing restarts automatically, unless you choose "Start at login" below.

### Update and roll back

Keep the previous wheel. Stop the old watcher and confirm it exited. If macOS starts it at login, do that with `login off` and switch it on again afterwards. Then repeat the installation and verification with the newly reviewed wheel in the same folder; `build-app` replaces the app only when the whole new build succeeded. To go back, do the same with the previous wheel. Keep the same source flags. Never run two watchers or copy a new script into an older install.

With both versions stopped, keep a private snapshot of `state.json`, `dismissed.json`, `opened.json` and `consumed.json` together before upgrading, if present. Keep the originals in place. The watcher migrates a legacy question receipt once when it can identify a single unambiguous match. Completed job IDs stay unchanged.

Older state has no saved feed time. Verify the writer and its current snapshot before the first run. The first accepted version 1 feed adds `feed_v1` to `state.json`. Earlier readers that reject unknown fields will refuse this state. Preserve the field when migrating. Local and unversioned use alone do not add it. The first card you open adds `opened` in the same way, and earlier readers refuse that state too.

**Historical ambiguity.** Older versions shortened identifiers, omitted the source kind for markers or used only the wording. If an old call or dismissal has several possible matches, the watcher warns and sets the receipt aside. Each otherwise open candidate keeps a separate quiet, generic card without a direct link. The old receipt stays set aside even if only one candidate remains during retention. A lone unrelated item can still look like the original if they never appear together. Compare requests with OpenBot when switching versions. Use a unique number per request and a stable issuer.

**Earlier paired dismissals.** An older watcher may have saved a single dismissal under both the channel and thread IDs. Those marks alone cannot prove which card you crossed or whether you crossed both. The watcher keeps existing marks, so a separated request may still be hidden. Compare open questions with OpenBot directly before relying on the cards.

**Rollback.** Stop the watcher and save a second owner-only snapshot of `state.json`, `dismissed.json`, `opened.json` and `consumed.json`, where present. Keep the current files together. Compare visible cards in silent mode against OpenBot before enabling sound. This watcher stores successful click marks separately within the existing opened table. The previous watcher ignores these marks and the click file, so a previously cleared card may return. An earlier inactive draft wrote a separate nonempty `consumed` table in `state.json`. Older watchers reject that state. Preserve both snapshots, including click history, before switching. Never substitute the earlier snapshot alone.

For incompatible versions leave the watcher stopped and use OpenBot directly until a reviewed conversion is available. Preserve both snapshots. The conversion must combine both dismissal files and both saved dismissal tables using the most recent mark per equivalent ID, retain completed-job hashes and attempted calls, and resolve ambiguous mappings against the original requests. Verify on private copies that intervening dismissals stay hidden and separate numbered requests remain visible. If pending or privacy information cannot be represented, keep the compatible version or stay stopped.

## Run from source instead

In the reviewed folder, keep the Python files together. The card app is the same one in `~/Applications`. Every card has a picture: your own drawing, else the optional mascot pack ("Mascot pictures" below), else a moving one made for that card ("Card pictures" below), else, if that cannot be made, on source cards the repository's optional animated GIF, else a simple drawing that the card app makes itself. Mascot, sample and built-in pictures stand still when macOS is set to reduce motion.

```sh
python3 inkhop_alerts.py build-app
python3 inkhop_alerts.py check
python3 inkhop_alerts.py run --silent
```

Stop with Ctrl+C or `python3 inkhop_alerts.py stop`. For sound use `python3 inkhop_alerts.py run`. The same flags work with the installed command.

## A signature of your own (optional)

macOS ties the Accessibility permission to the signature of an app. Without a certificate the app is signed ad hoc (a makeshift signature tied to that exact build), so **each update asks for the permission again**. A free certificate of your own, made once per Mac, avoids that. It puts a private key on your Mac, so make it only if you want that.

1. Open **Keychain Access**. In its menu choose **Certificate Assistant**, then **Create a Certificate**.
2. Name it exactly `InkHop Local Signing`. Identity type **Self Signed Root**, certificate type **Code Signing**.
3. Tick **Let me override defaults** and set it to last ten years (3650 days). Keep the other defaults.
4. Run `build-app`. When macOS asks whether `codesign` may use the key, click **Allow**, never **Always Allow**.

- Never switch Accessibility on for Terminal or Python. Only InkHop Cards needs it.
- No key, password or certificate belongs in InkHop's folder or in a package.
- With the certificate there, every build is signed with it and checked against the installed app before anything is replaced. No match, or signing fails: the build stops and the old app stays. There is no switch to skip this.

| Installed app | New build | What happens |
|---|---|---|
| none | any | It is installed. |
| without certificate | without | Replaced; macOS asks for the permission again. |
| without certificate | with | Stops and keeps the old app. Move InkHop Cards to the Trash yourself, then build again; macOS asks for the permission once more. |
| with certificate | with | Compared; no match stops. |
| with certificate | without | The comparison fails and the build stops. |

Each build works in a new folder of its own beside the app and touches no other. Another program named InkHop Cards.app is left alone.
- To undo: remove InkHop Cards from the Accessibility list, then delete the certificate and its key in Keychain Access.

## The rule for your agents

Copy this into an agent's instructions:

> When you cannot continue without me, end your message with one line of its own, outside any code block, exactly like this:
> `INKHOP ASK <id> [approval]: <one short question>`
> Use `[approval]`, `[review]` or `[answer]`. Use a new short id for every new question, for example `deploy-2`. Keep the same id if you repeat a question. When I have answered it, or it no longer matters, write on its own line `INKHOP DONE <id>` in the same chat or channel. Each time I write there again, first look at your own open ids: write `DONE` for every one that my words answered or overtook, even if I answered in other words or somewhere else. If one is still open, leave it. Do not use these lines for progress or status.

> When a requested job is finished, end your final answer in the original chat, thread or channel with one unindented line outside quotes and code blocks. Use `INKHOP COMPLETE <id>: <short summary>`. For example, `INKHOP COMPLETE draft-3: The revised draft is ready.` Use a fresh id for each job and reuse it only to correct the summary. Start the job id with an ASCII letter. Use only ASCII letters, digits and hyphens, 1 to 64 characters total. Write a nonblank result on one line using up to 120 printable characters, including spaces and punctuation.

What happens:

- A final `COMPLETE` line shows one silent card per place, agent and job id. A correction updates the card. Ordinary status text never creates one. `COMPLETE` leaves questions alone and `DONE` leaves completed jobs alone, even with matching ids.

- A new `ASK` line calls you once and shows a card. Sending the same id again with new words updates the card without a second call.
- `DONE` with the same id, from the same agent in the same chat or channel, removes the card. Your reply alone does not, so unrelated chat never closes a question. Another agent using the same id does not close it.
- An agent can forget `DONE`. `python3 inkhop_alerts.py check` then names each `ASK` card where you wrote after the question, with the line its agent still has to write. It closes nothing itself, because you may have written about something else.
- Only finished, ordinary agent answers count. Private, edited, unfinished, replaced or deleted messages, plans, progress notes and archived places cannot use text markers to open, update or close a reminder.
- An OpenBot question normally calls once. A known private question uses a general line and hides the source label and link. A possible private copy stays quiet while the match is uncertain.
- A matching resolution of `answered`, `cancelled` or `expired`, or a matching `prompt.resolved` event with no contradictory evidence, closes the question. If the only copy of an active question is marked removed, no card is shown for it. If its turn or resolution is unclear, look for a quiet general card. A valid replacement can supply the question again.

## Your own settings (optional)

Everything in this part is off until you name it in a file of your own: `~/Library/Application Support/Inkhop Alerts/settings.json`. It is private, so keep it there and never in this folder. `--settings /path/to/other.json` names another file. It is read only when the alerts start, so stop and start them after a change. When an entry is wrong, the alerts name it and do not start. Nobody else may be able to write the file, because it can name programs.

An example with invented names:

```json
{
  "fetch": ["/usr/bin/ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "my-server", "cat open.json"],
  "questionColour": "#AA3300",
  "volume": 0.5,
  "quietHours": ["22:00", "07:00"],
  "places": {
    "Launch": {"chime": "Glass", "voice": "Karen", "drawing": "rocket"},
    "*": {"drawing": "plain"}
  }
}
```

| Entry | What it does | Values | Without it |
|---|---|---|---|
| `fetch` | Gets a list from another computer with a program you choose | The program with its full path, then its words | Nothing is fetched |
| `fetchEvery` | Seconds from one fetch to the next | 15 to 900 | 60 |
| `lists` | Watches further lists on this Mac | Up to 8 names, each with a full path | None |
| `questionColour` | Finds questions that agents write in this colour | `#` and six digits or letters, as in the example | Not looked for |
| `volume` | Makes the alerts quieter, and nothing else on the Mac | 0 to 1 | 1, as loud as the Mac is set |
| `voiceCommand` | Speaks with a program of your own | The program with its full path, then its words | The Mac's voice |
| `speechRate` | Speed of the Mac's voice in words per minute | 80 to 400 | The usual speed |
| `quietHours` | No calls between these two times, also over midnight | Two times | Calls at any hour |
| `quietUnlessUsed` | In quiet hours you are still called when you used the Mac in the last minutes | 0 to 240; 0 is quiet in any case | 10 |
| `places` | Gives each place its own chime, voice and drawing | See below | The same for all, without a drawing of your own |
| `teams` | Chooses the character of the card pictures by a word in the place name | A word, then one of the eight names under "Card pictures" | Each place keeps one by its name |

**Places.** Use the name of a channel as OpenBot shows it, or the name of an agent for its main chat. In a list from elsewhere, a chat without an author and a thread go by their `where` text. `"*"` stands for all the others. `chime` is one of the Mac's own alert sounds, such as Glass or Ping. `voice` is a voice of your Mac; `say -v '?'` in Terminal lists them. A place without a chime or voice of its own gets one by its name and keeps it.

### Fetching a list

`fetch` names a program that prints a list in the form described under "Optional feed file". The alerts start it directly, never through a shell, at the start and then again and again while they run.

- Use a key that may read only this one file. No key or password belongs in `settings.json`.
- After 25 seconds, or when it prints more than 2 MiB, the program is ended.
- Only a whole and recent list is kept, as `fetched.json` beside the saved state. When a fetch fails, or the list is partial, damaged, has an invalid entry in `items` or `completions`, or is more than 20 minutes old, the last good one stays and the reason is written once. When that one is older than 20 minutes, its cards turn paler and no longer call.
- A fetched list takes the place of `--feed`. Use one or the other. `check` fetches once and says when that failed.

### Further lists

`lists` names files in the same form that other programs on this Mac write, for example `{"work": "/Users/you/lists/work.json"}`. A name has small letters, digits and dashes. Each list has a history of its own, so the same number in two lists is two questions. Private reminders fit here: they stay in a file on your Mac, and this folder knows nothing about them.

### Questions in a colour

If your agents already write what they need from you in one colour, name that colour. They then need no `INKHOP ASK` line. InkHop looks in this Mac's OpenBot for formulas such as `$\textcolor{#AA3300}{\textsf{May I publish it?}}$` in finished messages of agents. Keep that colour for questions.

- Pieces with only spaces between them are one question. A new line or a word between them starts the next. Only a passage with a `?` in it is a question: a statement in your colour makes no card. Code examples are left out.
- In each chat, thread and channel, the newest coloured question of each agent counts. A later message of a person there closes it. Messages of other agents and routines do not.
- The same words in several places are one card. An answer in one place closes the older copies elsewhere.
- "May", "approve", "approval", "permission", "allow" or "go ahead" make it an approval, "review" makes it a review, anything else an answer.
- The words take the place of an id. The same words in the same place do not call again until seven days after they were last open.

### Quiet times

In quiet hours and during a pause the cards still come, without a call. Afterwards one call reads the first question and says how many more wait on the cards.

| Command | What it does |
|---|---|
| `pause 30` | No calls for 30 minutes; 60 without a number, 9999 at most |
| `off` | No calls until you say `on` |
| `on` | Ends a pause |
| `skip` | The cards of finished jobs leave, as if you had closed each one. Question cards stay: close each with its cross, or click it. Nothing is answered. |
| `voice off` | Calls are only a chime. `voice on` brings the words back. |

Type them behind `python3 inkhop_alerts.py` or `"$APP"`, in another Terminal window while the alerts run. A pause also holds after a restart.

### Start at login

`login on` lets macOS start the alerts, now and at every login, with the options you add to it, such as `login on --silent`. Stop alerts that run in a Terminal window first. `login off` stops them and removes the one file that this uses: `~/Library/LaunchAgents/io.github.varunmoka28.inkhop.alerts.plist`.

- `stop` holds until the next login. After a failure macOS starts the alerts again, at most once a minute.
- What they would write in Terminal goes to `alerts.log` beside the saved state.
- Keep the program in one place, outside Desktop, Documents and Downloads, because macOS guards those folders. Say `login off` before you move or update it.
- macOS shows the entry in System Settings, General, Login Items. A file of that name that is not InkHop's is left alone.
- If the existing InkHop login item starts another copy of InkHop, both `login on` and `login off` refuse to replace or delete it unless you pass `--replace-login` explicitly. If macOS refuses or times out on a new `login on`, the earlier file is put back and restarted.
- `login on` also checks that `state.json` is readable before changing the login item.

### Mascot pictures (optional)

Without this step, cards show your own drawing, the channel's or agent's picture, or a six-second generated scene. With the mascot pack installed, cards without a custom `drawing` in `settings.json` show a mascot GIF that fits the sender and the kind of request (`approval`, `review`, `question` or `completed`).

1. Save `inkhop-mascots.zip` from the [mascots-v1.0.0 release](https://github.com/varunmoka28/inkhop/releases/tag/mascots-v1.0.0).
2. From the `inkhop` folder, run:

   ```sh
   python3 market/mascots/prepare.py /path/to/inkhop-mascots.zip
   ```

   It checks the file against a fixed fingerprint before unpacking into `market/mascots/pack`. For an installed wheel (`inkhop-notifications`), copy the unpacked sender folders into `~/Library/Application Support/Inkhop Alerts/mascots/`.
3. Rebuild the card app with `build-app` from the same version of the files.

- **Who:** for alerts from the local OpenBot database, the agent's provider and model choose the mascot. When they name none of the mascots, and for feed entries, each caller gets a fixed one. Private or redacted questions never reveal the sender's model.
- On a Mac, one mascot picture was seen moving on a test card. The others have not been looked at there.

### Card pictures

A card without a drawing of your own gets a six second moving picture, made on your Mac by `inkhop_pictures.py`. Nothing is sent anywhere and no question words are written into it. What the card needs from you sets the scene, a word in the question picks the object, and the place picks one of eight characters and its colour: `pencil`, `gear`, `nodes`, `window`, `flag`, `server`, `drop`, `mug`. To choose the character yourself, give a word of the place name in `settings.json`, such as `"teams": {"design": "pencil"}`. The pages are `art/g-….html` beside the saved state; the add-on removes those that no card uses and no other file. The picture rests when you want less motion on your Mac.

A card shows the channel's own picture, or for any other card the picture of the agent who asks. It moves by what is needed (approve, answer, review, done), and an object below it moves by the words of the question. This Mac's pictures are read from OpenBot. For another computer's channels and agents, run there `python3 inkhop_pictures.py export <OpenBot folder> faces` and put the `faces` folder beside the saved state; after a picture changes, export into a new folder and put it in place of the old one. Saved pictures are matched by name, so they serve one other computer. Without a picture the card shows a drawn character as before.

### Your own drawings

A drawing is a small web page, `~/Library/Application Support/Inkhop Alerts/art/rocket.html` for the name `rocket`. It fills its part of the card: above the words, 240 points wide (280 with more than three cards) and at most about 165 high, or beside them, 56 or 74 points wide, when many cards share the screen. A page that is one SVG with a `viewBox` and fills its window fits both.

- It may move with CSS. Put the movement under `@media (prefers-reduced-motion: no-preference)`, so that it rests when you want less motion on your Mac.
- No script runs and nothing is loaded. Styles belong in the page and pictures go in as `data:` addresses.
- At most 1024 KiB, exactly one plain `<head>` and no `http-equiv`. A drawing that breaks this, or is missing, is left out and the card shows another picture.
- A name has small letters, digits and dashes.
- Use only drawings that you made or looked through.

## Optional feed file

If another computer keeps a list of open questions and syncs it to your Mac, add `--feed /path/to/open.json`. Use `--no-db` to watch only that file. With `--feed` something else has to do the syncing; "Fetching a list" above lets the add-on get the list itself. The rules below hold for a fetched list and for further lists too.

### Complete snapshots

Publish the entire current set in one replacement, including when a question arrives and another closes at the same time. The watcher compares individual requests even if the total stays the same. Keep each UTF-8 file within 2 MiB (2,097,152 bytes), with at most 512 questions and 512 completions. Never send hidden wording.

Example version 1 feed with an invented publisher ID

```json
{"schemaVersion": 1, "updated": "2027-01-15T10:00:00Z", "partial": false,
 "count": 1, "hiddenCount": 2, "openCount": 3, "reviewCount": 1, "items": [
  {"where": "#launch", "place": "channel-1", "at": "2027-01-15T09:59:00Z",
   "identity": "request-v1:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
   "question": "May I publish the draft?", "needs": "approval", "by": "Writer", "historical": false,
   "link": "openbot://chat/local/agent-1", "channelName": "launch", "channelThread": "", "number": 4}
], "completions": [
  {"completionId": "draft-3", "summary": "The revised draft is ready.", "by": "Writer", "agentId": "agent-1",
   "where": "#launch", "place": "channel-1", "at": "2027-01-15T09:58:00Z",
   "channelName": "launch", "channelThread": "", "link": "openbot://chat/local/agent-1"}
]}
```

Version 1 requires all the top-level fields above. Use empty arrays for empty lists. Counts are nonnegative integers. `count` is the number of visible questions in `items`. Server-hidden questions remain open, so `openCount` equals `count + hiddenCount`. Keep `reviewCount` separate. Neither an empty list nor a dismissal answers or approves anything.

**Ordering.** Use an increasing `updated` time for each complete snapshot. The watcher compares instants across time zones, treating an omitted zone as UTC. It rejects older snapshots, including empty ones, even within the 20-minute window. Equal timestamps allow corrections. The reader cannot distinguish a replay with the same timestamp from a correction. Only a complete, validated version 1 snapshot within the allowed clock window advances the saved time. A clock up to five minutes ahead is accepted and can delay subsequent updates.

**Restarts.** Playback checks share the latest accepted time with the watcher. The watcher saves it on the next state write or orderly shutdown. A crash before that write can lose a playback-only advance. `check` uses saved history without writing it. A restart retains the time and pending work. If the file is stale at startup, the panel shows a warning until a usable snapshot arrives. Previously displayed text is only cached during a running session.

Each question requires `where`, `place`, `question` and a publisher-supplied `identity` consisting of `request-v1:` and exactly 64 lowercase hexadecimal characters. Give each request a unique ID across all servers in the feed and keep it through renames and edits. The watcher uses this ID for calls and dismissals. A display name cannot establish continuity with an older ID. The format does not authenticate the publisher. Use a trusted writer and switch formats with the watcher stopped. Check open cards in silent mode after switching, as older name-based receipts cannot safely hide version 1 questions.

**Older questions.** Set `historical` to the JSON boolean `true` on every snapshot of an older request that should stay visible and quiet. The watcher checks this flag even after reconnecting and just before sound. The card stays open with its usual route. This flag grants no approval and records no dismissal. Omit the field or use `false` for normal alert rules. A new request with identical wording needs its own ID.

**Server and thread title.** A click may press a channel only when OpenBot shows the card's server. Set `serverName` to that server's name exactly as OpenBot shows it. This Mac's own server is called `Local`, and a feed entry with that name is never pressed, because every computer calls its own server so. Set `threadUnique` to the JSON boolean `true` only when exactly one thread of that channel has the `channelThread` title, counting open, closed and archived threads. The card never presses a thread: a thread card can recognize its already selected, uniquely named thread. Without these fields the card opens OpenBot and says where to go.

**Folders and pinned.** Neither leads to a press. `channelUnique` (JSON boolean) says that one channel has this name. `folders` lists the sidebar folders around its row, outermost first, at most three names. `pinned` (JSON boolean) says it is pinned at the top. A visible row is pressed; the card app never opens a folder. When the row is not found and a closed folder can hold it (one of `folders`, or any folder when the list names none), the card asks you to open it. Cards from this Mac's own database get both from the two sidebar files beside it.

**Opened.** Set `opened` to the JSON boolean `true` on a question or completion once its reader has seen that message in OpenBot. Its card leaves the stack. An open question stays folded under **Seen, still open**. The flag answers nothing, approves nothing and cancels no call. Omit the field or use `false` otherwise. Any other value is rejected.

**Incomplete input.** If the writer cannot supply a complete set, send `partial: true`. For overflow use empty arrays, zero visible count and a positive review count. Omit hidden and open counts if unknown. A partial feed, an unsupported version, inconsistent counts, duplicate question IDs, conflicting completions or an invalid version 1 row pause the feed. The running watcher keeps its last verified cards marked stale and blocks calls and card actions for that source. Pending questions need two fresh observations after recovery. A valid complete empty list removes the corresponding cards.

**Withheld work.** A complete feed can show visible items while other questions remain hidden or await review. Even with zero visible items, the watcher logs positive hidden and review counts on change or recovery. `check` reports them and returns status 1 to flag attention. The card panel also shows these warnings unless you use `--no-cards`. Warnings are silent and have no actions.

### Questions and silent completions

Keep jobs in `completions`. The same job ID and result rules apply to `completionId` and `summary`. Each job requires both fields, a stable `place`, author label `by`, display name `where` and an ISO date and time in `at` (for example `2027-01-15T10:58:00.125+01:00`). Give each thread its own place. Use the same optional routing fields as questions. Remove finished jobs from the feed when their cards should disappear.

For version 1, supply a stable `agentId` as a nonblank printable string. The watcher remembers dismissals by `place`, `agentId` and `completionId`. Use a neutral label such as `OpenBot` in `by` when the name is unknown. Two agents can share a label. If two rows for the same identified job differ only in `by`, the last label appears on one silent card. Other duplicate jobs pause the snapshot.

Older version 1 writers that omit `agentId` retain the unversioned rule using the exact `by` value instead. Names can collide or change. Dismissals based on names never transfer to identified jobs, so switching to stable IDs can make an old card visible again.

For feeds covering multiple servers, include a stable server ID in every `place`, for example `server-a/channel-1/thread-2` and `server-b/channel-1/thread-2`. Otherwise dismissing one job can permanently hide another with the same author and job ID. Changing `where` or a link does not reset a dismissal.

Channel routes require a nonblank `channelName`. The card finds the channel by its name and names the thread, so write them as OpenBot shows them. If a nonempty name becomes blank after cleanup, or a nonblank `channelThread` has no usable channel name, the completion is invalid and a question keeps a card for a manual choice only: no link, no press and no automatic visit. A `channelThread` that is blank after cleanup does the same to both, so that a thread card never opens its channel instead. For direct chats, omit both fields or leave them empty. The reader then uses `link` and ignores `switchLink`.

### Older unversioned feeds

An unversioned feed can use `updated` and `items` alone. The `completions` list is optional. Invalid individual entries are ignored and the last valid correction wins. Explicit partial and review signals still apply. Keep `count` equal to the number of items when supplied.

**Switching feeds.** One state folder tracks one logical feed, independently of the local database. A fetched list counts as that feed, and each of your further lists has its own history. Once it accepts version 1, an unversioned replacement pauses that feed, even after a restart or a file rename. This rule outlasts the seven-day reminder history. To intentionally use a different publisher or return to an unversioned feed, stop the watcher and use separate private state, for example a separate macOS user account. Keep the original state intact. A different virtual environment still uses the same account’s state. Independent state starts without the original calls or dismissals. Verify open work in silent mode first.

For questions, `summary` metadata is ignored. Reserve `completionId` for jobs. Entries in `items` with that field or a completion label in `type`, `kind` or `needs` are skipped. Each question needs `where`, `place` and `question`. Keep `by` stable. Give each new request a distinct `number` (integer or printable string, including zero). The same place, author and number identify a correction even when the words or time change. The last valid copy supplies both the call and the card.

Without a number, keep the exact original event timestamp in `at`. The words and timestamp identify the request. Without both a number and a timestamp, repeated words in that scope are indistinguishable. A question may also carry `for`, `purpose`, `cost`, `advice`, `options`, `option`, `yes` and `no`: they are added to the card text (outside the new-task-agent card, which formats `yes` on its own) and are not read aloud. A channel item may add `switchLink`, a second `openbot://chat/...` address used for the click when valid. Removing an item closes its card. Refresh the top-level `updated` at least every 20 minutes. Keep it separate from `at`.

Adapters can import `question_identity(place, number, text, at, local=False)` from `inkhop_identity`. Use a stable server, thread and issuer scope. The watcher uses a compact JSON pair of trimmed place and author for unversioned feeds. Use the opaque result only for deduplication.

OpenBot may store the same prompt in a channel and an internal thread. The watcher keeps each session separate and associates copies only when the mapping is unique in both directions. While a mapping is delayed, the issuer, turn and typed request ID must match uniquely on both sides. A number and a string are distinct. A changed partner, a lost association or competing candidates can leave several quiet generic cards. Check them in OpenBot. A resolution applies across copies only while their association holds. The terminal check and playback use the same privacy rules as the cards.

The watcher saves a new dismissal under the ID of the card you crossed. While the channel and thread match, a dismissal on either side hides the shared card and prevents its call. If the match breaks, the original dismissal stays in effect. The other open request can appear as a quiet, generic card, including after a restart.

Before matching copies, the database reader checks privacy flags on the enclosing record, message, prompt, individual questions and activity data. A possible copy in a sidebar or ordinary chat can hide the words even when the two records stay separate. This precaution alone never shares a link, call, dismissal or resolution. Distinct confirmed channel origins stay separate. The watcher saves hashed privacy identifiers across restarts.

If the check before the chime or speech first sees a privacy flag, the watcher keeps that restriction even if the flag disappears before the next refresh. It hides the affected wording and routing on the next card update, including on cached cards during a database outage. Only the watcher writes these restrictions to state, at the next save or an orderly stop. A crash or failed save before then can lose the restriction. A separate terminal `check` sees only saved history and its own read.

The database lookback is seven days. The reader needs usable identifiers and evidence it can see or has retained. It cannot infer a missing privacy flag or a copy that disappeared before the first read. A later flag cannot undo words already displayed, prepared or played. An earlier card can remain visible until the window refreshes, especially if a card update fails.

## Recovery and sound delivery

- Existing questions are quiet on startup. A request already saved as pending resumes after two fresh reads. A failed read breaks the sequence. On recovery from a failed first read, an original timestamp during the outage can distinguish a new arrival from older questions. Missing or unusable timestamps on that first list leave a card only.
- One sound is prepared at a time while the watcher refreshes cards. Corrections can replace prepared words. The watcher records an attempt before playback and checks the current ID, wording and dismissal again before the chime and speech. A change after sound starts cannot undo sound already played.
- If an error occurs while starting sound, the watcher blocks the attempt if it can still prevent playback. Even a delayed start then stays blocked. If the audio routine has already taken the request, the watcher tracks its result. An error alone cannot prove that the Mac stayed silent.
- If speech preparation fails, the watcher can still chime. If the chime cannot load, it can still speak after a fresh check. Once either sound may have reached the Mac’s playback service, the watcher skips replay, even if the other sound fails. It cannot tell whether you heard the sound.
- If a final check cancels a call before the chime, the watcher gives untried requests from either source priority when choosing what to prepare next. The first retry is eligible after two fresh reads. Another cancellation for the same pending request adds a 30-second wait. Dismissing or closing that request clears its retry history.
- If neither sound could start, the reminder stays pending through an orderly stop. A retry requires two fresh observations. The watcher waits 30 seconds for that request after a failed preparation submission or a load failure with no sound. Other requests can proceed. A blocked playback submission gets one earlier retry after at least two seconds. Restarting clears the delay and still requires two fresh reads.
- An abrupt stop, an uncertain playback result or a failed cancellation save can leave an attempt recorded. The next start reports that attempt and skips replay. Check OpenBot directly. Silent mode consumes eligible calls without audio.
- Read errors keep the last visible cards marked stale. Card window failures are reported and retried. Invalid state stops the watcher. Keep the files intact for recovery. Never reset history to silence a warning.

Only the text fields are used. A link must be an `openbot://chat/...` address; anything else is ignored. A feed cannot choose sounds, pictures, files or commands. It names the place, and only your own settings say how that place sounds and looks. Use only a file from a writer you trust, because questions are read aloud. If the feed and the local database list the same question, you hear it twice.

## Sound

- One chime (Ping, Glass or Tink, fixed per caller), then speech. Your settings can give each place its own chime, and `--chime` picks one for all. It follows your Mac's sound output and volume; `volume` in your settings makes only the alerts quieter.
- The default voice is the Mac's own. Your settings can name a voice for each place and the speed.
- **A voice program of your own:** `voiceCommand` gets the words of a call on standard input and has to print a WAV file within 40 seconds. It receives the question, so name a program on another computer only if the words may go there.
- When a voice fails, the next one speaks: your own program, Kokoro if you chose it, the voice of the place, the normal voice of the Mac.
- A call longer than about 29 seconds is replaced by a short line that tells you to read the card.
- **Kokoro Heart, if you want it:** install [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) in its own Python environment, with the Python version that project asks for. Get `kokoro-v1.0.onnx` and `voices-v1.0.bin` yourself and put them in one folder. Then:

  ```
  python3 inkhop_alerts.py run --voice kokoro --kokoro-python ~/kokoro-env/bin/python --kokoro-dir ~/kokoro-models
  ```

  Voice `af_heart`, speed 1.0, US English. Kokoro is a speech model that runs on your Mac. The add-on downloads nothing. If Kokoro fails, the Mac voice is used.

## Cards

**Inactive source build.** The Python checks pass. The Swift check of the card window has not run for this version. The updated sidebar date and clock labels, exact selected thread, three-card flow and silent recovery still need proof on macOS.

- **The stack.** The cards start at the top right of the screen. The more there are, the smaller they get. When a column is full, further columns open to its left, and only after that the stack scrolls. A click on the "3 waiting for you" line above them folds them away, and a second click on it unfolds them. A new question unfolds them too. Questions that you have opened and not answered are counted in a separate line, "Seen, still open · 1"; a click on that line shows or hides them. **Clear** beside it closes all of them at once, as the cross would: nothing is answered, new cards stay, and **Show hidden questions** brings them back. Drag a card or that line to move the whole stack. It stays where you put it, also after a restart.
- **New task agent.** The one question "May I create the agent 2_Review Helper?" from a fetched list shows the name, the channel, who asks and the list's "Yes means" line, and says when the model or cost is not in it. It has no Yes or No button: answer in OpenBot.
- **Status.** The panel can show a warning by itself. For an incomplete feed, an unavailable source or unclear card IDs it says "Some cards may be missing. Check OpenBot." It lists server-hidden open questions, items awaiting review and locally dismissed open questions separately. Counts on an incomplete feed are only what the writer reported. Missing counts give no assurance that work is clear. The panel displays counts of 999999 or more as `999999+`.
- **Hidden here.** Only distinct question IDs still open in a successful read count locally. Silent completions, stale entries and old dismissal records alone do not count. A dismissal appears locally while the watcher catches up. The same request in two independent sources may have different IDs. Avoid publishing it twice.
- **Agent chat or thread.** The local database reader uses the agent’s name and the kind of conversation, for example “thread with Writer”. It skips thread and sidebar titles because they can repeat a private question, even an older one. This applies to cards, speech, manual instructions, completion labels and the terminal check. Several threads can have the same label. A valid link still opens the specific chat or thread. Without one, check the request in OpenBot.
- **Channel or channel thread.** OpenBot has no link to a channel, and the link in the list leads to the chat of its lead agent. The card never opens that chat instead. With your permission (below) it chooses the channel in OpenBot by exact name, spaces included. It presses only when one channel row fits. Before that it may show the All list. **It never opens or closes a folder.** If the row is not visible and a closed folder can hold it, it brings OpenBot forward, keeps the card and asks you to open the folder. If the name is not marked unique and a closed folder could hide a second one, it asks you to pick the channel. **It never presses a thread:** a thread card opens its channel and checks the selected thread. The card leaves only when the exact, unique thread is confirmed in the channel heading. Otherwise it stays and names the thread to select before retrying. If you click or press a key while the card is working and the chosen chat then changes or its row goes, it presses nothing further. Without a click or key, such a change is OpenBot redrawing its list, for example "Unread" dropping a chat you have read, and the card goes on. A double click on the card counts as one click. A name that is there twice, a search filled in the sidebar, a row of unknown kind or a reading that was cut short stops it, and the card says what to choose. A channel card works only while OpenBot shows the card's server, proven by exactly one button: the server menu button or the pressed button of the server rail. Its words must fit one server only. A name that the button draws must be the card's name exactly; when it draws none, the whole label must match and a name with a comma proves nothing. So with a narrow sidebar, a sleeping or waking server, or such a name, the card may stay. It does not switch servers; with another server, no name or two such buttons it presses nothing and names the server and the place. Server names can repeat, so a channel card leaves only when this server cannot be mistaken for another: OpenBot in the **Server rail** layout, where this Mac's button says "on this computer", or where the card's server name is on one button only and no server is folded away. In the **Server menu** layout only the open server is named: the card opens the channel, says the server could not be checked, and stays until you close it with the cross. It also stays when a button of the server rail cannot be read or named. A channel counts as reached when its row is the only chosen one in a sidebar read to the end, no thread is chosen and the heading button says "Channel settings" (two chosen rows, also a pinned copy, keep the card); when it says "Open main chat", the card presses it. The Mac shows no channel name in that button, so there the chosen row, seen in two looks in a row, is the proof; a name that can be read and differs means no "Opened". The names the card reads are those of OpenBot in English. Without the permission, or when a name is missing, OpenBot comes to the front and the card says what to choose.
- **A missing name.** When the database or the feed lacks the parent channel, a usable channel name or a needed thread title, the card keeps the words it can safely show. It opens and presses nothing and is never marked as visited.
- **Refresh.** The watcher records the start time of each poll when cards or warnings change and on the first poll at least five seconds after the last write. The panel checks every two seconds. When that list is missing, unreadable, dated in the future or older than 15 seconds, the panel says that updates are paused. Its cards, and the stale cards of a failed source, turn paler. A paler card says "Not refreshed" and opens and presses nothing; the cross still hides it.
- **Clicks.** Click anywhere on a card. The first click counts, also while another app is in front. A card that is opening says so, and a click on another card takes over. Each step checks that the card still says the same, that the same OpenBot window is in front and that there is time left (15 seconds, or 30 when OpenBot was closed). A card that changed shows its new text and asks for another click. A link that was already handed to OpenBot cannot be called back. When a card cannot take you there, it stays and says so in words. No window opens, and the other cards keep working.
- **When a card leaves.** **Opened** means InkHop confirmed the channel or its selected thread. **Sent to OpenBot** means macOS handed off a chat link to OpenBot (also when OpenBot stays on another Space). OpenBot can still reject the destination. The card leaves the desktop, including when it was already under **Seen, still open**. Choose ↗ in the menu bar to show the sent cards, then click the one you want to retry. This writes no visit, dismissal or consumption receipt. Restarting the card window shows any still-listed sent cards again. A launch error keeps the card in the stack. Other questions stay available. Reading in OpenBot moves a question to **Seen, still open**. A failed route, a parent channel without the requested thread, or a revision change keeps the card available to retry. New wording or changed terms can show a fresh card. The question stays open in OpenBot until answered.
- **Manual recovery.** The cross and **Clear** hide cards without opening them. The menu-bar ↶ restores manually hidden open questions silently. Its accessible label and tooltip give the confirmed count when available. During a pause it can offer recovery without a count. A successful visit never adds to that count or comes back through restore. After the last ordinary visit the desktop clears unless a warning remains. A manual hide briefly offers undo on the desktop. A successful click or restore ends the offer. InkHop keeps a restore request until every list has been read afresh and the result saved. A later cross still counts. After seven days it drops the request, also when a list was never read again. Completed cards and server-hidden questions stay hidden. Clicking, reading and restoring approve nothing.
- **Optional permission.** Only choosing a channel for you needs it. macOS calls it Accessibility. It lets a program control other apps, so give it only if you want this. A card asks after you click **Let InkHop open it…** and uses it only for channel cards. While one shows, it asks OpenBot to describe its window to macOS and leaves that on; it reads and presses only after your click. The description can make OpenBot slower. Quitting OpenBot should end it; neither is checked. It reads the names in OpenBot's sidebar, its server button and the heading of the open channel, never the messages. When the chosen row changes it also asks macOS how long ago the last mouse click and key press were, not which key or where. It presses only the All list, the channel and, for a channel card, the heading button that leads back to the channel. The permission belongs to **InkHop Cards** in System Settings, Privacy & Security, Accessibility. Never give it to Terminal or Python.
- Database links use this Mac’s `local` server. A feed can supply a server-specific chat link.

**Still to verify on a Mac.** This version was built with `build-app` on one Mac and tried with made-up cards: a chat card opened the right chat and left, with OpenBot in front and on another Space. Everything else below is still open. Use a matching watcher. Click a chat thread, a channel and a channel thread, with OpenBot in front, behind and closed. Try a pinned channel, a folded folder, a narrow sidebar, two equal names and a channel on another server. Check that macOS reports the row, server button, main area and heading names the card expects; if it does not, the card refuses to press. Check two chosen rows, two server names that begin alike (such as "Work" and "Work, West"), two servers with the same name in both server layouts and with a server folded away, and the menu bar item after the last card has gone. Check the permission switch, two quick clicks on different cards, the cross while a card is opening, and a question that you opened but did not answer. Then check warning-only startup, sleep and wake, and shutdown. Then the stack: folding, moving, many cards, drawings, dark mode and Reduce Motion. Then your settings: a fetched list, volume, voices, quiet hours, each command and the start at login. Offline checks cannot verify those window behaviors.

## When something is wrong

| What you see | What it means |
|---|---|
| `Alerts are already running.` | Only one watcher runs at a time. Stop it first. |
| `OpenBot database not found` | Pass `--db /path/to/openbot.db`, or use `--feed` with `--no-db`. |
| `Could not read the OpenBot database` | It may be busy, or an OpenBot update changed it. The last cards stay. |
| `The feed is more than 20 minutes old.` | The syncing stopped. No new calls from the feed until it is fresh. |
| `No cards: run build-app first` | InkHop Cards.app is missing. Run `build-app`. Calls still work. |
| `InkHop Cards was not changed.` | The build or its signature check failed. The old app stays. The line says why. |
| `An earlier update stopped half way.` | The app is missing and the line names the kept old app. Move it back, then build again. |
| `Stop the alerts first, then build again.` | The app is not replaced while the alerts run. |
| A card says what to choose in OpenBot | It could not find that place by name, or it may not press it. The card keeps its question, the short line says what happened, and resting the pointer on it shows the rest. Choose the place yourself, or click the card again. |
| `Kokoro did not work` | Check the two paths. The Mac voice is used meanwhile. |
| No sound for an old question | On purpose: questions already open when you start get a card, not a call. |
| No call for a repeated question | Each id rings once, and stays remembered for 7 days after it closes or you dismiss it. Use a new id for a new question. |
| `Stop requested, but alerts are still running.` | A call was still playing. Run stop again, or press Ctrl+C. |
| `settings.json: …` | That entry is wrong. Nothing starts until it is right. |
| `Your list could not be fetched: …` | The last good list stays. Try the same command in Terminal. |
| A voice `did not work` | The next voice is used meanwhile. |
| `Stop the alerts first. macOS then starts them itself.` | `login on` needs the running alerts to end first. |
| `… is not InkHop's. It is left alone.` | Another file has the name of the login entry. Look at it yourself. |
| A card, but no call | Quiet hours, a pause or `off`. `on` ends a pause. |
| A card without your drawing | The file is missing or breaks a rule under "Your own drawings". |

## Privacy

- The database is opened read only. The add-on opens no network connection of its own and sends nothing. With the Kokoro voice, your own model files run on your Mac.
- Two programs that you name yourself may use the network: `fetch` gets a list, and `voiceCommand` receives the words of each call, the question included. Without your settings not even that.
- It reads agent messages, channel and agent names and question cards from the last 7 days. It uses only the marker lines, card questions and, if you name one, the words in your question colour, never your answers. With a colour it also looks at when a person wrote in a place and how that message begins, to tell your own words from the request of another agent. It also reads how far you have read each chat and channel, so that a card can leave once you have been there.
- Completion summaries appear on screen and in `check` output, up to 120 characters. Keep secrets out of them. The question is read aloud and shown on screen. Use `--silent` when others can hear, and remember screen sharing.
- State is in `~/Library/Application Support/Inkhop Alerts/` with owner-only permissions. `state.json` stores timestamps and identifiers for calls, pending work, privacy, resolutions, outages, dismissals, session pairs and ambiguous matches. `dismissed.json` records dismissals. `opened.json` records confirmed arrivals. `consumed.json` records the revisions cleared by a successful click, after confirmed arrival. Earlier handoff receipts keep their recorded effect. `alive.json` is the watcher’s sign of life for the card window, and `cards.lock` keeps it to one window. `steps.log` holds the seconds and a fixed reason for each step of a click on a channel card, never a name or other words; it starts again after 64 KB. `position.json` holds where the stack stands and whether it is folded, `control.json` a pause and whether calls speak, `restore.json` a click on the hidden-questions button, `restore.pending.json` such a click that the watcher has taken over and not finished, and `fetched.json` the last good list with its words; that file stays after a stop. `alerts.log` is there only with the start at login. `settings.json` and the folder `art` are your own files; no update touches them. Legacy identifiers can include chat IDs. `cards.json` contains visible text, manual routing labels, the poll time and status. Status contains only counts and flags. The watcher removes this file on normal stop.
- Questions expire seven days after the last observation. Active marks are refreshed on successful reads. An absence or outage of seven days can outlast that history. Dismissed job hashes do not expire. The opened table shares its 50,000-entry budget between opened and click receipts. At the table limit or 32 MiB per file, further growth stops with an error instead of silently evicting dismissals. Preserve both files for recovery. Unreadable, malformed or oversized click history pauses new calls. The watcher retains trusted receipts and continues showing unrelated cards. It retries the file on later polls. Visit marks from `opened.json` that would pass either limit are left out with one warning; dismissals, calls and the state stay as they are.

## Limits

- Two servers whose names differ only after a comma can be taken for each other when InkHop picks a channel. Such a card stays in the Server menu layout.
- Two channels with parent channels of the same name count their thread titles together; the card then stays and says where to go.
- A feed from a server that calls itself `Local` is never pressed; the card stays and says where to go.
- Only OpenBot on Mac. Other chat apps, including Grok, are not supported.
- It depends on how OpenBot stores chats. That is not a public interface, so an update can break it.
- Question cards, `INKHOP ASK` lines and questions in your colour are detected. Command or file approval pop-ups, sign-in cards and other OpenBot requests are not, unless the agent also writes an `ASK` line.
- The same question in two lists, or in a list and the local database, is announced twice. The same job in both sources gets two silent cards. Use one source per job.
- Use a single database and stable feed namespace per account. Different databases reusing the same native IDs cannot be distinguished. A request that opens and closes entirely between reads may never be observed.
- Questions that came while the alerts were off get a card and no call. After a restart in quiet hours, the questions that wait call one after another instead of once for all.
- `skip` closes only the cards of completed jobs, not question cards.
- Each drawing is a small web page of its own, so many of them need more memory.
