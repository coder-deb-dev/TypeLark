# Writing a plugin

A plugin is one text file ending in `.rhai`, written in [Rhai](https://rhai.rs/book/), a small scripting language that looks a bit like JavaScript. Put it in the plugin folder (Settings > Plugins > Open plugin folder), press **Check again**, then **Allow**. After that, switch it on for each app on the Typing page.

```js
// name: Shout
// description: Makes everything upper case

// Runs once, before typing starts. Return the new text.
fn change_text(text) {
    text.to_upper()
}

// Runs for every character. Return extra milliseconds to wait after it.
fn pause_after(ch) {
    if ch == "!" { 300 } else { 0 }
}
```

You can leave out either function.

## What a plugin can't do

Plugins run in a closed interpreter. It has no functions for files, the internet, the clipboard, other programs or the keyboard, so a plugin can't use them. A plugin does see the text you are about to type, including anything that `{{clipboard}}` put there, but it has no way to send it anywhere.

Scripts that run too long or use too much memory are stopped, and your original text is typed instead. Extra pauses are limited to 2 seconds per character.

NotchType remembers the exact file you allowed. If the file changes, the plugin is switched off until you allow it again.

## Coming from version 1

Python plugins from the original NotchType don't work here, because Python code can do anything on your computer. The three built-in ones became normal features: code editor mode, `{{placeholders}}` and natural rhythm.
