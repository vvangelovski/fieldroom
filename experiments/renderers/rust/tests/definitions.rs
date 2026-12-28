//! The shared fixtures, which the Dart loader is tested with too.

use std::path::PathBuf;

use renderer_experiment::{Definition, Forms, FormsError};
use serde_json::Value;

fn fixture(name: &str) -> Vec<u8> {
    let folder = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../fixtures");
    if name == "E-oversized" {
        let mut value: Value = serde_json::from_slice(&fixture("B")).unwrap();
        value["title"] = "x".repeat(70_000).into();
        return value.to_string().into_bytes();
    }
    std::fs::read(folder.join(format!("{name}.json"))).unwrap()
}

#[test]
fn every_fixture_is_taken_or_refused_as_agreed() {
    let agreed: Value = serde_json::from_slice(&fixture("definitions")).unwrap();
    for (name, expected) in agreed["fixtures"].as_object().unwrap() {
        match Definition::parse(&fixture(name)) {
            Ok(definition) => {
                assert_eq!(expected["ok"], true, "{name}");
                let unsupported: Vec<_> = definition
                    .fields
                    .iter()
                    .filter(|field| !["text", "choice"].contains(&field.kind.as_str()))
                    .map(|field| field.key.as_str())
                    .collect();
                assert_eq!(
                    serde_json::json!(unsupported),
                    expected["unsupported"],
                    "{name}"
                );
            }
            Err(error) => assert_eq!(expected["error"], error.code(), "{name}: {error}"),
        }
    }
    for case in agreed["invalid"].as_array().unwrap() {
        let mut value: Value = serde_json::from_slice(&fixture("A")).unwrap();
        for (key, change) in case["change"].as_object().unwrap() {
            value[key] = change.clone();
        }
        let error = Definition::parse(value.to_string().as_bytes()).unwrap_err();
        assert_eq!(case["error"], error.code(), "{}: {error}", case["why"]);
    }
}

#[test]
fn an_unreachable_server_changes_nothing() {
    let folder = tempfile::tempdir().unwrap();
    // Port 1 is reserved, and nothing listens there.
    let forms = Forms::new(folder.path().join("forms"), "127.0.0.1:1".parse().unwrap());
    assert!(matches!(forms.refresh(), Err(FormsError::Unreachable(_))));
    assert!(forms.cached(None).unwrap().is_none());
}
