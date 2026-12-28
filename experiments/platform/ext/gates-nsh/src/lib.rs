//! What the experiment's screen imports from `gates-nsh`: who is signed in, and the buttons for it.
//!
//! No token, code or address gets to a screen from here, and none ever comes back from one.

#[cfg(target_os = "android")]
mod wipe;

use std::{
    sync::{
        LazyLock, Mutex, PoisonError,
        mpsc::{Sender, channel},
    },
    thread,
};

use nsh_core::{element::Stop, prelude::*};
use nsh_oauth2::{AuthSessionOutcome, AuthSessionRequest, close_auth_session, open_auth_session};
use session_experiment::{Asking, Kind, Provider, Session, SystemStore, View};
use tokio::sync::{mpsc, oneshot};

/// The app's id. It's also the name of its entries in the store, and the scheme that the browser comes back to.
const APP: &str = "org.fieldroom.gates";

/// What the crate exports to TSX.
#[native_module("gates-nsh")]
fn native(registry: &mut Registry) {
    registry.module::<SignIn>();
}

/// Signing in with the system's browser, kept in the system's store for secrets.
#[module]
pub struct SignIn;

#[module]
impl SignIn {
    /// Calls `listener` with who is signed in now, and again after each change. Returns a function that stops
    /// it. It also stops when the component that called this goes.
    pub fn observe(
        #[args(state)] listener: Callback<SignInState>,
        cx: CallCx<'_>,
    ) -> Result<Stop, String> {
        let (heard, mut states) = mpsc::unbounded_channel();
        let id = DESK.listen(heard);
        cx.start(async move {
            while let Some(view) = states.recv().await {
                listener.post(view.into());
            }
        });
        Ok(Stop::new(move || DESK.forget(id)))
    }

    /// Opens the identity service in the browser. Resolves when that's over, however it ended.
    pub async fn start() -> Result<(), String> {
        let (attempt, page) = DESK.ask(|session| session.begin()).await??;
        match open_auth_session(AuthSessionRequest::new(page, APP)).await {
            Ok(AuthSessionOutcome::Completed(address)) => {
                DESK.ask(move |session| session.finish(attempt, &address))
                    .await?
            }
            Ok(_) => {
                DESK.ask(move |session| session.give_up(attempt, "Cancelled"))
                    .await?
            }
            Err(error) => {
                DESK.ask(move |session| session.give_up(attempt, &error.to_string()))
                    .await?
            }
        };
        Ok(())
    }

    /// Stops waiting for the browser.
    pub fn cancel() {
        close_auth_session();
    }

    /// Looks into the store again. This time the system may ask the person to unlock it.
    pub async fn unlock() -> Result<(), String> {
        DESK.ask(|session| session.restore(Asking::MayAsk)).await?;
        Ok(())
    }

    /// Asks the identity service whether the sign-in still counts.
    pub async fn confirm() -> Result<(), String> {
        DESK.ask(|session| session.confirm()).await?;
        Ok(())
    }

    /// Changes to somebody who signed in on this device before.
    pub async fn switch_to(id: String) -> Result<(), String> {
        DESK.ask(move |session| session.switch(&id)).await?;
        Ok(())
    }

    /// Removes the secret of who is signed in from this device.
    pub async fn sign_out() -> Result<(), String> {
        DESK.ask(|session| session.sign_out()).await?;
        Ok(())
    }

    /// The system's number for this process.
    pub fn process_id() -> u32 {
        std::process::id()
    }
}

/// All that a screen knows about a sign-in.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct SignInState {
    /// `signedOut`, `signingIn`, `signedIn` or `locked`.
    pub kind: String,
    /// Who is signed in.
    pub account: Option<SignInAccount>,
    /// Whether the identity service said so since the app started.
    pub confirmed: bool,
    /// Who else can be used on this device.
    pub others: Vec<SignInAccount>,
    /// Why it isn't as somebody may expect.
    pub note: Option<String>,
}

/// Somebody who signed in on this device.
#[derive(Debug, Clone, PartialEq, JsObject)]
pub struct SignInAccount {
    /// The identity service's id.
    pub id: String,
    /// What people call them.
    pub name: String,
}

impl From<session_experiment::Account> for SignInAccount {
    fn from(account: session_experiment::Account) -> Self {
        Self {
            id: account.id,
            name: account.name,
        }
    }
}

impl From<View> for SignInState {
    fn from(view: View) -> Self {
        let kind = match view.kind {
            Kind::SignedOut => "signedOut",
            Kind::SigningIn => "signingIn",
            Kind::SignedIn => "signedIn",
            Kind::Locked => "locked",
        };
        Self {
            kind: kind.into(),
            account: view.account.map(Into::into),
            confirmed: view.confirmed,
            others: view.others.into_iter().map(Into::into).collect(),
            note: view.note,
        }
    }
}

type Job = Box<dyn FnOnce(&mut Session) + Send>;
type Listeners = Vec<(u64, mpsc::UnboundedSender<View>)>;

/// The one session of this process, on a thread of its own. The store and the network may take their time there,
/// and what's asked happens in order.
struct Desk {
    jobs: Mutex<Sender<Job>>,
}

static DESK: LazyLock<Desk> = LazyLock::new(Desk::open);
static LISTENERS: Mutex<(u64, Listeners)> = Mutex::new((0, Vec::new()));

fn tell(view: &View) {
    let mut listeners = LISTENERS.lock().unwrap_or_else(PoisonError::into_inner);
    listeners
        .1
        .retain(|(_, listener)| listener.send(view.clone()).is_ok());
}

impl Desk {
    fn open() -> Self {
        let (jobs, inbox) = channel::<Job>();
        thread::spawn(move || {
            let provider = Provider {
                issuer: "http://127.0.0.1:8766".into(),
                client_id: "fieldroom-gates".into(),
                redirect: format!("{APP}:/signed-in"),
            };
            let store = SystemStore::new(APP);
            #[cfg(target_os = "android")]
            let store = store.with_wipe(wipe::wipe);
            let mut session = Session::new(provider, store);
            session.restore(Asking::Quietly);
            for job in inbox {
                job(&mut session);
                tell(&session.view());
            }
        });
        Self {
            jobs: Mutex::new(jobs),
        }
    }

    fn send(&self, job: Job) {
        // It fails only if the thread is gone. Then whoever waits hears that nobody answers.
        let _ = self
            .jobs
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .send(job);
    }

    async fn ask<T: Send + 'static>(
        &self,
        job: impl FnOnce(&mut Session) -> T + Send + 'static,
    ) -> Result<T, String> {
        let (done, answer) = oneshot::channel();
        self.send(Box::new(move |session| {
            let _ = done.send(job(session));
        }));
        answer
            .await
            .map_err(|_| "the app stopped before it was done".to_owned())
    }

    fn listen(&self, listener: mpsc::UnboundedSender<View>) -> u64 {
        let id = {
            let mut listeners = LISTENERS.lock().unwrap_or_else(PoisonError::into_inner);
            listeners.0 += 1;
            let id = listeners.0;
            listeners.1.push((id, listener));
            id
        };
        // Each job ends with telling everybody, and this one has nothing else to do.
        self.send(Box::new(|_| ()));
        id
    }

    fn forget(&self, id: u64) {
        let mut listeners = LISTENERS.lock().unwrap_or_else(PoisonError::into_inner);
        listeners.1.retain(|(one, _)| *one != id);
    }
}
