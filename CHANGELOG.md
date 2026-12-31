# Change log

## Unreleased

### Added
- `inkhop_alerts.py login on` and `login off` start the Mac alerts at login. Not tried on a Mac.
- The Mac card window also accepts the start arguments of a fuller InkHop watcher instead of ending with
  exit 2, and saved state tables that this version does not use are kept. Not compiled or tried on a Mac.
- The Mac watcher can fetch the question list with your own `fetch` command from `settings.json`
  (`fetch`, `fetchEvery`). Not tried on a Mac or against a real server.
- The Mac cards can show the mascot pictures: the sender from the agent's provider and model, the action from
  the kind of request. This needs the mascot pack from the `mascots-v1.0.0` release; without it the five moving
  icons stay. Not tried on a Mac.

### Fixed
- Dismissing one question card no longer hides another whose identifiers contain colons. An older dismissal with such an identifier may show its question once more.
- Removed, replaced and archived messages no longer raise or close an alert. A question that replaces a
  removed one now shows, and a removed question no longer comes back from its old activity record.
- Questions whose sender, place, number or text differ only after the shortened length now get separate cards. A dismissed card with a value at or over that length may show once more.
- Feed cards show the whole question and its terms. Two questions without a number that differ only in
  their terms get separate cards. A dismissed card without a number that carries terms may show once more.
- A moving path no longer glues two numbers together when a sign or dot separated them, as in `10-5`.
- The Mac card window source declares the watcher process number so that it can be built.
- The Mac cards should no longer take the keyboard when they start, and after a message window that does
  not open OpenBot the keyboard should go back to the app before. This repair has not been tried on a Mac.
