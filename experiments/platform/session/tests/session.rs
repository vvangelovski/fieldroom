//! The rules of a session, against a real OAuth server on this machine. The store is a double here, because no
//! test can lock somebody's own. The system's stores are in `store.rs` and the installed-app tests.
//!
//! It needs the Python of `identity/requirements.txt`, by default in `experiments/platform/.venv`. Another
//! one can be named in `IDENTITY_PYTHON`.

use std::{
    collections::BTreeMap,
    io::{BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex},
};

use session_experiment::{Asking, Kind, Problem, Provider, Secret, Secrets, Session, View};

fn folder() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("..")
}

fn python() -> PathBuf {
    std::env::var_os("IDENTITY_PYTHON")
        .map_or_else(|| folder().join(".venv/bin/python"), PathBuf::from)
}

struct Service {
    process: Child,
    port: u16,
}

impl Service {
    fn start() -> Self {
        let mut process = Command::new(python())
            .arg(folder().join("identity/service.py"))
            .arg("0")
            .stdout(Stdio::piped())
            .spawn()
            .expect("the Python of identity/requirements.txt, see the top of this file");
        let mut line = String::new();
        BufReader::new(process.stdout.take().unwrap())
            .read_line(&mut line)
            .unwrap();
        let said: serde_json::Value = serde_json::from_str(&line).unwrap();
        let port = said["port"].as_u64().unwrap().try_into().unwrap();
        Self { process, port }
    }

    fn provider(&self) -> Provider {
        Provider {
            issuer: format!("http://127.0.0.1:{}", self.port),
            client_id: "fieldroom-gates".into(),
            redirect: "org.fieldroom.gates:/signed-in".into(),
        }
    }

    /// How often tokens were asked for in this way, and with which answers.
    fn asked(&self, grant: &str) -> Vec<u64> {
        let url = format!("http://127.0.0.1:{}/seen", self.port);
        let text = ureq::get(&url)
            .call()
            .unwrap()
            .body_mut()
            .read_to_string()
            .unwrap();
        let seen: Vec<serde_json::Value> = serde_json::from_str(&text).unwrap();
        let named = |one: &&serde_json::Value| one["grant"] == grant || one["path"] == grant;
        seen.iter()
            .filter(named)
            .map(|one| one["status"].as_u64().unwrap())
            .collect()
    }
}

impl Drop for Service {
    fn drop(&mut self) {
        let _ = self.process.kill();
        let _ = self.process.wait();
    }
}

/// What is stored, and what goes wrong now.
type Inside = (BTreeMap<String, Secret>, Option<Problem>);

/// Stands for the system's store: the test can lock and break it, and look inside.
#[derive(Clone, Default)]
struct Double(Arc<Mutex<Inside>>);

impl Double {
    fn fails(&self, problem: Option<Problem>) {
        self.0.lock().unwrap().1 = problem;
    }

    fn names(&self) -> Vec<String> {
        self.0.lock().unwrap().0.keys().cloned().collect()
    }

    fn holds(&self, name: &str) -> String {
        self.0.lock().unwrap().0[name].expose().to_owned()
    }

    fn put(&self, name: &str, value: &str) {
        let secret = Secret::new(value);
        self.0.lock().unwrap().0.insert(name.into(), secret);
    }

    fn with<T>(&self, act: impl FnOnce(&mut BTreeMap<String, Secret>) -> T) -> Result<T, Problem> {
        let mut inner = self.0.lock().unwrap();
        match &inner.1 {
            Some(problem) => Err(problem.clone()),
            None => Ok(act(&mut inner.0)),
        }
    }
}

impl Secrets for Double {
    fn read(&self, name: &str, _asking: Asking) -> Result<Option<Secret>, Problem> {
        self.with(|all| all.get(name).cloned())
    }

    fn write(&self, name: &str, secret: &Secret, _asking: Asking) -> Result<(), Problem> {
        self.with(|all| drop(all.insert(name.into(), secret.clone())))
    }

    fn delete(&self, name: &str, _asking: Asking) -> Result<(), Problem> {
        self.with(|all| drop(all.remove(name)))
    }

    fn start_over(&self) -> Result<(), Problem> {
        *self.0.lock().unwrap() = Inside::default();
        Ok(())
    }
}

/// The address that a browser comes back with, after somebody pressed the service's buttons.
fn press(page: &str, answers: &[&str]) -> String {
    let done = Command::new(python())
        .arg(folder().join("identity/browser.py"))
        .arg(page)
        .args(answers)
        .output()
        .unwrap();
    let said = String::from_utf8(done.stdout).unwrap().trim().to_owned();
    let why = String::from_utf8_lossy(&done.stderr);
    assert!(said.starts_with("org.fieldroom.gates:"), "{why}");
    said
}

fn sign_in(session: &mut Session, person: &str) -> View {
    let (attempt, page) = session.begin().unwrap();
    assert_eq!(session.view().kind, Kind::SigningIn);
    session.finish(attempt, &press(&page, &[person]))
}

/// The same app after its process ended.
fn restarted(provider: &Provider, store: &Double) -> Session {
    let mut session = Session::new(provider.clone(), store.clone());
    session.restore(Asking::Quietly);
    session
}

fn name(view: &View) -> Option<&str> {
    view.account.as_ref().map(|account| account.name.as_str())
}

#[test]
fn a_sign_in_survives_a_restart_and_ends_with_signing_out() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    let mut session = restarted(&provider, &store);
    assert_eq!(session.view().kind, Kind::SignedOut);

    let view = sign_in(&mut session, "ana");
    assert_eq!((view.kind, name(&view)), (Kind::SignedIn, Some("Ana Test")));
    assert!(view.confirmed);
    let first = store.holds("refresh:test-ana");
    // A screen that prints everything it knows prints no secret.
    assert!(!format!("{view:?}").contains(&first));
    assert!(!store.holds("accounts").contains(&first));

    let mut session = restarted(&provider, &store);
    let view = session.view();
    assert_eq!((view.kind, name(&view)), (Kind::SignedIn, Some("Ana Test")));
    assert!(!view.confirmed, "nobody asked the service yet");
    let view = session.confirm();
    assert!(view.confirmed, "{view:?}");
    let second = store.holds("refresh:test-ana");
    assert_ne!(first, second, "the service replaces the token each time");

    let view = session.sign_out();
    assert_eq!(
        (view.kind, view.account, view.note),
        (Kind::SignedOut, None, None)
    );
    assert_eq!(store.names(), Vec::<String>::new());
    assert_eq!(service.asked("/o/revoke_token/"), [200]);
    assert_eq!(restarted(&provider, &store).view().kind, Kind::SignedOut);

    // Whoever copied the token before can't use it any more.
    store.put("refresh:test-ana", &second);
    store.put(
        "accounts",
        r#"{"current":"test-ana","known":[{"id":"test-ana","name":"Ana Test"}]}"#,
    );
    let view = restarted(&provider, &store).confirm();
    assert_eq!(view.kind, Kind::SignedOut);
    assert!(store.names().is_empty());
}

#[test]
fn offline_the_session_stays_and_signing_out_works() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    sign_in(&mut restarted(&provider, &store), "ana");
    drop(service);

    let mut session = restarted(&provider, &store);
    let view = session.confirm();
    assert_eq!((view.kind, name(&view)), (Kind::SignedIn, Some("Ana Test")));
    assert!(!view.confirmed);
    assert_eq!(
        view.note.as_deref(),
        Some("The identity service didn’t answer")
    );
    assert_eq!(session.sign_out().kind, Kind::SignedOut);
    assert!(store.names().is_empty());
}

#[test]
fn two_accounts_dont_mix() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    let mut session = restarted(&provider, &store);
    sign_in(&mut session, "ana");
    let view = sign_in(&mut session, "boris");
    assert_eq!(name(&view), Some("Boris Test"));
    assert_eq!(view.others[0].name, "Ana Test");
    assert_ne!(
        store.holds("refresh:test-ana"),
        store.holds("refresh:test-boris")
    );

    let mut session = restarted(&provider, &store);
    assert_eq!(name(&session.view()), Some("Boris Test"));
    assert_eq!(name(&session.switch("test-ana")), Some("Ana Test"));
    assert!(session.confirm().confirmed);
    assert_eq!(session.sign_out().kind, Kind::SignedOut);
    assert_eq!(store.names(), ["accounts", "refresh:test-boris"]);
    // Ana is gone, and nobody becomes her by asking.
    assert_eq!(session.switch("test-ana").kind, Kind::SignedOut);
    let view = session.switch("test-boris");
    assert_eq!(name(&view), Some("Boris Test"));
    assert!(session.confirm().confirmed);

    // A token that ended up under the wrong name signs nobody in.
    sign_in(&mut session, "ana");
    store.put("refresh:test-ana", &store.holds("refresh:test-boris"));
    let view = restarted(&provider, &store).confirm();
    assert_eq!(view.kind, Kind::SignedOut);
}

#[test]
fn only_the_answer_to_this_attempt_counts_and_only_once() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    let mut session = restarted(&provider, &store);

    let (attempt, page) = session.begin().unwrap();
    let good = press(&page, &["ana"]);
    let state = good
        .split("state=")
        .nth(1)
        .unwrap()
        .split('&')
        .next()
        .unwrap();
    let wrong = [
        good.replace(state, "another"),
        good.replace("&state=", "&other="),
        format!("{good}&state={state}"),
        good.replace("/signed-in", "/elsewhere"),
        good.replace("org.fieldroom.gates:", "org.example:"),
        format!("org.fieldroom.gates:/signed-in?state={state}"),
        "org.fieldroom.gates:/signed-in?error=access_denied".into(),
        "nonsense".into(),
    ];
    // Each is the end of its own attempt, and nothing of it reaches the service.
    let view = session.finish(attempt, &wrong[0]);
    assert_eq!(view.kind, Kind::SignedOut);
    assert!(view.note.unwrap().contains("doesn’t belong"));
    assert_eq!(session.finish(attempt, &good).kind, Kind::SignedOut);
    for bad in &wrong[1..] {
        let (attempt, _) = session.begin().unwrap();
        // With this attempt's own state it would still be the wrong place, or no code.
        let view = session.finish(attempt, bad);
        assert_eq!(view.kind, Kind::SignedOut, "{bad}");
    }
    assert!(service.asked("authorization_code").is_empty());
    assert!(store.names().is_empty());

    let (attempt, page) = session.begin().unwrap();
    let good = press(&page, &["ana"]);
    assert_eq!(session.finish(attempt, &good).kind, Kind::SignedIn);
    assert_eq!(service.asked("authorization_code"), [200]);
    // The same answer again, and as the answer to a new attempt.
    let view = session.finish(attempt, &good);
    assert_eq!((view.kind, view.note), (Kind::SignedIn, None));
    let (attempt, _) = session.begin().unwrap();
    let view = session.finish(attempt, &good);
    assert_eq!(name(&view), Some("Ana Test"), "who was signed in still is");
    assert!(view.note.unwrap().contains("doesn’t belong"));
    assert_eq!(service.asked("authorization_code"), [200]);
}

#[test]
fn a_wrong_place_with_the_right_state_is_refused_too() {
    let service = Service::start();
    let mut session = restarted(&service.provider(), &Double::default());
    for change in [
        |good: String| good.replace("/signed-in", "/elsewhere"),
        |good: String| good.replace("gates:/", "gates://host/"),
        |good: String| good.replace("code=", "coda="),
        |good: String| format!("{good}&code=second"),
    ] {
        let (attempt, page) = session.begin().unwrap();
        let view = session.finish(attempt, &change(press(&page, &["ana"])));
        assert_eq!(view.kind, Kind::SignedOut);
        assert!(view.note.is_some());
    }
    assert!(service.asked("authorization_code").is_empty());
}

#[test]
fn giving_up_and_being_refused_leave_things_as_they_were() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    let mut session = restarted(&provider, &store);
    let (old, _) = session.begin().unwrap();
    let (new, page) = session.begin().unwrap();
    // The end of the first doesn't end the second.
    assert_eq!(session.give_up(old, "Cancelled").kind, Kind::SigningIn);
    let view = session.finish(new, &press(&page, &["ana", "refuse"]));
    assert_eq!(view.kind, Kind::SignedOut);
    assert_eq!(view.note.as_deref(), Some("Refused in the browser"));

    sign_in(&mut session, "ana");
    let (attempt, _) = session.begin().unwrap();
    let view = session.give_up(attempt, "Cancelled");
    assert_eq!(
        (name(&view), view.note.as_deref()),
        (Some("Ana Test"), Some("Cancelled"))
    );
}

#[test]
fn a_locked_or_broken_store_signs_nobody_in_and_works_again_later() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    sign_in(&mut restarted(&provider, &store), "ana");
    let kept = store.holds("refresh:test-ana");

    store.fails(Some(Problem::Locked));
    let mut session = restarted(&provider, &store);
    let view = session.view();
    assert_eq!(
        (view.kind, view.account, view.others),
        (Kind::Locked, None, vec![])
    );
    assert_eq!(session.sign_out().kind, Kind::Locked, "nothing was removed");
    store.fails(None);
    assert_eq!(name(&session.restore(Asking::MayAsk)), Some("Ana Test"));

    // It locks while the app runs. The service isn't asked, because its new token couldn't be kept.
    store.fails(Some(Problem::Locked));
    assert_eq!(session.confirm().kind, Kind::Locked);
    assert!(service.asked("refresh_token").is_empty());
    store.fails(None);
    session.restore(Asking::MayAsk);
    assert!(session.confirm().confirmed);
    assert_ne!(store.holds("refresh:test-ana"), kept);

    // Signing in without a store ends signed out, and the service forgets the token as well.
    session.sign_out();
    let revoked = service.asked("/o/revoke_token/").len();
    store.fails(Some(Problem::Unavailable("gone".into())));
    let view = sign_in(&mut session, "boris");
    assert_eq!((view.kind, view.account), (Kind::SignedOut, None));
    assert!(view.note.unwrap().contains("can’t be kept safely"));
    assert_eq!(service.asked("/o/revoke_token/").len(), revoked + 1);
    store.fails(None);
    assert!(store.names().is_empty());
    assert_eq!(sign_in(&mut session, "boris").kind, Kind::SignedIn);
}

#[test]
fn damaged_entries_are_removed_and_signing_in_works_again() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    store.put("accounts", "{");
    let mut session = restarted(&provider, &store);
    assert_eq!(session.view().kind, Kind::SignedOut);
    assert!(session.view().note.unwrap().contains("can’t be read"));
    assert!(store.names().is_empty());
    assert_eq!(sign_in(&mut session, "ana").kind, Kind::SignedIn);
}

#[test]
fn a_store_that_cant_be_opened_any_more_is_started_over() {
    let service = Service::start();
    let (provider, store) = (service.provider(), Double::default());
    sign_in(&mut restarted(&provider, &store), "ana");

    store.fails(Some(Problem::Damaged));
    let mut session = restarted(&provider, &store);
    assert_eq!(session.view().kind, Kind::SignedOut);
    assert!(session.view().note.unwrap().contains("can’t be read"));
    assert!(store.names().is_empty());
    assert_eq!(sign_in(&mut session, "ana").kind, Kind::SignedIn);
    assert_eq!(restarted(&provider, &store).view().kind, Kind::SignedIn);
}
