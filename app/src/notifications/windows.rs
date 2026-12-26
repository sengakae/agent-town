use std::env;

use tauri::AppHandle;
use tauri_winrt_notification::Toast;

use crate::bring_forward;

pub fn send(app: &AppHandle, title: &str, text: &str) {
    let clicked = app.clone();
    let _ = Toast::new(&sender(app)) // fails when notifications are off; the tray icon still shows it
        .title(title)
        .text1(text)
        .on_activated(move |_| {
            bring_forward(&clicked);
            Ok(())
        })
        .show();
}

/// Who Windows says a notification is from. It only shows names the installer registered, so a copy run straight
/// from the build folder has to borrow PowerShell's.
fn sender(app: &AppHandle) -> String {
    let in_build_folder = env::current_exe().is_ok_and(|exe| {
        exe.parent()
            .is_some_and(|dir| dir.join("deps").exists() || dir.join("build").exists())
    });
    if in_build_folder {
        Toast::POWERSHELL_APP_ID.into()
    } else {
        app.config().identifier.clone()
    }
}
