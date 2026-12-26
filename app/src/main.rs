//! The desktop window for Agent town. It starts the packaged server, shows its page, and stops it on exit.
#![windows_subsystem = "windows"] // no console window behind the app

use std::error::Error;
use std::fs::{self, File};
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdout, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use std::{env, thread};

use tauri::window::Color;
use tauri::{AppHandle, Manager, RunEvent, Theme, Url, WebviewUrl, WebviewWindowBuilder};

const WINDOW: &str = "main";
const OWN_PAGE: &str = "http://tauri.localhost/index.html"; // where Windows serves pages/index.html
const ALLOWED_HOSTS: [&str; 2] = ["tauri.localhost", "127.0.0.1"];
const DUSK: Color = Color(0x22, 0x30, 0x4a, 0xff);
const CREATE_NO_WINDOW: u32 = 0x0800_0000;
const STOP_LIMIT: Duration = Duration::from_secs(8); // the server itself needs up to about 4

struct Server(Mutex<Option<Child>>);

fn main() {
    tauri::Builder::default()
        // Must come first: a second copy hands over to the open window and ends here.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| bring_forward(app)))
        .manage(Server(Mutex::new(None)))
        .setup(|app| {
            open_window(app.handle())?;
            let handle = app.handle().clone();
            thread::spawn(move || run_server(&handle));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Agent town could not open its window")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                stop_server(app);
            }
        });
}

fn open_window(app: &AppHandle) -> tauri::Result<()> {
    WebviewWindowBuilder::new(app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("Agent town")
        .inner_size(1440.0, 860.0)
        .min_inner_size(480.0, 480.0)
        .theme(Some(Theme::Dark))
        .background_color(DUSK)
        .on_navigation(|url| url.host_str().is_some_and(|host| ALLOWED_HOSTS.contains(&host)))
        .build()?;
    Ok(())
}

fn bring_forward(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(WINDOW) {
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
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                if let Some(Ok(address)) = line.strip_prefix("ready ").map(Url::parse) {
                    show(app, address);
                }
            }
            let details = String::from_utf8_lossy(&fs::read(&log).unwrap_or_default()).into_owned();
            let reason = details.lines().rfind(|line| !line.trim().is_empty()).unwrap_or("Its server stopped without giving a reason.");
            format!("{reason}\n\nDetails are in {}", log.display())
        }
        Err(error) => error.to_string(),
    };
    show(app, problem_page(&problem));
}

fn problem_page(problem: &str) -> Url {
    let text = format!("Agent town is not running. Close this window and open it again.\n\n{problem}");
    let mut page = Url::parse(OWN_PAGE).expect("OWN_PAGE is a valid address");
    // Addresses drop line breaks and leave a % alone, so both are written as codes.
    page.set_fragment(Some(&text.replace('%', "%25").replace('\n', "%0A")));
    page
}

fn start_server(app: &AppHandle) -> Result<(ChildStdout, PathBuf), Box<dyn Error>> {
    let folder = Path::new(&env::var("LOCALAPPDATA")?).join("Agent town data"); // the same one as in town.py
    fs::create_dir_all(&folder)?;
    let log = folder.join("server.log");
    let program = app.path().resource_dir()?.join("town-server").join("town-server.exe");
    let mut child = Command::new(&program)
        .arg("--app")
        .stdin(Stdio::piped()) // the server stops when this closes, even if the app crashes
        .stdout(Stdio::piped())
        .stderr(File::create(&log)?)
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|error| format!("{} did not start: {error}", program.display()))?;
    let output = child.stdout.take().ok_or("the server has no output")?;
    *app.state::<Server>().0.lock().unwrap() = Some(child);
    Ok((output, log))
}

fn stop_server(app: &AppHandle) {
    let Some(mut child) = app.state::<Server>().0.lock().unwrap().take() else {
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
