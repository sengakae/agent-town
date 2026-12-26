//! Shows notifications. Clicking one opens the window.
#[cfg(target_os = "macos")]
mod macos;
#[cfg(windows)]
mod windows;

#[cfg(target_os = "macos")]
pub use macos::{prepare, send};
#[cfg(windows)]
pub use windows::send;
