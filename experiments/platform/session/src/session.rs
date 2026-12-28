//! Who is signed in on this device.

use serde::{Deserialize, Serialize};

use crate::{
    oauth::{Pending, Provider, Refused},
    secrets::{Asking, Problem, Secret, Secrets},
};

/// Which accounts have something stored. It's in the system's store as well, and has no token in it.
const ACCOUNTS: &str = "accounts";

/// Somebody who signed in on this device.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Account {
    /// The identity service's own id.
    pub id: String,
    /// What people call them.
    pub name: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
struct Accounts {
    current: Option<String>,
    known: Vec<Account>,
}

/// What a session is.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// Nobody is signed in. Signing in is possible.
    SignedOut,
    /// The browser has the word.
    SigningIn,
    /// Somebody is signed in, as far as this device knows.
    SignedIn,
    /// The system's store is locked, so we can't know. Unlocking is possible.
    Locked,
}

/// Everything that a screen gets to know.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct View {
    /// What the session is.
    pub kind: Kind,
    /// Who is signed in.
    pub account: Option<Account>,
    /// Whether the identity service said so since the app started. Offline it can't.
    pub confirmed: bool,
    /// Who else signed in on this device, and can be used without the browser.
    pub others: Vec<Account>,
    /// Why it isn't as somebody may expect. For people.
    pub note: Option<String>,
}

/// Names one try to sign in, so the end of an old one doesn't end a new one.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Attempt(u64);

/// The session of this app. Its methods wait for the store and the network, so call them away from the
/// screen's thread.
pub struct Session {
    provider: Provider,
    secrets: Box<dyn Secrets>,
    accounts: Accounts,
    pending: Option<(Attempt, Pending)>,
    attempts: u64,
    kind: Kind,
    confirmed: bool,
    note: Option<String>,
}

impl Session {
    /// Knows nothing yet. Call [`restore`](Self::restore).
    pub fn new(provider: Provider, secrets: impl Secrets + 'static) -> Self {
        Self {
            provider,
            secrets: Box::new(secrets),
            accounts: Accounts::default(),
            pending: None,
            attempts: 0,
            kind: Kind::SignedOut,
            confirmed: false,
            note: None,
        }
    }

    /// What a screen may know now.
    pub fn view(&self) -> View {
        let current = self.accounts.current.as_deref();
        let known = &self.accounts.known;
        let shown = self.kind != Kind::Locked;
        View {
            kind: if self.pending.is_some() {
                Kind::SigningIn
            } else {
                self.kind
            },
            account: known
                .iter()
                .find(|one| self.kind == Kind::SignedIn && Some(&*one.id) == current)
                .cloned(),
            confirmed: self.confirmed && self.kind == Kind::SignedIn,
            others: known
                .iter()
                .filter(|one| shown && Some(&*one.id) != current)
                .cloned()
                .collect(),
            note: self.note.clone(),
        }
    }

    /// Looks what the store has. Needs no network. `Quietly` when the app starts, `MayAsk` when the person
    /// wants to unlock it.
    pub fn restore(&mut self, asking: Asking) -> View {
        self.confirmed = false;
        self.note = None;
        let found = self.stored(asking);
        self.settle(found);
        self.view()
    }

    fn stored(&mut self, asking: Asking) -> Result<Kind, Problem> {
        let accounts = self.secrets.read(ACCOUNTS, asking)?;
        self.accounts = match accounts {
            Some(text) => serde_json::from_str(text.expose()).map_err(|_| Problem::Damaged)?,
            None => Accounts::default(),
        };
        let Some(id) = self.accounts.current.clone() else {
            return Ok(Kind::SignedOut);
        };
        match self.secrets.read(&token_of(&id), asking)? {
            Some(_) => Ok(Kind::SignedIn),
            None => {
                self.forget(&id, asking)?;
                Ok(Kind::SignedOut)
            }
        }
    }

    /// What the store's answer means for the session. A problem never leaves somebody signed in.
    fn settle(&mut self, found: Result<Kind, Problem>) {
        self.kind = match found {
            Ok(kind) => kind,
            Err(Problem::Locked) => {
                self.note = Some("The system’s store for secrets is locked".into());
                Kind::Locked
            }
            Err(Problem::Damaged) => {
                // Nothing can bring it back, and keeping it would break the next start as well.
                for account in std::mem::take(&mut self.accounts).known {
                    let _ = self.secrets.delete(&token_of(&account.id), Asking::Quietly);
                }
                let mut emptied = self.secrets.delete(ACCOUNTS, Asking::Quietly);
                if emptied == Err(Problem::Damaged) {
                    // It's the store and not an entry. Without a new one, nobody could ever sign in again.
                    emptied = self.secrets.start_over();
                }
                self.note = Some(match emptied {
                    Ok(()) => "What was stored can’t be read any more. Please sign in again".into(),
                    Err(problem) => format!(
                        "What was stored can’t be read any more, and not removed either: {problem}"
                    ),
                });
                Kind::SignedOut
            }
            Err(Problem::Unavailable(why)) => {
                self.note = Some(format!(
                    "The system’s store for secrets doesn’t work: {why}"
                ));
                Kind::SignedOut
            }
        };
        if self.kind != Kind::SignedIn {
            self.confirmed = false;
        }
    }

    /// Starts to sign in. Returns the page to open in the browser. An older try is over.
    pub fn begin(&mut self) -> Result<(Attempt, String), String> {
        let (page, pending) = self.provider.begin()?;
        self.attempts += 1;
        let attempt = Attempt(self.attempts);
        self.pending = Some((attempt, pending));
        self.note = None;
        Ok((attempt, page))
    }

    /// The person gave up, or the browser didn't open. Who was signed in before still is.
    pub fn give_up(&mut self, attempt: Attempt, why: &str) -> View {
        if self.take(attempt).is_some() {
            self.note = Some(why.into());
        }
        self.view()
    }

    fn take(&mut self, attempt: Attempt) -> Option<Pending> {
        self.pending
            .take_if(|(waiting, _)| *waiting == attempt)
            .map(|(_, pending)| pending)
    }

    /// The browser came back with an address. Each try takes one, right or wrong.
    pub fn finish(&mut self, attempt: Attempt, callback: &str) -> View {
        let Some(pending) = self.take(attempt) else {
            return self.view();
        };
        if let Err(why) = self.sign_in(pending, callback) {
            self.note = Some(why);
        }
        self.view()
    }

    fn sign_in(&mut self, pending: Pending, callback: &str) -> Result<(), String> {
        let code = self.provider.code(&pending, callback)?;
        let failed = |refused| match refused {
            Refused::ByService => "The identity service didn’t accept the answer".to_owned(),
            Refused::Unanswered => "The identity service didn’t answer".to_owned(),
        };
        let tokens = self.provider.exchange(pending, &code).map_err(failed)?;
        let refresh = tokens
            .refresh
            .ok_or("The identity service gave nothing that can be kept")?;
        let person = self.provider.person(&tokens.access).map_err(failed)?;

        let mut accounts = self.accounts.clone();
        accounts.known.retain(|one| one.id != person.sub);
        accounts.known.push(Account {
            id: person.sub.clone(),
            name: person.name,
        });
        accounts.current = Some(person.sub.clone());
        // The token first: a list that names somebody without a token would be a broken promise.
        let kept = self
            .secrets
            .write(&token_of(&person.sub), &refresh, Asking::MayAsk)
            .and_then(|()| self.keep(&accounts, Asking::MayAsk));
        if let Err(problem) = kept {
            let _ = self.secrets.delete(&token_of(&person.sub), Asking::Quietly);
            self.provider.revoke(&refresh);
            return Err(format!(
                "Not signed in, because it can’t be kept safely: {problem}"
            ));
        }
        self.accounts = accounts;
        self.kind = Kind::SignedIn;
        self.confirmed = true;
        Ok(())
    }

    fn keep(&self, accounts: &Accounts, asking: Asking) -> Result<(), Problem> {
        let text = serde_json::to_string(accounts)
            .map_err(|error| Problem::Unavailable(error.to_string()))?;
        self.secrets.write(ACCOUNTS, &Secret::new(text), asking)
    }

    /// Uses what's stored to ask the identity service who this is. Offline, the session stays as it is.
    pub fn confirm(&mut self) -> View {
        self.note = None;
        if self.kind == Kind::SignedIn
            && let Some(id) = self.accounts.current.clone()
        {
            let asked = self.ask_who(&id);
            match asked {
                Ok(true) => self.confirmed = true,
                Ok(false) => {
                    let forgotten = self.forget(&id, Asking::MayAsk).map(|()| Kind::SignedOut);
                    self.settle(forgotten);
                    self.note
                        .get_or_insert("The identity service ended this sign-in".into());
                }
                Err(None) => {
                    self.confirmed = false;
                    self.note = Some("The identity service didn’t answer".into());
                }
                Err(Some(problem)) => self.settle(Err(problem)),
            }
        }
        self.view()
    }

    /// Whether the service still knows this account. An error is the store's, or `None` if nobody answered.
    fn ask_who(&mut self, id: &str) -> Result<bool, Option<Problem>> {
        let name = token_of(id);
        let Some(old) = self.secrets.read(&name, Asking::MayAsk).map_err(Some)? else {
            return Ok(false);
        };
        // The service replaces the token. Try the store first, so the new one has a place to go.
        self.secrets
            .write(&name, &old, Asking::MayAsk)
            .map_err(Some)?;
        let tokens = match self.provider.refresh(&old) {
            Ok(tokens) => tokens,
            Err(Refused::ByService) => return Ok(false),
            Err(Refused::Unanswered) => return Err(None),
        };
        if let Some(new) = &tokens.refresh {
            self.secrets
                .write(&name, new, Asking::MayAsk)
                .map_err(Some)?;
        }
        match self.provider.person(&tokens.access) {
            // Another person's token under this name would mix two people's work.
            Ok(person) => Ok(person.sub == id),
            Err(Refused::ByService) => Ok(false),
            Err(Refused::Unanswered) => Err(None),
        }
    }

    /// Changes to somebody who signed in here before.
    pub fn switch(&mut self, id: &str) -> View {
        self.note = None;
        if self.kind != Kind::Locked && self.accounts.known.iter().any(|one| one.id == id) {
            let accounts = Accounts {
                current: Some(id.into()),
                ..self.accounts.clone()
            };
            match self.keep(&accounts, Asking::MayAsk) {
                Ok(()) => return self.restore(Asking::MayAsk),
                Err(problem) => self.settle(Err(problem)),
            }
        }
        self.view()
    }

    /// Removes this account's secret from the device, then tells the service. Works offline.
    pub fn sign_out(&mut self) -> View {
        self.note = None;
        if let Some(id) = self.accounts.current.clone() {
            let token = self.secrets.read(&token_of(&id), Asking::MayAsk);
            let gone = self.forget(&id, Asking::MayAsk).map(|()| Kind::SignedOut);
            let done = gone.is_ok();
            self.settle(gone);
            if done && let Ok(Some(token)) = token {
                self.provider.revoke(&token);
            }
        }
        self.view()
    }

    /// Removes an account and its secret. Other accounts keep theirs.
    fn forget(&mut self, id: &str, asking: Asking) -> Result<(), Problem> {
        self.secrets.delete(&token_of(id), asking)?;
        let mut accounts = self.accounts.clone();
        accounts.known.retain(|one| one.id != id);
        accounts.current = accounts.current.filter(|current| current != id);
        if accounts.known.is_empty() {
            self.secrets.delete(ACCOUNTS, asking)?;
        } else {
            self.keep(&accounts, asking)?;
        }
        self.accounts = accounts;
        Ok(())
    }
}

fn token_of(id: &str) -> String {
    format!("refresh:{id}")
}
