"""Smart IDE Code Typer - indentation and bracket aware code typing.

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
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\t", "    ")
    return text


def on_keystroke(char, index, text, context):
    """Small settle pauses after newlines and structural punctuation."""
    if not context.get("code_mode"):
        return None
    if char == "\n":
        return _NEWLINE_PAUSE
    if char in _CODE_PUNCTUATION:
        return _CODE_PUNCT_PAUSE
    return None
