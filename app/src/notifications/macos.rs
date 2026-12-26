use std::env;

use block2::{DynBlock, RcBlock};
use objc2::rc::Retained;
use objc2::runtime::{NSObject, NSObjectProtocol, ProtocolObject};
use objc2::{define_class, msg_send, AnyThread, DefinedClass};
use objc2_foundation::NSString;
use objc2_user_notifications::{
    UNAuthorizationOptions, UNMutableNotificationContent, UNNotificationRequest, UNNotificationResponse,
    UNUserNotificationCenter, UNUserNotificationCenterDelegate,
};
use tauri::AppHandle;

use crate::bring_forward;

define_class!(
    // SAFETY: NSObject has no rules for subclasses, and this one does nothing on being dropped.
    #[unsafe(super(NSObject))]
    #[ivars = AppHandle]
    struct Clicks;

    unsafe impl NSObjectProtocol for Clicks {}

    unsafe impl UNUserNotificationCenterDelegate for Clicks {
        #[unsafe(method(userNotificationCenter:didReceiveNotificationResponse:withCompletionHandler:))]
        fn clicked(&self, _: &UNUserNotificationCenter, _: &UNNotificationResponse, done: &DynBlock<dyn Fn()>) {
            bring_forward(self.ivars());
            done.call(());
        }
    }
);

/// Asks once for permission to show notifications, and listens for clicks on them.
pub fn prepare(app: &AppHandle) {
    let Some(center) = center() else { return };
    let clicks = Clicks::alloc().set_ivars(app.clone());
    // SAFETY: this is NSObject's own init.
    let clicks: Retained<Clicks> = unsafe { msg_send![super(clicks), init] };
    center.setDelegate(Some(ProtocolObject::from_ref(&*clicks)));
    std::mem::forget(clicks); // macOS does not keep it, and it is needed until the app ends
    let answered = RcBlock::new(|_, _| {}); // if refused, the menu bar icon still shows what is waiting
    center.requestAuthorizationWithOptions_completionHandler(UNAuthorizationOptions::Alert, &answered);
}

pub fn send(_: &AppHandle, title: &str, text: &str) {
    let Some(center) = center() else { return };
    let content = UNMutableNotificationContent::new();
    content.setTitle(&NSString::from_str(title));
    content.setBody(&NSString::from_str(text));
    // The same name each time, so a new one replaces the last.
    let request =
        UNNotificationRequest::requestWithIdentifier_content_trigger(&NSString::from_str("town"), &content, None);
    center.addNotificationRequest_withCompletionHandler(&request, None);
}

/// None when run straight from the build folder: macOS ends a program that asks for this from outside an .app.
fn center() -> Option<Retained<UNUserNotificationCenter>> {
    let in_app = env::current_exe().is_ok_and(|exe| exe.to_string_lossy().contains(".app/Contents/MacOS/"));
    in_app.then(UNUserNotificationCenter::currentNotificationCenter)
}
