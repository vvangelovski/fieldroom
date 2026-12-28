//! Where secrets are kept: the Keychain, or a file that a key of Android's Keystore encrypts.
//!
//! There's no other place. If the system's store can't be used, nothing is stored.

use std::{fmt, sync::Arc};

use keyring_core::{CredentialStore, Entry, Error};

/// Something that must not be shown, written to a log or given to a screen.
#[derive(Clone, PartialEq, Eq)]
pub struct Secret(String);

impl Secret {
    /// Wraps a value.
    pub fn new(value: impl Into<String>) -> Self {
        Self(value.into())
    }

    /// The value itself, for the store and for the identity service only.
    pub fn expose(&self) -> &str {
        &self.0
    }
}

impl fmt::Debug for Secret {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("Secret(…)")
    }
}

/// Whether the system may ask the person something, for example for the keychain's password.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Asking {
    /// Nobody pressed anything, so nothing may pop up.
    Quietly,
    /// The person asked for it just now.
    MayAsk,
}

/// Why the store didn't do what it was asked.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Problem {
    /// It works again once somebody unlocks it. What's in it is still there.
    Locked,
    /// What was stored can't be read any more, and never will be.
    Damaged,
    /// Anything else, with the system's reason. Never with what was stored.
    Unavailable(String),
}

impl fmt::Display for Problem {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Locked => f.write_str("it's locked"),
            Self::Damaged => f.write_str("what was stored can't be read any more"),
            Self::Unavailable(why) => f.write_str(why),
        }
    }
}

/// A store for secrets.
pub trait Secrets: Send {
    /// What's stored under a name, if there is something.
    fn read(&self, name: &str, asking: Asking) -> Result<Option<Secret>, Problem>;
    /// Stores or replaces it.
    fn write(&self, name: &str, secret: &Secret, asking: Asking) -> Result<(), Problem>;
    /// Removes it. It's fine if there's nothing.
    fn delete(&self, name: &str, asking: Asking) -> Result<(), Problem>;
    /// Gives up everything that's stored, for when not even removing an entry works any more. An empty store
    /// takes its place.
    fn start_over(&self) -> Result<(), Problem>;
}

/// Removes what an app stored, without opening it. The error is a reason for people.
pub type Wipe = fn() -> Result<(), String>;

/// The store that the system has.
pub struct SystemStore {
    service: String,
    wipe: Option<Wipe>,
}

impl SystemStore {
    /// The entries of one app. `service` is its id.
    pub fn new(service: impl Into<String>) -> Self {
        Self {
            service: service.into(),
            wipe: None,
        }
    }

    /// On Android the store is a file and a key. If one of them is lost or damaged, the library opens the store
    /// never again, and can't remove it either. So the app brings a way to do that.
    pub fn with_wipe(self, wipe: Wipe) -> Self {
        Self {
            wipe: Some(wipe),
            ..self
        }
    }

    /// Opened for each use, so a store that wasn't there at first is found later.
    fn entry(&self, name: &str) -> Result<Entry, Error> {
        system::open(&self.service)?.build(&self.service, name, None)
    }

    fn with<T>(
        &self,
        name: &str,
        asking: Asking,
        act: impl FnOnce(&Entry) -> Result<T, Error>,
    ) -> Result<Option<T>, Problem> {
        let _quiet = system::hush(asking)?;
        match self.entry(name).and_then(|entry| act(&entry)) {
            Ok(value) => Ok(Some(value)),
            Err(Error::NoEntry) => Ok(None),
            Err(error) => Err(problem(&error)),
        }
    }
}

impl Secrets for SystemStore {
    fn read(&self, name: &str, asking: Asking) -> Result<Option<Secret>, Problem> {
        Ok(self
            .with(name, asking, Entry::get_password)?
            .map(Secret::new))
    }

    fn write(&self, name: &str, secret: &Secret, asking: Asking) -> Result<(), Problem> {
        self.with(name, asking, |entry| entry.set_password(secret.expose()))?;
        Ok(())
    }

    fn delete(&self, name: &str, asking: Asking) -> Result<(), Problem> {
        self.with(name, asking, Entry::delete_credential)?;
        Ok(())
    }

    fn start_over(&self) -> Result<(), Problem> {
        self.wipe.map_or(Err(Problem::Damaged), |wipe| {
            wipe().map_err(Problem::Unavailable)
        })
    }
}

/// Never repeats the bytes that some of these errors carry.
fn problem(error: &Error) -> Problem {
    if system::is_locked(error) {
        return Problem::Locked;
    }
    match error {
        Error::BadEncoding(_) | Error::BadDataFormat(..) | Error::BadStoreFormat(_) => {
            Problem::Damaged
        }
        Error::NoStorageAccess(why) => Problem::Unavailable(format!("no access: {why}")),
        Error::PlatformFailure(why) => Problem::Unavailable(why.to_string()),
        _ => Problem::Unavailable("the system's store refused".into()),
    }
}

type Opened = Result<Arc<CredentialStore>, Error>;

#[cfg(target_os = "macos")]
mod system {
    use security_framework::{
        base::Error as Refused,
        os::macos::keychain::{KeychainUserInteractionLock, SecKeychain},
    };

    use super::{Asking, Error, Opened, Problem};

    /// The person's login keychain. The newer, app-bound one needs an app signed with a paid account.
    pub fn open(_service: &str) -> Opened {
        Ok(apple_native_keyring_store::keychain::Store::new()?)
    }

    /// While this lives, a locked keychain is an error instead of a question.
    pub fn hush(asking: Asking) -> Result<Option<KeychainUserInteractionLock>, Problem> {
        match asking {
            Asking::MayAsk => Ok(None),
            Asking::Quietly => SecKeychain::disable_user_interaction()
                .map(Some)
                .map_err(|error| Problem::Unavailable(error.to_string())),
        }
    }

    pub fn is_locked(error: &Error) -> bool {
        let (Error::PlatformFailure(why) | Error::NoStorageAccess(why)) = error else {
            return false;
        };
        // errSecAuthFailed, errSecInteractionNotAllowed, errSecInteractionRequired, userCanceledErr
        why.downcast_ref::<Refused>()
            .is_some_and(|refused| [-25293, -25308, -25315, -128].contains(&refused.code()))
    }
}

#[cfg(target_os = "android")]
mod system {
    use super::{Asking, Error, Opened, Problem};

    pub fn open(_service: &str) -> Opened {
        Ok(android_native_keyring_store::Store::new()?)
    }

    pub struct NeverAsks;

    /// Our key doesn't need the person, so Android never asks.
    pub fn hush(_asking: Asking) -> Result<NeverAsks, Problem> {
        Ok(NeverAsks)
    }

    pub fn is_locked(error: &Error) -> bool {
        matches!(error, Error::NoStorageAccess(_))
    }
}

#[cfg(target_os = "linux")]
mod system {
    use super::{Asking, Error, Opened, Problem};

    pub fn open(_service: &str) -> Opened {
        Ok(zbus_secret_service_keyring_store::Store::new()?)
    }

    pub struct AsksAnyway;

    pub fn hush(_asking: Asking) -> Result<AsksAnyway, Problem> {
        Ok(AsksAnyway)
    }

    pub fn is_locked(error: &Error) -> bool {
        matches!(error, Error::NoStorageAccess(_))
    }
}
