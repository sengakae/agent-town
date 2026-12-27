//! The desktop app for MomenTown. It starts the packaged server, shows its page, says when something needs you,
//! and stops the server on exit.
#![windows_subsystem = "windows"] // no console window behind the app

mod notifications;
mod updates;

use std::error::Error;
use std::fs::{self, File};
use std::io::{BufRead, BufReader};
#[cfg(windows)]
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use std::{env, thread};

use tauri::image::Image;
use tauri::menu::{Menu, MenuItem};
#[cfg(windows)]
use tauri::menu::{AboutMetadata, PredefinedMenuItem, Submenu};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::window::Color;
use tauri::{
    include_image, AppHandle, Manager, RunEvent, Theme, Url, WebviewUrl, WebviewWindowBuilder, Window, WindowEvent,
};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};

const WINDOW: &str = "main";
const TRAY: &str = "town";
const OPEN: &str = "open";
const QUIT: &str = "quit";
const UPDATE: &str = "update";
const SETTINGS: &str = "settings";
const SETTINGS_FILE: &str = "settings.json"; // read by data_folders in town.py
const TRAY_ICON: Image<'_> = include_image!("icons/tray.png");
const TRAY_ICON_WAITING: Image<'_> = include_image!("icons/tray-waiting.png");
// Where each system serves pages/index.html.
#[cfg(windows)]
const OWN_PAGE: &str = "http://tauri.localhost/index.html";
#[cfg(target_os = "macos")]
const OWN_PAGE: &str = "tauri://localhost/index.html";
const SERVER_HOST: &str = "127.0.0.1";
const DUSK: Color = Color(0x22, 0x30, 0x4a, 0xff);
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const STOP_LIMIT: Duration = Duration::from_secs(8); // the server itself needs up to about 4

#[derive(Default)]
struct Town {
    server: Mutex<Option<Child>>, // None once it has stopped
    working: AtomicBool,          // a request is being answered
    asking: AtomicBool,           // the question before quitting is open
}

fn main() {
    tauri::Builder::default()
        // Must come first: a second copy hands over to the open window and ends here.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| bring_forward(app)))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(Town::default())
        .on_menu_event(|app, event| match event.id().as_ref() {
            OPEN => bring_forward(app),
            QUIT => quit_or_ask(app),
            UPDATE => updates::check_now(app),
            SETTINGS => choose_project_folder(app),
            _ => {} // the Mac menu bar's own items, such as Copy
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if hide_instead_of_closing(window) {
                    api.prevent_close();
                }
            }
        })
        .setup(|app| {
            add_menu(app.handle())?;
            open_window(app.handle())?;
            add_tray(app.handle())?;
            #[cfg(target_os = "macos")]
            notifications::prepare(app.handle());
            let handle = app.handle().clone();
            thread::spawn(move || run_server(&handle));
            updates::watch(app.handle());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("MomenTown could not open its window")
        .run(|app, event| match event {
            RunEvent::Exit => stop_server(app),
            #[cfg(target_os = "macos")]
            RunEvent::Reopen { .. } => bring_forward(app), // a click on the Dock icon
            _ => {}
        });
}

fn open_window(app: &AppHandle) -> tauri::Result<()> {
    WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("MomenTown")
        .inner_size(1440.0, 860.0)
        .min_inner_size(480.0, 480.0)
        .theme(Some(Theme::Dark))
        .background_color(DUSK)
        .on_navigation(|url| url.as_str().starts_with(OWN_PAGE) || url.host_str() == Some(SERVER_HOST))
        .build()?;
    Ok(())
}

fn add_tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, OPEN, "Open MomenTown", true, None::<&str>)?;
    let update = MenuItem::with_id(app, UPDATE, "Check for updates", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, QUIT, "Quit", true, None::<&str>)?;
    TrayIconBuilder::with_id(TRAY)
        .icon(TRAY_ICON)
        .tooltip("MomenTown")
        .menu(&Menu::with_items(app, &[&open, &update, &quit])?)
        .show_menu_on_left_click(false)
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                bring_forward(tray.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

/// The menu at the top of the window: settings, a check for a newer version, and the version.
#[cfg(windows)]
fn add_menu(app: &AppHandle) -> tauri::Result<()> {
    let version = AboutMetadata {
        name: Some("MomenTown".into()),
        version: Some(app.package_info().version.to_string()),
        ..Default::default()
    };
    let settings = MenuItem::with_id(app, SETTINGS, "Settings...", true, None::<&str>)?;
    let update = MenuItem::with_id(app, UPDATE, "Check for updates", true, None::<&str>)?;
    let about = PredefinedMenuItem::about(app, Some("About MomenTown"), Some(version))?;
    let options = Submenu::with_items(app, "Options", true, &[&settings, &update, &about])?;
    app.set_menu(Menu::with_items(app, &[&options])?)?;
    Ok(())
}

/// The Mac menu bar already has an About with the version. Its Quit, also behind Cmd+Q, ends the app at once; this
/// one asks first.
#[cfg(target_os = "macos")]
fn add_menu(app: &AppHandle) -> tauri::Result<()> {
    let menu = Menu::default(app)?;
    if let Some(town) = menu.items()?.first().and_then(|item| item.as_submenu().cloned()) {
        town.remove_at(town.items()?.len() - 1)?; // Quit is the last one
        town.append(&MenuItem::with_id(app, QUIT, "Quit MomenTown", true, Some("Cmd+Q"))?)?;
        town.insert(&MenuItem::with_id(app, UPDATE, "Check for updates", true, None::<&str>)?, 0)?; // above About
        town.insert(&MenuItem::with_id(app, SETTINGS, "Settings...", true, Some("Cmd+,"))?, 2)?; // below About
    }
    app.set_menu(menu)?;
    Ok(())
}

/// Agents keep working behind a closed window. With no server there is nothing to keep, so then it really closes.
fn hide_instead_of_closing(window: &Window) -> bool {
    window.state::<Town>().server.lock().unwrap().is_some() && window.hide().is_ok()
}

fn quit_or_ask(app: &AppHandle) {
    if !app.state::<Town>().working.load(Ordering::Relaxed) {
        return app.exit(0);
    }
    if app.state::<Town>().asking.swap(true, Ordering::Relaxed) {
        return; // it is already on screen, and keeps the focus
    }
    bring_forward(app);
    let mut question = app
        .dialog()
        .message(
            "The agents are still working on your last message. Quitting stops them. \
             File changes and commands that have already finished will stay.",
        )
        .title("Quit MomenTown?")
        .buttons(MessageDialogButtons::OkCancelCustom(
            "Quit".into(),
            "Keep working".into(),
        ));
    if let Some(window) = app.get_webview_window(WINDOW) {
        question = question.parent(&window);
    }
    let app = app.clone();
    question.show(move |quit| {
        app.state::<Town>().asking.store(false, Ordering::Relaxed);
        if quit {
            app.exit(0);
        }
    });
}

/// Marks the tray icon while approvals wait, and says so if the user is not already looking.
fn show_waiting(app: &AppHandle, waiting: u32, before: u32) {
    let (icon, text) = match waiting {
        0 => (TRAY_ICON, "MomenTown".to_string()),
        1 => (TRAY_ICON_WAITING, "1 thing needs you".to_string()),
        _ => (TRAY_ICON_WAITING, format!("{waiting} things need you")),
    };
    if let Some(tray) = app.tray_by_id(TRAY) {
        let _ = tray.set_icon(Some(icon)); // a stale icon is not worth stopping for
        let _ = tray.set_tooltip(Some(&text));
    }
    if waiting > before {
        notify(app, &text, "An agent is waiting for your answer.");
    }
}

fn notify(app: &AppHandle, title: &str, text: &str) {
    let looking = app
        .get_webview_window(WINDOW)
        .is_some_and(|window| window.is_focused().unwrap_or(false));
    if !looking {
        notifications::send(app, title, text);
    }
}

fn bring_forward(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(WINDOW) {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn show(app: &AppHandle, url: Url) {
    if let Some(window) = app.get_webview_window(WINDOW) {
        let _ = window.navigate(url); // fails only when the window is already closing
    }
}

/// Runs until the server ends, showing its page once it is ready and the reason if it stops.
fn run_server(app: &AppHandle) {
    let problem = match start_server(app) {
        Ok((output, log)) => {
            follow(app, output);
            let town = app.state::<Town>();
            if town.server.lock().unwrap().take().is_none() {
                return; // the user is quitting
            }
            town.working.store(false, Ordering::Relaxed);
            let details = String::from_utf8_lossy(&fs::read(&log).unwrap_or_default()).into_owned();
            let reason = details
                .lines()
                .rfind(|line| !line.trim().is_empty())
                .unwrap_or("Its server stopped without giving a reason.");
            format!("{reason}\n\nDetails are in {}", log.display())
        }
        Err(error) => error.to_string(),
    };
    show(app, problem_page(&problem));
    show_waiting(app, 0, 0);
    notify(app, "MomenTown has stopped", "Open its window to see why.");
}

/// Acts on what the server reports, until it ends. TownServer in server.py lists the lines.
fn follow(app: &AppHandle, output: ChildStdout) {
    let mut waiting = 0;
    for line in BufReader::new(output).lines().map_while(Result::ok) {
        match line.split_once(' ') {
            Some(("ready", address)) => {
                if let Ok(address) = Url::parse(address) {
                    show(app, address);
                }
            }
            Some(("working", value)) => app.state::<Town>().working.store(value != "0", Ordering::Relaxed),
            Some(("waiting", count)) => {
                let now = count.parse().unwrap_or(0);
                show_waiting(app, now, waiting);
                waiting = now;
            }
            _ => {}
        }
    }
}

fn problem_page(problem: &str) -> Url {
    let text = format!("MomenTown is not running. Close this window and open it again.\n\n{problem}");
    let mut page = Url::parse(OWN_PAGE).expect("OWN_PAGE is a valid address");
    // Addresses drop line breaks and leave a % alone, so both are written as codes.
    page.set_fragment(Some(&text.replace('%', "%25").replace('\n', "%0A")));
    page
}

/// Where the server keeps chats and settings: the same folder as in town.py.
fn data_folder(app: &AppHandle) -> Result<PathBuf, Box<dyn Error>> {
    #[cfg(windows)]
    let local = PathBuf::from(env::var("LOCALAPPDATA")?);
    #[cfg(target_os = "macos")]
    let local = app.path().local_data_dir()?;
    #[cfg(windows)]
    let _ = app;
    let old = local.join("Agent town data"); // its name until 0.5.0
    let folder = if old.exists() { old } else { local.join("MomenTown data") };
    fs::create_dir_all(&folder)?;
    Ok(folder)
}

/// Settings: the folder the agents work in. The server reads it as it starts, so it takes effect after a restart.
fn choose_project_folder(app: &AppHandle) {
    let mut picker = app.dialog().file().set_title("Choose the project folder");
    if let Some(window) = app.get_webview_window(WINDOW) {
        picker = picker.set_parent(&window);
    }
    let app = app.clone();
    picker.pick_folder(move |chosen| {
        let Some(folder) = chosen.and_then(|path| path.into_path().ok()) else {
            return; // cancelled
        };
        let saved = data_folder(&app).and_then(|data| {
            let settings = serde_json::json!({ "project_folder": folder });
            Ok(fs::write(data.join(SETTINGS_FILE), serde_json::to_vec_pretty(&settings)?)?)
        });
        let text = match saved {
            Ok(()) => format!(
                "The agents will work in {} from the next time MomenTown starts. \
                 Quit it from the tray icon and open it again. The current chat starts over there.",
                folder.display()
            ),
            Err(error) => format!("The folder could not be saved: {error}"),
        };
        app.dialog().message(text).title("Project folder").show(|_| {});
    });
}

fn start_server(app: &AppHandle) -> Result<(ChildStdout, PathBuf), Box<dyn Error>> {
    let folder = data_folder(app)?;
    let log = folder.join("server.log");
    let folder = app.path().resource_dir()?.join("town-server");
    let program = folder.join(format!("town-server{}", env::consts::EXE_SUFFIX));
    let mut command = Command::new(&program);
    #[cfg(windows)]
    command.creation_flags(CREATE_NO_WINDOW);
    let mut child = command
        .arg("--app")
        .stdin(Stdio::piped()) // the server stops when this closes, even if the app crashes
        .stdout(Stdio::piped())
        .stderr(File::create(&log)?)
        .spawn()
        .map_err(|error| format!("{} did not start: {error}", program.display()))?;
    let output = child.stdout.take().ok_or("the server has no output")?;
    *app.state::<Town>().server.lock().unwrap() = Some(child);
    Ok((output, log))
}

fn stop_server(app: &AppHandle) {
    let Some(mut child) = app.state::<Town>().server.lock().unwrap().take() else {
        return;
    };
    drop(child.stdin.take()); // asks it to stop
    let deadline = Instant::now() + STOP_LIMIT;
    while Instant::now() < deadline {
        if !matches!(child.try_wait(), Ok(None)) {
            return;
        }
        thread::sleep(Duration::from_millis(50));
    }
    let _ = child.kill(); // its agents and commands end with it
}

#[cfg(test)]
mod tests {
    use super::problem_page;

    #[test]
    fn problems_keep_their_line_breaks_and_percent_signs() {
        let page = problem_page("disk 100% full\nC:\\log");
        assert!(page.fragment().unwrap().ends_with("disk%20100%25%20full%0AC:\\log"));
    }
}
