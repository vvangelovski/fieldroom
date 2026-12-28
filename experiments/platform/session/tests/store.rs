//! The system's own store, with made-up secrets under an id of our own. Each test removes what it wrote.
//!
//! On Linux it needs a Secret Service, on macOS the login keychain of whoever runs it.

use session_experiment::{Asking, Secret, Secrets, SystemStore};

#[test]
fn an_entry_is_kept_replaced_and_removed() {
    let service = format!("org.fieldroom.gates.test-{}", std::process::id());
    let store = SystemStore::new(&service);
    let read = |name| store.read(name, Asking::Quietly).unwrap();
    assert_eq!(read("one"), None);
    store.delete("one", Asking::Quietly).unwrap();

    let write = |name, value| store.write(name, &Secret::new(value), Asking::Quietly);
    write("one", "a disposable value").unwrap();
    write("two", "another").unwrap();
    write("one", "its replacement, ünïcode").unwrap();
    // Opened again, as after a restart.
    let again = SystemStore::new(&service);
    let found = again.read("one", Asking::Quietly).unwrap();
    assert_eq!(found, Some(Secret::new("its replacement, ünïcode")));
    // Another app's entries aren't ours.
    let other = SystemStore::new(format!("{service}-other"));
    assert_eq!(other.read("one", Asking::Quietly).unwrap(), None);

    store.delete("one", Asking::Quietly).unwrap();
    assert_eq!(read("one"), None);
    assert_eq!(read("two"), Some(Secret::new("another")));
    store.delete("two", Asking::Quietly).unwrap();
    assert_eq!(read("two"), None);
}
