// name: Tidy spaces
// description: Turns repeated spaces into one

fn change_text(text) {
    while text.contains("  ") {
        text.replace("  ", " ");
    }
    text
}
