//! The core stays free of whatever draws the screens, on every platform and with every feature.

use std::process::Command;

/// Names that a renderer, a window system or a mobile SDK would bring. Each stands for all crates
/// that start with it.
const FORBIDDEN: &[&str] = &[
    "nsh",
    "flutter",
    "allo-isolate",
    "gtk",
    "gdk",
    "winit",
    "wgpu",
    "ndk",
    "jni",
    "objc",
    "cocoa",
    "windows-ui",
    "fieldroom-nsh",
];

#[test]
fn the_core_depends_on_no_renderer() {
    let output = Command::new(env!("CARGO"))
        .args(["tree", "--locked", "--package", "fieldroom-core"])
        .args(["--all-features", "--target", "all", "--prefix", "none"])
        .args(["--format", "{p}"])
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let tree = String::from_utf8(output.stdout).unwrap();
    let names: Vec<_> = tree
        .lines()
        .filter_map(|line| line.split(' ').next())
        .collect();

    assert!(names.contains(&"rusqlite"), "that isn't our tree: {tree}");
    let found: Vec<_> = names
        .iter()
        .filter(|name| FORBIDDEN.iter().any(|bad| name.starts_with(bad)))
        .collect();
    assert!(found.is_empty(), "the core now depends on {found:?}");
}
