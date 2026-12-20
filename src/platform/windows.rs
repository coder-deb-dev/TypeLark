use super::Front;
use notchtype::config::app_key;
use notchtype::plan::Key;
use notchtype::typer::Keyboard;
use raw_window_handle::{HasWindowHandle, RawWindowHandle};
use std::ptr::{null, null_mut};
use windows_sys::Win32::Foundation::{CloseHandle, ERROR_ACCESS_DENIED, GetLastError, HANDLE, HWND, LPARAM, RECT};
use windows_sys::Win32::Graphics::Dwm::{DWMWA_BORDER_COLOR, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND, DwmSetWindowAttribute};
use windows_sys::Win32::Security::{GetTokenInformation, TOKEN_ELEVATION, TOKEN_QUERY, TokenElevation};
use windows_sys::Win32::System::Threading::{
    GetCurrentProcess, OpenProcess, OpenProcessToken, PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::Input::{RAWINPUTDEVICE, RIDEV_REMOVE, RegisterRawInputDevices};
use windows_sys::Win32::UI::WindowsAndMessaging::*;

/// The notch sits this far above the screen edge, so that Windows 11 rounds
/// only the bottom corners that remain visible.
pub const TOP_INSET: f32 = 8.0;
pub const SEE_THROUGH: bool = false;

fn process_of(window: HWND) -> u32 {
    let mut pid = 0;
    unsafe { GetWindowThreadProcessId(window, &mut pid) };
    pid
}

fn is_elevated(process: HANDLE) -> Option<bool> {
    let mut token = null_mut();
    unsafe {
        if OpenProcessToken(process, TOKEN_QUERY, &mut token) == 0 {
            return (GetLastError() == ERROR_ACCESS_DENIED).then_some(true);
        }
        let mut info = TOKEN_ELEVATION { TokenIsElevated: 0 };
        let mut size = 0;
        let ok = GetTokenInformation(token, TokenElevation, (&raw mut info).cast(), size_of::<TOKEN_ELEVATION>() as u32, &mut size);
        CloseHandle(token);
        (ok != 0).then_some(info.TokenIsElevated != 0)
    }
}

/// The program's name, and whether it runs as administrator.
fn describe(pid: u32) -> Option<(String, bool)> {
    unsafe {
        let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if process.is_null() {
            return None;
        }
        let mut path = [0u16; 1024];
        let mut len = path.len() as u32;
        let ok = QueryFullProcessImageNameW(process, 0, path.as_mut_ptr(), &mut len);
        let elevated = is_elevated(process).unwrap_or(false);
        CloseHandle(process);
        (ok != 0).then(|| (app_key(&String::from_utf16_lossy(&path[..len as usize])), elevated))
    }
}

pub fn front() -> Option<Front> {
    let window = unsafe { GetForegroundWindow() };
    if window.is_null() {
        return None;
    }
    let pid = process_of(window);
    let (app, elevated) = describe(pid).unwrap_or_default();
    let blocked = elevated && is_elevated(unsafe { GetCurrentProcess() }) == Some(false);
    Some(Front { id: window as isize, app, blocked, own: pid == std::process::id() })
}

/// Names of the programs that have a normal window open.
pub fn open_apps() -> Vec<String> {
    unsafe extern "system" fn visit(window: HWND, list: LPARAM) -> windows_sys::core::BOOL {
        unsafe {
            let tool = GetWindowLongPtrW(window, GWL_EXSTYLE) as u32 & WS_EX_TOOLWINDOW != 0;
            if IsWindowVisible(window) != 0 && !tool && GetWindowTextLengthW(window) > 0 {
                (*(list as *mut Vec<u32>)).push(process_of(window));
            }
        }
        1
    }
    let mut pids: Vec<u32> = Vec::new();
    unsafe { EnumWindows(Some(visit), &raw mut pids as LPARAM) };
    pids.retain(|p| *p != std::process::id());
    pids.sort_unstable();
    pids.dedup();
    let hidden = ["applicationframehost", "textinputhost", "systemsettings", ""];
    let mut names: Vec<String> = pids.into_iter().filter_map(describe).map(|d| d.0).filter(|n| !hidden.contains(&n.as_str())).collect();
    names.sort();
    names.dedup();
    names
}

pub fn window_id(window: &slint::Window) -> Option<isize> {
    match window.window_handle().window_handle().ok()?.as_raw() {
        RawWindowHandle::Win32(h) => Some(h.hwnd.get()),
        _ => None,
    }
}

/// Keeps the notch out of the taskbar and Alt+Tab, and rounds its corners.
pub fn style_notch(id: isize) {
    let window = id as HWND;
    unsafe {
        let style = GetWindowLongPtrW(window, GWL_EXSTYLE) as u32;
        SetWindowLongPtrW(window, GWL_EXSTYLE, ((style | WS_EX_TOOLWINDOW) & !WS_EX_APPWINDOW) as isize);
        let round = DWMWCP_ROUND;
        DwmSetWindowAttribute(window, DWMWA_WINDOW_CORNER_PREFERENCE as u32, (&raw const round).cast(), 4);
        let no_border = 0xFFFF_FFFEu32;
        DwmSetWindowAttribute(window, DWMWA_BORDER_COLOR as u32, (&raw const no_border).cast(), 4);
    }
}

/// While passive, the notch never takes the keyboard away from another app,
/// not even when it is clicked.
pub fn set_passive(id: isize, passive: bool) {
    let window = id as HWND;
    unsafe {
        let style = GetWindowLongPtrW(window, GWL_EXSTYLE) as u32;
        let style = if passive { style | WS_EX_NOACTIVATE } else { style & !WS_EX_NOACTIVATE };
        SetWindowLongPtrW(window, GWL_EXSTYLE, style as isize);
    }
}

pub fn focus(id: isize) {
    unsafe { SetForegroundWindow(id as HWND) };
}

/// The window library asks Windows for every raw mouse movement. NotchType has
/// no use for them, and they cost processor time whenever the mouse moves.
pub fn ignore_raw_input() {
    let device = |usage| RAWINPUTDEVICE { usUsagePage: 1, usUsage: usage, dwFlags: RIDEV_REMOVE, hwndTarget: null_mut() };
    let (mouse, keyboard) = (device(2), device(6));
    let list = [mouse, keyboard];
    unsafe { RegisterRawInputDevices(list.as_ptr(), 2, size_of::<RAWINPUTDEVICE>() as u32) };
}

/// Left edge, top edge and width of the usable part of the main screen, in pixels.
pub fn screen(_scale: f32) -> (f32, f32, f32) {
    let mut r = RECT { left: 0, top: 0, right: 1280, bottom: 720 };
    unsafe { SystemParametersInfoW(SPI_GETWORKAREA, 0, (&raw mut r).cast(), 0) };
    (r.left as f32, r.top as f32, (r.right - r.left) as f32)
}

/// Moves and resizes in one step, which avoids flicker while animating.
pub fn place(_window: &slint::Window, id: isize, x: f32, y: f32, w: f32, h: f32) {
    unsafe { SetWindowPos(id as HWND, null_mut(), x as i32, y as i32, w as i32, h as i32, SWP_NOZORDER | SWP_NOACTIVATE) };
}

/// Called when the app is already running: brings that copy to the front.
pub fn show_running_copy() {
    let title: Vec<u16> = "NotchType\0".encode_utf16().collect();
    unsafe {
        let window = FindWindowW(null(), title.as_ptr());
        if !window.is_null() {
            ShowWindow(window, SW_SHOWNA);
            SetForegroundWindow(window);
        }
    }
}

pub fn can_type() -> bool {
    true
}

/// Returns false if the settings page could not be opened.
pub fn ask_permission() -> bool {
    true
}

// Messages for things that only go wrong on a Mac.
pub fn location_problem() -> Option<&'static str> {
    None
}
pub fn why_paused(_target: isize) -> Option<&'static str> {
    None
}
pub fn typing_note(_text: &str, _vm_keys: bool) -> Option<String> {
    None
}

/// Returns false if the folder could not be opened.
pub fn open_folder(path: &std::path::Path) -> bool {
    std::process::Command::new("explorer").arg(path).spawn().is_ok()
}

fn event(vk: u16, scan: u16, flags: u32) -> INPUT {
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 { ki: KEYBDINPUT { wVk: vk, wScan: scan, dwFlags: flags, time: 0, dwExtraInfo: 0 } },
    }
}

pub struct SystemKeyboard {
    target: isize,
    layout: HKL,
    /// Send hardware key codes, the only thing virtual machine windows understand.
    hardware: bool,
}

impl SystemKeyboard {
    pub fn new(target: isize, hardware: bool) -> Self {
        let layout = unsafe { GetKeyboardLayout(GetWindowThreadProcessId(target as HWND, null_mut())) };
        Self { target, layout, hardware }
    }

    fn scan(&self, vk: u16) -> u16 {
        unsafe { MapVirtualKeyExW(vk as u32, MAPVK_VK_TO_VSC, self.layout) as u16 }
    }

    /// A real key going down or up, including its hardware code.
    fn key(&self, vk: u16, up: bool) -> INPUT {
        let extended = if vk == VK_HOME { KEYEVENTF_EXTENDEDKEY } else { 0 };
        event(vk, self.scan(vk), extended | if up { KEYEVENTF_KEYUP } else { 0 })
    }

    fn unicode(c: char) -> Vec<INPUT> {
        let mut units = [0u16; 2];
        let units = c.encode_utf16(&mut units);
        let down = units.iter().map(|u| event(0, *u, KEYEVENTF_UNICODE));
        let up = units.iter().map(|u| event(0, *u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP));
        down.chain(up).collect()
    }

    /// The keys a person would press for `c`, or None if the layout has no such key.
    fn hardware(&self, c: char) -> Option<Vec<INPUT>> {
        let unit = u16::try_from(c as u32).ok()?;
        let found = unsafe { VkKeyScanExW(unit, self.layout) };
        if found == -1 {
            return None;
        }
        let vk = found as u16 & 0xff;
        let dead = unsafe { MapVirtualKeyExW(vk as u32, MAPVK_VK_TO_CHAR, self.layout) } & 0x8000_0000 != 0;
        if dead {
            return None;
        }
        let mut shift = found & 0x100 != 0;
        if c.is_alphabetic() && unsafe { GetKeyState(VK_CAPITAL as i32) } & 1 != 0 {
            shift = !shift;
        }
        let mods = [(shift, VK_SHIFT), (found & 0x200 != 0, VK_CONTROL), (found & 0x400 != 0, VK_MENU)];
        let mut list: Vec<INPUT> = mods.iter().filter(|m| m.0).map(|m| self.key(m.1, false)).collect();
        list.extend([self.key(vk, false), self.key(vk, true)]);
        list.extend(mods.iter().rev().filter(|m| m.0).map(|m| self.key(m.1, true)));
        Some(list)
    }
}

impl Keyboard for SystemKeyboard {
    fn press(&mut self, key: Key) -> Result<(), String> {
        let tap = |vk| [self.key(vk, false), self.key(vk, true)];
        let list: Vec<INPUT> = match key {
            Key::Enter => tap(VK_RETURN).into(),
            Key::Backspace => tap(VK_BACK).into(),
            Key::Char(c) if self.hardware => self.hardware(c).unwrap_or_else(|| Self::unicode(c)),
            Key::Char(c) => Self::unicode(c),
            // Typing a space first means there is always something to select,
            // so Backspace can never eat the line break itself.
            Key::ClearIndent => tap(VK_SPACE)
                .into_iter()
                .chain([self.key(VK_SHIFT, false)])
                .chain(tap(VK_HOME))
                .chain([self.key(VK_SHIFT, true)])
                .chain(tap(VK_BACK))
                .collect(),
        };
        let sent = unsafe { SendInput(list.len() as u32, list.as_ptr(), size_of::<INPUT>() as i32) };
        if sent as usize == list.len() {
            Ok(())
        } else {
            Err("Windows blocked the typing. Another program may be locking the keyboard.".into())
        }
    }

    fn ready(&mut self) -> bool {
        let held = [VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN, VK_RWIN].iter().any(|k| unsafe { GetAsyncKeyState(*k as i32) } < 0);
        !held && unsafe { GetForegroundWindow() } as isize == self.target
    }
}
