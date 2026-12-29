# Change log

## Unreleased

### Fixed
- Dismissing one question card no longer hides another whose identifiers contain colons. An older dismissal with such an identifier may show its question once more.
- Removed, replaced and archived messages no longer raise or close an alert.
- Questions whose sender, place, number or text differ only after the shortened length now get separate cards. A dismissed card with such a long value may show once more.
- A moving path no longer glues two numbers together when a sign or dot separated them, as in `10-5`.
