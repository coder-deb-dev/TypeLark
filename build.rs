fn main() {
    slint_build::compile("ui/app.slint").expect("the interface files should compile");

    // Gives the Windows program its icon. Needs Microsoft's resource compiler,
    // so builds made with the GNU toolchain simply go without.
    let target = |name: &str| std::env::var(name).unwrap_or_default();
    if target("CARGO_CFG_TARGET_OS") == "windows" && target("CARGO_CFG_TARGET_ENV") == "msvc" {
        winresource::WindowsResource::new().set_icon("NotchType.ico").compile().expect("the icon should compile");
    }
}
