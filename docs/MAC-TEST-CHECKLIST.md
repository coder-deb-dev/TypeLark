# Testing TypeLark on a Mac

Thank you for helping! TypeLark has been compiled and unit-tested on a Mac by GitHub, but nobody has used it on one yet. This takes about 15 minutes. You don't need to know any programming.

Copy this list into your reply and write **OK** or what you saw after each step. A screenshot of anything odd helps a lot.

**About your Mac**

- Model (Apple menu > About This Mac):
- macOS version:
- Keyboard language:
- More than one screen? A camera notch?

## 1. Install

1. Open `TypeLark-macOS.dmg` and drag TypeLark into Applications.
2. Open it from Applications, not from the dmg window.
3. If macOS says it can't check the app, open System Settings > Privacy & Security, scroll down and press **Open Anyway**. Only do this if you got the file directly from the person who asked you to test it.

- [ ] A small dark notch appears at the top centre, below the menu bar:
- [ ] A TypeLark icon appears in the menu bar:
- [ ] The welcome window opens:

## 2. Permission to type

1. In the welcome window, press **Open Mac settings**.
2. Turn on the TypeLark switch under Privacy & Security > Accessibility.

- [ ] The right settings page opened by itself:
- [ ] The box in the welcome window disappeared within a few seconds:
- [ ] If the box stayed, what message did the notch show?

## 3. Practice box

1. In the welcome window, press the practice button, then click inside the practice box and wait.

- [ ] It types a sentence and the notch says "Done":

## 4. Typing into TextEdit

1. Open TextEdit and make a new document.
2. Click the notch, paste the text below, and press the start shortcut, F8. On most Macs that means holding **Fn** and pressing F8.
3. Click inside the TextEdit document before the countdown ends.

```
Hello there. This is line one.

Café costs €5 — "fun" 😀 done.
```

- [ ] F8 alone worked, or Fn+F8 was needed:
- [ ] The text is exactly right, including é, €, the dash, the emoji and the empty line:
- [ ] TextEdit may turn straight quotes into curly ones by itself. Did anything else change?

## 5. Stopping

1. Start typing a long text into TextEdit again.
2. Press **Esc** in the middle.

- [ ] It stops at once and the notch says "Stopped":
- [ ] After that, Esc works normally in other apps:

## 6. Switching windows

1. Start typing a long text into TextEdit.
2. Click another app, such as Finder, in the middle. Wait five seconds.
3. Click back into the TextEdit document.

- [ ] Nothing was typed into the other app:
- [ ] The notch said it was paused:
- [ ] It carried on where it left off, with nothing missing:

## 7. Never typing into itself

1. Open TypeLark's Settings from the menu bar icon and keep that window in front.
2. Press the start shortcut and don't click anywhere else for 20 seconds.

- [ ] Nothing was typed, and the notch said "Stopped. Click into an app after pressing Start":

## 8. Taking the permission away

1. Start typing a long text into TextEdit.
2. While it types, turn the TypeLark switch off under Accessibility.

- [ ] It stopped typing, and the notch said that it needs the permission:

## 9. An app with its own settings

1. Open TextEdit, then TypeLark's Settings > Typing > **+ Add app**, and choose textedit.
2. Give it a very different speed, then type into TextEdit.

- [ ] TextEdit was in the list:
- [ ] The new speed was used there, and the normal one in other apps:

## 10. Pause and Finish now

1. Start typing a long text into TextEdit at a slow speed.
2. Press **F9** (or Fn+F9), wait five seconds, and press it again.
3. Click **Pause** in the notch, then **Resume**.
4. Click **Finish now**.

- [ ] The notch showed the time left, and it made sense:
- [ ] F9 paused and continued:
- [ ] The buttons worked, and typing continued in TextEdit without clicking it again:
- [ ] Finish now typed the rest quickly, with nothing missing:

## 11. Typing the clipboard

1. Copy a sentence, click into TextEdit, and press **Shift+F8** (or Fn+Shift+F8).
2. Do it again, and press **Esc** during the countdown.
3. Do it again, and click Finder during the countdown. Wait five seconds, then go back to TextEdit.
4. Copy a very long text (more than 5,000 characters) and press the shortcut. Click **Cancel**, then try again with **Type it**.

- [ ] The sentence was typed after a countdown:
- [ ] Esc cancelled it and nothing was typed:
- [ ] Nothing was typed into Finder, and it continued in TextEdit:
- [ ] The long text was only typed after **Type it**:

## 12. Snippets

1. Open Settings > Snippets, press **+ New snippet**, and fill in a name and a text.
2. Give it the shortcut Control+Option+1, click into TextEdit, and press it.
3. Add a second snippet and try to give it the same shortcut.

- [ ] The snippet was typed after a countdown:
- [ ] The second one was refused with a clear message:
- [ ] After quitting and opening TypeLark again, both snippets are still there:

## 13. Extra, if you have time

- [ ] In Terminal, with Terminal > Secure Keyboard Entry turned on: does typing work? Do the shortcuts?
- [ ] With an app in full screen: can you see the notch?
- [ ] Do the animations look smooth: the notch opening, the sidebar highlight in Settings, buttons when pressed? Is anything jumpy or blurry?
- [ ] After quitting from the menu bar icon and opening it again: are your settings still there?
- [ ] With "Virtual machine mode" on and a keyboard that isn't US English: which characters come out wrong? (Some are expected to.)

When you're done, quit TypeLark from its menu bar icon, drag it from Applications to the Bin, and turn off or remove its entry under Accessibility.
