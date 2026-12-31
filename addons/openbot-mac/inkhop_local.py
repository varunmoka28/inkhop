"""Your own settings for the Inkhop alerts: a list to fetch, quiet hours, sounds, voices, drawings, the login item.

All of it is optional. Without settings.json nothing is fetched, calls come at any hour and cards show no drawing.
The file stays on this Mac beside the saved state. It can name programs, which then run as you. So it has to
belong to you, and nobody else may be able to write it.
"""
import array
import hashlib
import json
import os
import plistlib
import re
import signal
import stat
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass, field

LABEL = "io.github.varunmoka28.inkhop.alerts"      # the login item
AGENTS = os.path.expanduser("~/Library/LaunchAgents")
SETTINGS_BYTES = 64 * 1024
FETCH_SECONDS = 25
FETCH_BYTES = 2 * 1024 * 1024
VOICE_SECONDS = 40
# A place that settings.json does not name still keeps a chime and a voice of its own, chosen by its name.
SPARE = {"chime": ("Tink", "Pop", "Bottle", "Purr", "Funk", "Morse"),
         "voice": ("Samantha", "Karen", "Tessa", "Moira")}
PLACE = {"chime": re.compile(r"[A-Za-z]{1,32}"), "voice": re.compile(r"[^\W\d_][\w ().-]{0,63}"),
         "drawing": re.compile(r"[a-z0-9][a-z0-9-]{0,39}")}
CHARACTERS = ("pencil", "gear", "nodes", "window", "flag", "server", "drop", "mug")
LIST_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
CLOCK = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
APPROVAL = re.compile(r"\b(?:may|approve|approval|permission|allow|go ahead)\b", re.I)


class SettingsError(ValueError):
    """settings.json is wrong. Nothing starts with only half of it."""


class LoginError(Exception):
    """The login item was not changed."""


@dataclass(frozen=True)
class Settings:
    fetch: tuple = ()               # a program and its words; it prints the list
    fetch_every: int = 60           # seconds
    lists: tuple = ()               # further lists on this Mac: (name, path)
    question_colour: str = ""       # "#RRGGBB"
    volume: float = 1
    voice_command: tuple = ()       # gets the words on standard input and prints a WAV file
    speech_rate: int = 0            # words a minute for the Mac voice; 0 is its own speed
    quiet_hours: tuple = ()         # two times in minutes after midnight
    quiet_unless_used: int = 10     # minutes; 0 keeps the quiet hours quiet in any case
    places: dict = field(default_factory=dict)
    teams: dict = field(default_factory=dict)       # a word in a place name -> a character of the card pictures


def _wrong(name, words):
    raise SettingsError("settings.json: %s %s." % (name, words))


def _number(name, value, low, high, kinds=(int,)):
    if type(value) not in kinds or not low <= value <= high:
        _wrong(name, "has to be a number from %s to %s" % (low, high))
    return value


def _command(name, value):
    """A program and its words. It is started directly, never through a shell."""
    if (not isinstance(value, list) or not 1 <= len(value) <= 64
            or any(not isinstance(word, str) or not word or "\0" in word for word in value)):
        _wrong(name, "has to be a list of words, the program first")
    program = os.path.expanduser(value[0])
    if not os.path.isabs(program):
        _wrong(name, "has to name its program with the full path")
    return (program, *value[1:])


def _lists(name, value):
    if not isinstance(value, dict) or len(value) > 8:
        _wrong(name, "has to hold at most 8 names, each with a path")
    found = []
    for key, path in value.items():
        path = os.path.expanduser(path) if isinstance(path, str) else ""
        if not LIST_NAME.fullmatch(key) or not os.path.isabs(path):
            _wrong(name, "needs small letters, digits or dashes as names, and full paths")
        found.append((key, path))
    return tuple(found)


def _hours(name, value):
    found = [CLOCK.fullmatch(one) if isinstance(one, str) else None for one in value] if isinstance(value, list) else []
    if len(found) != 2 or not all(found) or found[0][0] == found[1][0]:
        _wrong(name, 'has to be two different times such as ["22:00", "07:00"]')
    return tuple(int(one[1]) * 60 + int(one[2]) for one in found)


def _places(name, value):
    if not isinstance(value, dict) or len(value) > 512:
        _wrong(name, "has to hold at most 512 places")
    for place, look in value.items():
        if not place or not isinstance(look, dict) or look.keys() - PLACE.keys():
            _wrong(name, "may give each place a chime, a voice and a drawing, nothing else")
        for what, choice in look.items():
            if not isinstance(choice, str) or not PLACE[what].fullmatch(choice):
                _wrong(name, "has a %s that is not a plain name" % what)
    return value


def _teams(name, value):
    if not isinstance(value, dict) or len(value) > 64:
        _wrong(name, "has to hold at most 64 words, each with a character")
    for word, character in value.items():
        if not word or character not in CHARACTERS:
            _wrong(name, "has to give each word one of: " + ", ".join(CHARACTERS))
    return value


def _colour(name, value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        _wrong(name, "has to look like #AA3300")
    return value


ENTRIES = {
    "fetch": ("fetch", _command),
    "fetchEvery": ("fetch_every", lambda name, value: _number(name, value, 15, 900)),
    "lists": ("lists", _lists),
    "questionColour": ("question_colour", _colour),
    "volume": ("volume", lambda name, value: _number(name, value, 0, 1, (int, float))),
    "voiceCommand": ("voice_command", _command),
    "speechRate": ("speech_rate", lambda name, value: _number(name, value, 80, 400)),
    "quietHours": ("quiet_hours", _hours),
    "quietUnlessUsed": ("quiet_unless_used", lambda name, value: _number(name, value, 0, 240)),
    "places": ("places", _places),
    "teams": ("teams", _teams),
}


def _unique(pairs):
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("an entry is there twice")
    return found


def read_settings(path, needed=False):
    """Your settings, checked as a whole. Without the file there are none, and that is fine."""
    if not needed and not os.path.lexists(path):
        return Settings()
    if not os.path.isfile(path):
        raise SettingsError("%s is missing or not a normal file." % path)
    try:
        with open(path, "rb") as handle:
            about = os.fstat(handle.fileno())
            raw = handle.read(SETTINGS_BYTES + 1)
    except OSError as error:
        raise SettingsError("Cannot read %s (%s)." % (path, type(error).__name__))
    if about.st_uid != os.getuid() or stat.S_IMODE(about.st_mode) & 0o022:
        raise SettingsError("%s can name programs that run as you. Make it yours alone: chmod 600." % path)
    if len(raw) > SETTINGS_BYTES:
        raise SettingsError("%s is larger than 64 KiB." % path)
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as error:
        raise SettingsError("%s is not valid JSON: %s." % (path, error))
    if not isinstance(data, dict):
        raise SettingsError("%s has to be one JSON object." % path)
    values = {}
    for name, value in data.items():
        if name not in ENTRIES:
            raise SettingsError("settings.json: unknown entry %s." % json.dumps(name))
        own, check = ENTRIES[name]
        values[own] = check(name, value)
    return Settings(**values)


class Fetcher:
    """Runs your fetch command now and then and hands over what it prints. It never waits for it."""

    def __init__(self, command, every, keep, log, start=subprocess.Popen, clock=time.monotonic):
        self.command, self.every, self.keep, self.log = list(command), every, keep, log
        self.start, self.clock = start, clock
        self.process = self.output = None
        self.trouble = ""
        self._next = self._until = 0

    def tick(self):
        """Call this about once a second."""
        now = self.clock()
        if self.process is None:
            if now >= self._next:
                self._next, self._until = now + self.every, now + FETCH_SECONDS
                self._begin()
            return
        code = self.process.poll()
        if code is None:
            if now >= self._until:
                trouble = "it took longer than %d seconds" % FETCH_SECONDS
            elif os.fstat(self.output.fileno()).st_size > FETCH_BYTES:
                trouble = "it is larger than 2 MiB"
            else:
                return
        elif code:
            trouble = "the command failed (%d)" % code
        else:
            self.output.seek(0)
            trouble = self.keep(self.output.read(FETCH_BYTES + 1))
        self.close()
        self._say(trouble)

    def _begin(self):
        try:
            self.output = tempfile.TemporaryFile()
            kwargs = {"start_new_session": True} if self.start is subprocess.Popen else {}
            self.process = self.start(self.command, stdin=subprocess.DEVNULL, stdout=self.output,
                                      stderr=subprocess.DEVNULL, **kwargs)
        except (OSError, ValueError) as error:
            self.close()
            self._say("the command did not start (%s)" % type(error).__name__)

    def _say(self, trouble):
        if trouble and trouble != self.trouble:
            self.log("Your list could not be fetched: %s. The last good one stays." % trouble)
        elif self.trouble and not trouble:
            self.log("Your list can be fetched again.")
        self.trouble = trouble

    def once(self, stopping=lambda: False):
        """One fetch, waited for. Returns what was wrong with it, or nothing."""
        try:
            self.tick()
            while self.process is not None and not stopping():
                time.sleep(0.2)
                self.tick()
            return self.trouble
        finally:
            self.close()

    def close(self):
        if self.process is not None and self.process.poll() is None:
            pid = getattr(self.process, "pid", None)
            if self.start is subprocess.Popen and isinstance(pid, int) and pid > 0:
                try:
                    os.killpg(os.getpgid(pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except OSError:
                    self.process.kill()
            else:
                self.process.kill()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if self.output is not None:
            self.output.close()
        self.process = self.output = None


def coloured_questions(text, colour):
    """The questions that a message sets in your question colour, each one whole. A statement is none."""
    if not isinstance(text, str) or not colour:
        return []
    text = re.sub(r"```.*?(?:```|\Z)", " ", text, flags=re.S)       # an example in code asks nothing
    text = re.sub(r"`[^`\n]*`", " ", text)
    found, end = [], None
    for piece in re.finditer(r"\\textcolor\{%s\}\{\\textsf\{((?:[^{}\\]|\\.)*)\}\}" % re.escape(colour), text, re.I):
        words = re.sub(r"\\(.)", r"\1", piece[1].strip())
        if end is not None and not text[end:piece.start()].strip("$ \t"):
            found[-1] += " " + words          # the next part of the same question
        else:
            found.append(words)
        end = piece.end()
    return [words for words in found if "?" in words]        # without one it is a statement


def need(words):
    return "approval" if APPROVAL.search(words) else "review" if "review" in words.lower() else "answer"


def read_control(path, now):
    """What pause, off, on and voice left behind: (no call now, words are spoken). A damaged file silences nothing."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        until, voice = data.get("pausedUntil"), data.get("voice")
    except (OSError, ValueError, AttributeError, RecursionError):
        return False, True
    return type(until) in (int, float) and (until == 0 or now < until), voice is not False


def in_quiet_hours(hours, now):
    if not hours:
        return False
    start, end = hours
    clock = time.localtime(now)
    minute = clock.tm_hour * 60 + clock.tm_min
    return start <= minute < end if start < end else minute >= start or minute < end


def used_within(minutes, run=subprocess.run):
    """True when someone used the mouse or the keyboard of this Mac in the last minutes."""
    if not minutes:
        return False
    try:
        told = run(["/usr/sbin/ioreg", "-c", "IOHIDSystem", "-d", "4"], stdin=subprocess.DEVNULL,
                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    idle = re.search(rb'"HIDIdleTime" = ([0-9]+)', told or b"")          # nanoseconds
    return bool(idle) and int(idle[1]) < minutes * 60 * 10 ** 9


def calls_wait(settings, control_file, now, used=used_within):
    """True while no call may be heard. What comes meanwhile stays on the cards and gets one call afterwards."""
    paused, _ = read_control(control_file, now)
    return paused or (in_quiet_hours(settings.quiet_hours, now) and not used(settings.quiet_unless_used))


def own_place(places, name):
    """The chime, the voice and the drawing of one place. Without places in settings.json there are none."""
    if not places:
        return {}
    look = {**places.get("*", {}), **places.get(name, {})}
    for what, choice in SPARE.items():
        if what not in look:
            taken = {place.get(what) for place in places.values()}
            free = [one for one in choice if one not in taken] or choice
            look[what] = free[int(hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:16], 16) % len(free)]
    return look


def quieter(source, target, volume):
    """Write a copy of a sound at this volume. macOS plays short sounds only as loud as the Mac is set."""
    with tempfile.TemporaryDirectory() as folder:
        plain = os.path.join(folder, "plain.wav")
        subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@44100", "-c", "1", source, plain], check=True,
                       timeout=20, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with wave.open(plain, "rb") as sound:
            rate, samples = sound.getframerate(), array.array("h", sound.readframes(sound.getnframes()))
    for n, sample in enumerate(samples):
        samples[n] = int(sample * volume)
    with wave.open(target, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(samples.tobytes())


def spoken(command, words, target):
    """Hand the words to your own voice program on standard input. It has to print a WAV file."""
    try:
        with open(target, "wb") as out:
            subprocess.run(list(command), input=words.encode("utf-8"), stdout=out, stderr=subprocess.DEVNULL,
                           check=True, timeout=VOICE_SECONDS)
        with wave.open(target, "rb") as sound:
            return sound.getnframes() > 0
    except (OSError, ValueError, subprocess.SubprocessError, wave.Error, EOFError):
        return False


def _same_program(existing, expected):
    if not isinstance(existing, list) or not existing or not all(isinstance(w, str) for w in existing):
        return False
    if not expected:
        return True
    prefix = existing[:len(expected)]
    if len(prefix) != len(expected):
        return False
    return [os.path.realpath(w) for w in prefix] == [os.path.realpath(w) for w in expected]


def login_item(on, words, log, agents=AGENTS, run=subprocess.run, pause=time.sleep, replace=False, program=None):
    """Start the alerts at login, or no longer. It touches one file with InkHop's own name, nothing else."""
    path, user = os.path.join(agents, LABEL + ".plist"), "gui/%d" % os.getuid()
    previous = None
    if os.path.lexists(path):
        try:
            with open(path, "rb") as handle:
                raw = handle.read()
                parsed = plistlib.loads(raw)
                own = not os.path.islink(path) and parsed.get("Label") == LABEL
                if own:
                    previous = raw
        except Exception:                 # damaged: not proven to be InkHop's
            own = False
            parsed = {}
        if not own:
            raise LoginError("%s is not InkHop's. It is left alone." % path)
        if not replace and program and not _same_program(parsed.get("ProgramArguments"), list(program)):
            existing = parsed.get("ProgramArguments") or []
            shown = " ".join(str(w) for w in existing[:2]) or "another copy"
            raise LoginError("The existing login item starts another copy of InkHop (%s). "
                             "Leave it alone, or pass --replace-login to take it over." % shown)

    def launchctl(*command):
        return run(["/bin/launchctl", *command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=30).returncode

    def restore_previous():
        if previous is not None:
            handle, temp = tempfile.mkstemp(dir=agents)
            try:
                with os.fdopen(handle, "wb") as out:
                    out.write(previous)
                os.replace(temp, path)
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)
            try:
                launchctl("bootstrap", user, path)
            except (OSError, subprocess.SubprocessError):
                pass
        elif os.path.lexists(path):
            os.unlink(path)

    replaced = False
    try:
        launchctl("bootout", "%s/%s" % (user, LABEL))      # fails when it was not loaded, and that is fine
        if not on:
            if os.path.lexists(path):
                os.unlink(path)
            return
        os.makedirs(agents, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=agents)
        try:
            with os.fdopen(handle, "wb") as out:
                plistlib.dump({"Label": LABEL, "ProgramArguments": list(words), "RunAtLoad": True,
                               "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 60,
                               "EnvironmentVariables": {"PYTHONUNBUFFERED": "1"},
                               "StandardOutPath": log, "StandardErrorPath": log}, out)
            os.replace(temp, path)
            replaced = True
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        if launchctl("bootstrap", user, path):
            pause(2)                      # right after a bootout macOS can need a moment
            if launchctl("bootstrap", user, path):
                restore_previous()
                raise LoginError("macOS did not accept the login item. Look under System Settings, General, "
                                 "Login Items.")
    except (OSError, subprocess.SubprocessError) as error:
        if replaced:
            try:
                restore_previous()
            except OSError:
                pass
        raise LoginError("The login item was not changed (%s)." % type(error).__name__)
