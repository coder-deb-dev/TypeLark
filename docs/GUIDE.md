# Using TypeLark

## While it types

The notch shows how far it is, how long the rest takes, and two buttons.

| To do this | Use |
|---|---|
| Stop before the next letter | `Esc`, the start key, or a click on the text in the notch |
| Pause and continue | The **Pause** button or `F9` |
| Type the rest as fast as possible | The **Finish now** button |

- **Pause** keeps its place, even in the middle of a long wait. After you continue, TypeLark still checks that the right window is in front.
- **Finish now** types at 600 words per minute, the fastest TypeLark goes, with no more mistakes or natural pauses. Plugins can't slow it down either. In code editor mode it keeps the short waits after each new line, because editors need them. It also ends a pause.
- **Time left** counts typing time only. It stands still while TypeLark is paused.

You can change `Esc` and `F9` under Settings > Shortcuts. They are only taken while TypeLark is typing.
## Typing your clipboard

Copy some text, click where it should go, and press `Shift+F8`. The notch counts down for 2 seconds, then types. Press `Esc` during the countdown to cancel.

- It always uses your normal settings, "Everywhere else", even in an app that has its own. If you switched on a plugin there, it can change this text too.
- It types into the window you were in when you pressed the shortcut. If you go to another window, it pauses until you come back.
- The text is typed exactly as you copied it. `{{date}}` and the other placeholders are not replaced.
- An empty clipboard, or one that holds a picture or files, is skipped.
- Above 5,000 characters TypeLark asks first. Click **Type it**, or press the shortcut again after a second. Without an answer it gives up after 15 seconds.
- What you copied stays in memory and is never saved or logged.

Change the shortcut, switch it off, or set the countdown from 0 to 5 seconds under Settings > Shortcuts. If one of your own shortcuts was already `Shift+F8`, yours is kept and this one starts switched off.