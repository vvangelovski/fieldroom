//! Signing in through a browser and keeping it in the system's store for secrets.
//!
//! [`Session`] has the rules, and is tested without a screen, a browser or a keychain. What a screen may
//! know about it is a [`View`], in which there's no token, code or address.

mod oauth;
mod secrets;
mod session;

pub use oauth::Provider;
pub use secrets::{Asking, Problem, Secret, Secrets, SystemStore, Wipe};
pub use session::{Account, Attempt, Kind, Session, View};
