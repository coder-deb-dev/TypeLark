// name: Slow numbers
// description: Waits a little longer after each digit

// Return the extra milliseconds to wait after this character.
fn pause_after(ch) {
    if "0123456789".contains(ch) { 120 } else { 0 }
}
