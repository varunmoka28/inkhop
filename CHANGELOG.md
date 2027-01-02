# Change log

## Unreleased

### Added
- 150 moving icons for software engineers and vibe coders in the icon market, such as race condition, rebase, context
  rot and yak shaving, and 100 for cloud, data and security teams, such as split brain, slow query and honeypot. **Latest** in the gallery now shows these and the AI mascots.

## 0.7.0

The Mac alerts were built on one Mac (macOS 15.8) and tried twice with made-up test cards, without sound, just before this
version. Only the line that `check` prints under an `INKHOP ASK` question came after those tries.
Seen working there: a click opens the right chat, the card leaves also when OpenBot is on another Space, ↗ brings it back,
the cards leave the keyboard alone, and mascot, agent and drawn pictures move. Skip and the rule for coloured statements
passed there as functions, not on screen. Not seen on a Mac: an installed and signed copy of this version, clicks on channel and thread
cards, a failed hand-over, and sound.

### Added
- New Genshin agent icons in `genshin-agents/`: 26 characters with three moving variations each, drawn from their
  skills, stories and habits. They replace the older avatar files. A separate gallery page, `market/genshin/`, shows
  them with sample notification cards, and a new **Games** page, `market/games/`, leads to it. Unofficial fan art of HoYoverse characters: not CC0 and not in the catalogue.
- `inkhop_alerts.py check` names each `INKHOP ASK` card where you wrote after the question, with the `INKHOP DONE` line
  its agent still has to write. The rule for agents in `addons/openbot-mac/README.md` now asks them to look at their
  own open ids each time you write. Nothing closes by itself. Not tried on a Mac.
- Full macOS alert feature parity with 3.0-r2 in `addons/openbot-mac/`:
  - Click opens the exact channel via optional macOS Accessibility permission (and names the thread for you),
    with sidebar folder/pin metadata, server-name verification and safety stops.
  - Read marks and visit tracking (`opened.json`), **Seen, still open** fold, **Clear**, and **Show hidden
    questions** (`restore.json`).
  - Version 1 feed schema (`schemaVersion: 1`, `request-v1:` identity, strict row checks, `historical` and
    `opened` flags, `partial`, `hiddenCount`/`reviewCount`/`openCount`, older-snapshot refusal), retiring edited
    messages, and pairing/quarantining duplicate channel+thread copies.
  - Sound settings (`volume`, `voiceCommand`, `speechRate`, `quietHours`, `quietUnlessUsed`, per-place `chime`,
    `voice` and `drawing`), background audio preparation with final pre-flight checks and retries, and CLI
    controls (`pause`, `off`, `on`, `voice on|off`, `skip`).
  - Coloured questions (`questionColour`), up to 8 extra local lists (`lists`), local card pictures and saved
    faces (`inkhop_pictures.py`, `teams`), new-task-agent cards (`agentName`/`agentFacts`), and panel warnings.
  - Collapsible, movable multi-column card stack (`position.json`), window heartbeat and auto-restart
    (`alive.json`, `cards.lock`, `checkedAt`), standalone package metadata (`addons/openbot-mac/pyproject.toml`,
    `inkhop-notifications` entry point), and `build-app` for `~/Applications/InkHop Cards.app`.
  - Mascot pictures work alongside all of the above (custom `drawing` -> mascot pack in `market/mascots/pack`
    or `<state>/mascots` -> face/generated HTML -> sample GIF -> built-in drawing).
- `inkhop_alerts.py login on` and `login off` manage the Mac login item (`io.github.varunmoka28.inkhop.alerts`),
  refusing to replace or delete an item that starts another copy unless `--replace-login` is passed. Not tried on a Mac.
- The Mac card window starts with the 5-argument heartbeat form (`alive.json`, `opened.json`) and uses the full
  state tables (`opened`, `private`, `partners`, `quarantine`, `resolutions`, `outages`, `feed_v1`).
- The Mac watcher can fetch the question list with your own `fetch` command from `settings.json`
  (`fetch`, `fetchEvery`). Not tried on a Mac or against a real server.
- The Mac cards can show the mascot pictures: the sender from the agent's provider and model, the action from
  the kind of request. This needs the mascot pack from the `mascots-v1.0.0` release; without it, cards fall back
  to local drawings/pictures or the five moving icons. Mascot and sample GIFs pause when macOS Reduce Motion is on. The pause has not been tried on a Mac.

### Fixed
- A coloured statement without a question mark makes no card.
- Card clicks on the Mac. What was seen on a Mac stands at the top of this version:
  - A chat card moves to the menu bar's ↗ list once macOS hands the link to OpenBot, also when OpenBot is on another
    Space. A channel card leaves only when the channel is seen to be open. An exact, unique thread that is already
    selected counts as open.
  - ↶ brings hidden questions back without a sound.
  - Click receipts are kept in `consumed.json`, so an old click cannot hide a newer question.
  - A cross belongs to the words on the card. A question whose words or terms change shows a fresh card. A question
    with terms that was closed in an older version may show once more.
  - `skip` closes finished-job cards only. Question cards stay until you close or open each one.
  - A question that OpenBot removed no longer comes back as a card from an old activity line.
  - A new-agent card shows every term, and all of a long "Yes means" line.
- Removed unused helper functions, duplicate definition and unused imports, and fixed a Python 3.10 f-string quote reuse in `market/build.py`.
- Stopping a manual `check` or closing the terminal during `run` (`SIGHUP`) now closes the fetch command's whole
  process group in a `finally` block.
- `login on` checks that `state.json` is readable before changing the login item, refuses to overwrite or delete
  another copy's item without `--replace-login`, and puts back and restarts the earlier file if macOS refuses or
  times out. Not tried on a Mac.
- Questions marked private, hidden, sensitive or redacted (including all privacy flags in version 1 feeds) or
  remembered in `state.json`'s `private` table never show their full text, terms, server/folder metadata or agent
  face picture. A private completed job in an unversioned fetched list is skipped without blocking the list.
- A fetched list with one invalid entry or a non-finite JSON number (such as `1e999`) is refused as a whole. The
  first fetch obeys `stop`, and stopping a fetch also ends what the command started.
- A damaged `state.json` is left as it is and the alerts do not start.
- Dismissing one question card no longer hides another whose identifiers contain colons. An older dismissal with such an identifier may show its question once more.
- Removed, replaced and archived messages no longer raise or close an alert. A question that replaces a
  removed one now shows, and a removed question no longer comes back from its old activity record.
- Questions whose sender, place, number or text differ only after the shortened length now get separate cards. A dismissed card with a value at or over that length may show once more.
- Feed cards show the whole question and its terms. Two questions without a number that differ only in
  their terms get separate cards. A dismissed card without a number that carries terms may show once more.
- A moving path no longer glues two numbers together when a sign or dot separated them, as in `10-5`.
- The Mac card window source declares the watcher process number so that it can be built.
- The Mac cards should no longer take the keyboard when they start, and after a message window that does
  not open OpenBot the keyboard should go back to the app before. The start was tried on a Mac, the message window was not.

## 0.6.1

### Changed
- The InkHop skill and the guide now say who makes channel pictures in OpenBot: only the main agent, by default
  and without being asked, for every new channel and any channel without a picture. Other agents do not draw,
  request, review or set them. A picture the owner chose stays, and work never waits for a picture.
  The `inkhop` command works as in 0.6.0.

## 0.6.0

### Added
- `inkhop agency create`, `list` and `creator`: agent definitions with one of seven Archon personalities.
  An agent holds only the technical skills you assign. A region is active once you have an agent from it.
- Notification mascot preview gallery using the published artwork pack.
