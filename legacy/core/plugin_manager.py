"""Dynamic plugin loading, built-in plugin templates and safe execution helpers.

Plugins are plain Python files in the user's plugin folder.  A plugin may define:

    NAME, DESCRIPTION, VERSION, DEFAULT_ENABLED, TOGGLE ("code" | "realism")
    transform_text(text, context) -> str
    on_keystroke(char, index, text, context) -> float | None   # extra delay seconds
    run_action() -> str | None

The module is imported with ``importlib.util``.  Broken plugins never crash the
application: they appear in the manager with an error message and can be fixed
with the built-in editor.
"""

from __future__ import annotations

import importlib.util
import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Iterable

from PySide6.QtCore import QObject, Signal

from .config import PLUGIN_API_VERSION, TOGGLE_CODE, TOGGLE_REALISM

DEFAULT_PLUGIN_FILES = (
    "01_smart_ide_code_typer.py",
    "02_dynamic_variables.py",
    "03_natural_essay_rhythm.py",
)

_import_counter = itertools.count(1)


class PluginError(Exception):
    """Raised when plugin source cannot be validated or loaded."""


# --------------------------------------------------------------------------- #
# Built-in plugin templates (also shipped as physical files in ./plugins)
# --------------------------------------------------------------------------- #

DEFAULT_PLUGIN_SOURCES: dict[str, str] = {}

DEFAULT_PLUGIN_SOURCES["01_smart_ide_code_typer.py"] = '''"""Smart IDE Code Typer - indentation and bracket aware code typing.

Synced with the CODE checkbox (TOGGLE = "code").

* Normalises tabs to four spaces and CRLF/CR line endings to LF.
* Sets ``context["code_mode"] = True`` so the typing engine clears IDE
  auto-indentation after every Enter and retypes the exact leading spaces.
* Adds short, deterministic settle delays after newlines and code punctuation.
* Leaves auto-closed brackets/quotes alone: mainstream editors overtype a
  closing bracket or quote when the matching closer is typed.
"""

NAME = "Smart IDE Code Typer"
DESCRIPTION = "Indentation, bracket-safe code typing for IDEs"
VERSION = "1.0.0"
DEFAULT_ENABLED = True
TOGGLE = "code"

_NEWLINE_PAUSE = 0.045
_CODE_PUNCT_PAUSE = 0.018
_CODE_PUNCTUATION = set("{}[]();,")


def transform_text(text, context):
    """Normalise code text for editor-friendly typing and flag code mode."""
    context["code_mode"] = True
    context["code_indent_width"] = 4
    text = text.replace("\\r\\n", "\\n").replace("\\r", "\\n")
    text = text.replace("\\t", "    ")
    return text


def on_keystroke(char, index, text, context):
    """Small settle pauses after newlines and structural punctuation."""
    if not context.get("code_mode"):
        return None
    if char == "\\n":
        return _NEWLINE_PAUSE
    if char in _CODE_PUNCTUATION:
        return _CODE_PUNCT_PAUSE
    return None
'''

DEFAULT_PLUGIN_SOURCES["02_dynamic_variables.py"] = '''"""Dynamic Variables - expand smart placeholders right before typing.

Supported placeholders (case-insensitive, optional inner spaces):

    {{date}}       current date as YYYY-MM-DD
    {{time}}       current time as HH:MM (24 hour)
    {{day}}        English weekday, e.g. Wednesday
    {{clipboard}}  clipboard text captured when typing starts
    {{rand4}}      random four-digit code, 0000-9999
"""

import random
import re

NAME = "Dynamic Variables"
DESCRIPTION = "Expands {{date}}, {{time}}, {{day}}, {{clipboard}}, {{rand4}}"
VERSION = "1.0.0"
DEFAULT_ENABLED = True

_PLACEHOLDER = re.compile(r"\\{\\{\\s*(date|time|day|clipboard|rand4)\\s*\\}\\}", re.IGNORECASE)
_WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def _random_four_digits(context):
    fixed = context.get("rand4")
    if fixed is not None:
        digits = "".join(ch for ch in str(fixed) if ch.isdigit())
        if digits:
            return digits[-4:].rjust(4, "0")
    return "{:04d}".format(random.SystemRandom().randrange(10000))


def transform_text(text, context):
    """Replace known placeholders in a single pass."""
    now = context.get("now")
    if now is None:
        import datetime

        now = datetime.datetime.now()
    clipboard = context.get("clipboard", "") or ""

    def replace(match):
        token = match.group(1).lower()
        if token == "date":
            return now.strftime("%Y-%m-%d")
        if token == "time":
            return now.strftime("%H:%M")
        if token == "day":
            return _WEEKDAYS[now.weekday()]
        if token == "clipboard":
            return clipboard
        return _random_four_digits(context)

    return _PLACEHOLDER.sub(replace, text)


def on_keystroke(char, index, text, context):
    return None
'''

DEFAULT_PLUGIN_SOURCES["03_natural_essay_rhythm.py"] = '''"""Natural Essay Rhythm - human pauses, paragraph breaths and word bursts.

Synced with the REALISM checkbox (TOGGLE = "realism").

* Cognitive micro-pauses after sentence punctuation and commas.
* Longer breaths after paragraph breaks (two consecutive newlines).
* Common short words are typed in slightly faster bursts (small negative
  extra delay, bounded by the typing engine).
"""

import random
import time

NAME = "Natural Essay Rhythm"
DESCRIPTION = "Human micro-pauses, paragraph breaths and word bursts"
VERSION = "1.0.0"
DEFAULT_ENABLED = True
TOGGLE = "realism"

COMMON_SHORT_WORDS = frozenset(
    {
        "a", "an", "i", "is", "it", "to", "of", "in", "on", "at", "by", "or",
        "be", "do", "so", "if", "as", "we", "he", "my", "no", "up", "us",
        "the", "and", "for", "are", "but", "not", "you", "all", "can", "has",
        "had", "was", "one", "our", "out", "his", "her", "who", "how", "why",
        "its", "may", "new", "now", "see", "way", "use", "two", "man", "day",
        "that", "this", "with", "have", "from", "they", "will", "your", "when",
        "what", "into", "than", "them", "then", "some", "time", "very", "just",
    }
)


def _rng(context):
    rng = context.get("_rhythm_rng")
    if rng is None:
        rng = random.Random(context.get("seed", time.time_ns()))
        context["_rhythm_rng"] = rng
    return rng


def _word_around(text, index):
    start = index
    while start > 0 and (text[start - 1].isalpha() or text[start - 1] == "'"):
        start -= 1
    end = index + 1
    while end < len(text) and (text[end].isalpha() or text[end] == "'"):
        end += 1
    return start, end, text[start:end].lower()


def transform_text(text, context):
    return text


def _pause_after(char, index, text, rng):
    next_char = text[index + 1] if index + 1 < len(text) else ""
    at_boundary = next_char == "" or next_char.isspace()
    prev_char = text[index - 1] if index > 0 else ""

    if char == "\\n":
        if prev_char == "\\n":
            return rng.uniform(0.28, 0.42)      # paragraph breath
        return rng.uniform(0.05, 0.09)          # single line break
    if char in ".!?" and at_boundary:
        base = 0.16 if char == "." else 0.18
        return rng.uniform(base, base + 0.09)   # end of sentence
    if char == ",":
        return rng.uniform(0.055, 0.10)
    if char in ";:":
        return rng.uniform(0.075, 0.12)
    if char == "\\u2014" or char == "\\u2013":   # em / en dash
        return rng.uniform(0.07, 0.11)
    return 0.0


def on_keystroke(char, index, text, context):
    rng = _rng(context)

    if char.isalpha():
        start, end, word = _word_around(text, index)
        if word in COMMON_SHORT_WORDS:
            # A tiny speed-up inside familiar short words creates bursts.
            return rng.uniform(-0.018, -0.010)

    if char in ".!?,\\n;:\\u2014\\u2013":
        return _pause_after(char, index, text, rng)
    return None
'''

NEW_PLUGIN_TEMPLATE = '''"""My custom AutoTyper plugin.

Edit NAME and DESCRIPTION, then return to the plugin list with Save & Reload.
"""

NAME = "My Custom Plugin"
DESCRIPTION = "A short description of what this plugin does"
VERSION = "1.0.0"
DEFAULT_ENABLED = True

# Uncomment one line to sync this plugin with a style checkbox:
# TOGGLE = "code"      # CODE - for typing in code editors
# TOGGLE = "realism"   # REALISM - human-like pauses


def transform_text(text, context):
    """Rewrite the text right before typing starts, then return it."""
    return text


def on_keystroke(char, index, text, context):
    """Return extra pause seconds after typing `char`, or None.

    Negative values are allowed (bounded) for faster bursts.
    `context` includes: clipboard, now, code_mode, realism, wpm.
    """
    return None


def run_action():
    """Optional standalone action used by the Run button."""
    return "My custom plugin ran successfully."
'''


# --------------------------------------------------------------------------- #
# Runtime data structures
# --------------------------------------------------------------------------- #


@dataclass
class PluginRecord:
    filename: str
    path: Path
    name: str = ""
    description: str = ""
    version: str = ""
    toggle: str | None = None
    default_enabled: bool = True
    enabled: bool = True
    module: ModuleType | None = None
    error: str | None = None
    is_default: bool = False

    @property
    def loaded(self) -> bool:
        return self.module is not None and not self.error

    @property
    def has_run_action(self) -> bool:
        return self.loaded and callable(getattr(self.module, "run_action", None))


@dataclass(frozen=True)
class ActivePlugin:
    filename: str
    name: str
    toggle: str | None
    module: Any = field(repr=False)


def validate_plugin_source(source: str, filename: str = "<plugin>") -> None:
    """Compile plugin source without executing it. Raises PluginError."""
    if not isinstance(source, str) or not source.strip():
        raise PluginError("Plugin source is empty.")
    try:
        compile(source, filename, "exec")
    except SyntaxError as exc:
        line = f" (line {exc.lineno})" if exc.lineno else ""
        raise PluginError(f"Syntax error{line}: {exc.msg}") from exc
    except (ValueError, TypeError) as exc:
        raise PluginError(f"Invalid source: {exc}") from exc


def sanitize_plugin_filename(raw: str) -> str:
    """Turn user input into a safe new-plugin filename, or raise PluginError."""
    name = (raw or "").strip().replace(" ", "_")
    name = re.split(r"[\\/]", name)[-1]
    name = re.sub(r'[<>:"|?*\\x00-\\x1f]', "", name)
    if not name:
        raise PluginError("Enter a filename for the new plugin.")
    if name.startswith("."):
        raise PluginError("Filenames cannot start with a dot.")
    if not name.lower().endswith(".py"):
        name += ".py"
    if name.startswith("_"):
        raise PluginError("Filenames cannot start with an underscore (reserved for disabled plugins).")
    stem = name[:-3]
    if not stem or stem in {".", ".."}:
        raise PluginError("Enter a valid filename, for example my_plugin.py.")
    reserved = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
    if stem.lower() in reserved:
        raise PluginError("That filename is reserved by the operating system.")
    return name


def _fallback_name(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"^\\d+[_-]*", "", stem)
    return stem.replace("_", " ").title() or Path(filename).stem


def _error_text(exc: BaseException) -> str:
    if isinstance(exc, SyntaxError):
        line = f"line {exc.lineno}: " if exc.lineno else ""
        return f"{line}{exc.msg}"
    text = str(exc).strip() or exc.__class__.__name__
    return f"{exc.__class__.__name__}: {text}" if not text.startswith(exc.__class__.__name__) else text


# --------------------------------------------------------------------------- #
# Plugin manager (Qt object; all public methods are called on the main thread)
# --------------------------------------------------------------------------- #


class PluginManager(QObject):
    pluginEnabledChanged = Signal(str, bool)
    pluginsReloaded = Signal()
    toggleStateChanged = Signal(str, bool)
    _error = Signal(str, str)

    def __init__(self, plugin_dir: Path, state_file: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.plugin_dir = Path(plugin_dir)
        self.state_file = Path(state_file)
        self.records: list[PluginRecord] = []
        self._state: dict[str, bool] = {}
        self.reload_count = 0

    # -- defaults / persistence -------------------------------------------------

    def ensure_defaults(self) -> list[Path]:
        """Create any missing built-in plugin files. Existing files are kept."""
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        created: list[Path] = []
        for filename, source in DEFAULT_PLUGIN_SOURCES.items():
            target = self.plugin_dir / filename
            if not target.exists():
                try:
                    target.write_text(source, encoding="utf-8", newline="\n")
                    created.append(target)
                except OSError:
                    pass
        return created

    def _load_state(self) -> None:
        self._state = {}
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict):
            for key, value in raw.items():
                if isinstance(key, str) and isinstance(value, bool):
                    self._state[key] = value

    def _save_state(self) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temp = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
            temp.write_text(json.dumps(self._state, indent=2, sort_keys=True), encoding="utf-8")
            temp.replace(self.state_file)
        except OSError:
            pass

    # -- loading ---------------------------------------------------------------

    def scan_filenames(self) -> list[str]:
        if not self.plugin_dir.exists():
            return []
        files = [
            p.name
            for p in self.plugin_dir.iterdir()
            if p.is_file() and p.suffix.lower() == ".py" and not p.name.startswith("_") and p.name != "__init__.py"
        ]
        return sorted(files, key=lambda n: n.lower())

    def _import_module(self, path: Path) -> ModuleType:
        self.reload_count += 1
        safe_stem = re.sub(r"[^0-9a-zA-Z_]", "_", path.stem)
        module_name = f"autotyper_plugin_{safe_stem}_{next(_import_counter)}"
        spec = importlib.util.spec_from_file_location(module_name, str(path))
        if spec is None or spec.loader is None:
            raise PluginError("Could not create an import spec for this file.")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException as exc:  # noqa: BLE001 - plugins are untrusted user code
            sys.modules.pop(module_name, None)
            raise PluginError(_error_text(exc)) from exc
        return module

    def _record_from_module(self, filename: str, path: Path, module: ModuleType) -> PluginRecord:
        toggle = getattr(module, "TOGGLE", None)
        if toggle not in (TOGGLE_CODE, TOGGLE_REALISM):
            toggle = None
        try:
            default_enabled = bool(getattr(module, "DEFAULT_ENABLED", True))
        except Exception:  # noqa: BLE001
            default_enabled = True
        name = str(getattr(module, "NAME", "") or _fallback_name(filename))
        description = str(getattr(module, "DESCRIPTION", "") or "")
        version = str(getattr(module, "VERSION", "") or "")
        enabled = self._state.get(filename, default_enabled)
        return PluginRecord(
            filename=filename,
            path=path,
            name=name,
            description=description,
            version=version,
            toggle=toggle,
            default_enabled=default_enabled,
            enabled=enabled,
            module=module,
            error=None,
            is_default=filename in DEFAULT_PLUGIN_SOURCES,
        )

    def load_all(self) -> None:
        """Ensure defaults exist, re-scan the plugin folder and reload everything."""
        self.ensure_defaults()
        self._load_state()
        records: list[PluginRecord] = []
        old_toggles = self._toggle_snapshot()
        for filename in self.scan_filenames():
            path = self.plugin_dir / filename
            try:
                module = self._import_module(path)
            except PluginError as exc:
                records.append(
                    PluginRecord(
                        filename=filename,
                        path=path,
                        name=_fallback_name(filename),
                        description="Failed to load - select Edit to fix the error",
                        enabled=self._state.get(filename, False),
                        error=str(exc),
                        is_default=filename in DEFAULT_PLUGIN_SOURCES,
                    )
                )
                continue
            records.append(self._record_from_module(filename, path, module))
        self.records = records
        new_toggles = self._toggle_snapshot()
        self.pluginsReloaded.emit()
        for toggle in (TOGGLE_CODE, TOGGLE_REALISM):
            if toggle in new_toggles:
                self.toggleStateChanged.emit(toggle, new_toggles[toggle])
            elif toggle in old_toggles:
                self.toggleStateChanged.emit(toggle, False)

    def _toggle_snapshot(self) -> dict[str, bool]:
        result: dict[str, bool] = {}
        for record in self.records:
            if record.toggle:
                result[record.toggle] = result.get(record.toggle, False) or (record.enabled and record.loaded)
        return result

    # -- queries ---------------------------------------------------------------

    def get(self, filename: str) -> PluginRecord | None:
        for record in self.records:
            if record.filename == filename:
                return record
        return None

    def has_toggle(self, toggle: str) -> bool:
        return any(record.toggle == toggle for record in self.records)

    def toggle_enabled(self, toggle: str) -> bool:
        return any(record.toggle == toggle and record.enabled and record.loaded for record in self.records)

    def snapshot(self) -> list[ActivePlugin]:
        """Freeze the enabled, working plugins for one typing run."""
        active: list[ActivePlugin] = []
        for record in self.records:
            if record.enabled and record.loaded:
                active.append(ActivePlugin(record.filename, record.name, record.toggle, record.module))
        return active

    # -- mutations -------------------------------------------------------------

    def set_enabled(self, filename: str, enabled: bool) -> None:
        record = self.get(filename)
        if record is None:
            return
        enabled = bool(enabled)
        if record.enabled == enabled and self._state.get(filename) == enabled:
            return
        record.enabled = enabled
        self._state[filename] = enabled
        self._save_state()
        self.pluginEnabledChanged.emit(filename, enabled)
        if record.toggle:
            self.toggleStateChanged.emit(record.toggle, self.toggle_enabled(record.toggle))

    def set_toggle_state(self, toggle: str, enabled: bool) -> bool:
        """Enable/disable every plugin bound to *toggle* (CODE or REALISM)."""
        enabled = bool(enabled)
        changed: list[tuple[str, bool]] = []
        for record in self.records:
            if record.toggle == toggle and record.enabled != enabled:
                record.enabled = enabled
                self._state[record.filename] = enabled
                changed.append((record.filename, enabled))
        if changed:
            self._save_state()
            for filename, state in changed:
                self.pluginEnabledChanged.emit(filename, state)
        self.toggleStateChanged.emit(toggle, enabled)
        return enabled

    def read_source(self, filename: str) -> str:
        record = self.get(filename)
        path = record.path if record else self.plugin_dir / filename
        return path.read_text(encoding="utf-8")

    def save_plugin(self, filename: str, source: str) -> PluginRecord:
        """Validate, atomically write and reload all plugins. Raises PluginError."""
        filename = sanitize_plugin_filename(filename)
        validate_plugin_source(source, filename)
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        target = self.plugin_dir / filename
        if target.exists():
            try:
                target.read_text(encoding="utf-8")
            except UnicodeDecodeError as exc:
                raise PluginError("Existing file is not valid UTF-8 text.") from exc
        temp = target.with_suffix(target.suffix + ".tmp")
        try:
            temp.write_text(source, encoding="utf-8", newline="\n")
            temp.replace(target)
        except OSError as exc:
            raise PluginError(f"Could not write {filename}: {exc}") from exc
        self.load_all()
        record = self.get(filename)
        if record is None:
            raise PluginError(f"{filename} was saved but did not appear after reloading.")
        return record

    def reload(self) -> None:
        self.load_all()

    def run_action(self, filename: str) -> tuple[bool, str]:
        """Execute a plugin's standalone run_action() safely."""
        record = self.get(filename)
        if record is None:
            return False, "Plugin not found."
        if not record.loaded:
            return False, f"{record.name} is not loaded: {record.error}"
        action = getattr(record.module, "run_action", None)
        if not callable(action):
            return False, f"{record.name} has no run_action()."
        try:
            result = action()
        except BaseException as exc:  # noqa: BLE001
            return False, f"{record.name} failed: {_error_text(exc)}"
        message = str(result).strip() if result is not None else ""
        return True, message or f"{record.name} ran successfully."


# --------------------------------------------------------------------------- #
# Pipeline used by the typing worker (pure Python, safe against plugin errors)
# --------------------------------------------------------------------------- #


class PluginPipeline:
    """Safe executor for a frozen list of active plugins during one run."""

    def __init__(self, plugins: Iterable[ActivePlugin]):
        self._plugins = list(plugins)
        self.errors: list[str] = []
        self._disabled: set[str] = set()
        self.code_mode = False

    def _call(self, plugin: ActivePlugin, hook: str, *args):
        module = plugin.module
        fn: Callable[..., Any] | None = getattr(module, hook, None)
        if not callable(fn):
            return None
        try:
            return fn(*args)
        except BaseException as exc:  # noqa: BLE001
            self.errors.append(f"{plugin.name}: {hook} failed - {_error_text(exc)}")
            self._disabled.add(plugin.filename)
            return None

    def transform(self, text: str, context: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Run transform_text hooks in filename order; returns final text/context."""
        self.errors.clear()
        self._disabled.clear()
        context.setdefault("plugin_api", PLUGIN_API_VERSION)
        for plugin in self._plugins:
            if plugin.filename in self._disabled:
                continue
            result = self._call(plugin, "transform_text", text, context)
            if result is None:
                continue
            if isinstance(result, str):
                text = result
            else:
                self.errors.append(f"{plugin.name}: transform_text must return a string")
                self._disabled.add(plugin.filename)
        self.code_mode = bool(context.get("code_mode", False))
        return text, context

    def keystroke_delay(self, char: str, index: int, text: str, context: dict[str, Any]) -> float:
        """Sum bounded extra delays returned by on_keystroke hooks."""
        extra = 0.0
        for plugin in self._plugins:
            if plugin.filename in self._disabled:
                continue
            result = self._call(plugin, "on_keystroke", char, index, text, context)
            if result is None:
                continue
            if isinstance(result, bool) or not isinstance(result, (int, float)):
                self.errors.append(f"{plugin.name}: on_keystroke must return a number or None")
                self._disabled.add(plugin.filename)
                continue
            value = float(result)
            if value != value or value in (float("inf"), float("-inf")):
                self.errors.append(f"{plugin.name}: on_keystroke returned a non-finite value")
                self._disabled.add(plugin.filename)
                continue
            extra += max(-0.035, min(1.0, value))
        return extra

    def drain_errors(self) -> list[str]:
        errors, self.errors = self.errors, []
        return errors
