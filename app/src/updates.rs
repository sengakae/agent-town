//! Looks for a newer release and installs it if the user agrees. tauri.conf.json holds the address to look at, and
//! the public half of the key that every update has to be signed with.

use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

use tauri::async_runtime::block_on;
use tauri::{AppHandle, Manager};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_updater::{Result, UpdaterExt};

use crate::{bring_forward, stop_server, Town, WINDOW};

const DAY: Duration = Duration::from_secs(24 * 60 * 60);
const MINUTE: Duration = Duration::from_secs(60);

static LOOKING: AtomicBool = AtomicBool::new(false); // one check or question at a time

/// Looks at the start and then once a day, but only while the window is open and no request is running.
pub fn watch(app: &AppHandle) {
    let app = app.clone();
    thread::spawn(move || {
        let mut last = None::<Instant>;
        loop {
            let window_open = app
                .get_webview_window(WINDOW)
                .is_some_and(|window| window.is_visible().unwrap_or(false));
            if window_open && !working(&app) && last.is_none_or(|time| time.elapsed() > DAY) {
                last = Some(Instant::now());
                look(&app, false);
            }
            thread::sleep(MINUTE);
        }
    });
}

/// For the menu: also says so when there is nothing new, or when looking failed.
pub fn check_now(app: &AppHandle) {
    let app = app.clone();
    bring_forward(&app);
    thread::spawn(move || look(&app, true));
}

fn look(app: &AppHandle, asked: bool) {
    if LOOKING.swap(true, Ordering::Relaxed) {
        return; // its question is on screen, or it is downloading
    }
    if let Err(error) = offer(app, asked) {
        eprintln!("update check failed: {error}");
        if asked {
            say(app, &format!("Agent town could not check for updates.\n\n{error}"));
        }
    }
    LOOKING.store(false, Ordering::Relaxed);
}

fn offer(app: &AppHandle, asked: bool) -> Result<()> {
    let quitting = app.clone();
    let updater = app
        .updater_builder()
        .on_before_exit(move || {
            stop_server(&quitting); // on Windows the installer ends the app without its usual goodbye
            quitting.cleanup_before_exit();
        })
        .build()?;
    let Some(update) = block_on(updater.check())? else {
        if asked {
            let version = &app.package_info().version;
            say(app, &format!("You have the latest version, {version}."));
        }
        return Ok(());
    };
    let agreed = question(
        app,
        "The app closes for a moment and opens again. Your chats and files stay. \
         If a request is running, the update waits until it is done.",
    )
    .title(format!("Agent town {} is ready", update.version))
    .buttons(MessageDialogButtons::OkCancelCustom("Update".into(), "Later".into()))
    .blocking_show();
    if !agreed {
        return Ok(());
    }

    set_title(app, "Agent town (downloading the update)");
    let installed = block_on(update.download(|_, _| {}, || {})).and_then(|file| {
        set_title(app, "Agent town (updating when the request is done)");
        while working(app) {
            thread::sleep(Duration::from_secs(1));
        }
        update.install(file) // on Windows this ends the app, and the installer opens it again
    });
    set_title(app, "Agent town");
    match installed {
        Ok(()) => app.restart(),
        Err(error) => say(app, &format!("The update was not installed.\n\n{error}")),
    }
    Ok(())
}

fn working(app: &AppHandle) -> bool {
    app.state::<Town>().working.load(Ordering::Relaxed)
}

fn set_title(app: &AppHandle, title: &str) {
    if let Some(window) = app.get_webview_window(WINDOW) {
        let _ = window.set_title(title); // only a hint
    }
}

fn say(app: &AppHandle, text: &str) {
    question(app, text).title("Agent town").blocking_show();
}

fn question(app: &AppHandle, text: &str) -> tauri_plugin_dialog::MessageDialogBuilder<tauri::Wry> {
    let dialog = app.dialog().message(text).kind(MessageDialogKind::Info);
    match app.get_webview_window(WINDOW) {
        Some(window) => dialog.parent(&window),
        None => dialog,
    }
}
