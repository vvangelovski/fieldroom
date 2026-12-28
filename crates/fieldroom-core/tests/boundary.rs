//! The core stays free of whatever draws the screens, on every platform and with every feature. And its portable part stays
//! free of whatever differs between platforms, because only Linux tests a change there before it's merged.

use std::{fs, path::Path, process::Command};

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

/// The names of all crates below the core.
fn tree(options: &[&str]) -> Vec<String> {
    let output = Command::new(env!("CARGO"))
        .args(["tree", "--locked", "--package", "fieldroom-core"])
        .args(["--target", "all", "--prefix", "none", "--format", "{p}"])
        .args(options)
        .current_dir(env!("CARGO_MANIFEST_DIR"))
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let tree = String::from_utf8(output.stdout).unwrap();
    tree.lines()
        .filter_map(|line| line.split(' ').next())
        .map(str::to_owned)
        .collect()
}

#[test]
fn the_core_depends_on_no_renderer() {
    let names = tree(&["--all-features"]);
    assert!(
        names.contains(&"rusqlite".to_owned()),
        "not our tree: {names:?}"
    );
    let found: Vec<_> = names
        .iter()
        .filter(|name| FORBIDDEN.iter().any(|bad| name.starts_with(bad)))
        .collect();
    assert!(found.is_empty(), "the core now depends on {found:?}");
}

/// What compiles C, or binds to a system.
fn is_native(name: &str) -> bool {
    name.ends_with("-sys")
        || ["cc", "cmake", "pkg-config", "bindgen", "libc", "rusqlite"].contains(&name)
}

#[test]
fn the_portable_part_depends_on_nothing_native() {
    let normal = ["--edges", "normal,build"];
    let with_store = tree(&normal);
    assert!(with_store.iter().any(|name| is_native(name)));
    let names = tree(&[&normal[..], &["--no-default-features"]].concat());
    assert!(
        names.contains(&"serde_json".to_owned()),
        "not our tree: {names:?}"
    );
    let found: Vec<_> = names.iter().filter(|name| is_native(name)).collect();
    assert!(
        found.is_empty(),
        "the portable part now depends on {found:?}"
    );
}

/// What would let code in `portable` differ between platforms although it compiles without the store.
fn platform_specific(source: &str) -> Vec<&'static str> {
    let code: String = source
        .replace("#[cfg(test)]", "")
        .replace(
            "#![cfg_attr(not(feature = \"store\"), allow(dead_code))]",
            "",
        )
        .lines()
        .filter(|line| !line.trim_start().starts_with("//"))
        .flat_map(|line| line.chars().filter(|c| !c.is_whitespace()))
        .collect();
    [
        "cfg",
        "std::",
        "externcrate",
        "extern\"",
        "#[path",
        "include!",
        "include_str!",
        "include_bytes!",
        "env!",
        "core::arch",
    ]
    .into_iter()
    .filter(|bad| code.contains(bad))
    .collect()
}

#[test]
fn the_portable_part_has_no_code_for_one_platform() {
    assert_eq!(platform_specific("#[cfg(test)]\nmod tests {}"), [""; 0]);
    for bad in [
        "#[cfg(target_os = \"macos\")]",
        "#[cfg_attr(unix, path = \"x.rs\")]",
        "if cfg!(windows) {}",
        "use std ::fs;",
        "extern crate std;",
        "#[path = \"../drafts.rs\"] mod drafts;",
        "include!(\"../drafts.rs\");",
    ] {
        assert!(!platform_specific(bad).is_empty(), "{bad}");
    }

    let folder = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/portable");
    let mut folders = vec![folder];
    let mut read = 0;
    while let Some(folder) = folders.pop() {
        for entry in fs::read_dir(folder).unwrap() {
            let entry = entry.unwrap();
            let (path, kind) = (entry.path(), entry.file_type().unwrap());
            assert!(!kind.is_symlink(), "{} is a link", path.display());
            if kind.is_dir() {
                folders.push(path);
                continue;
            }
            let found = platform_specific(&fs::read_to_string(&path).unwrap());
            assert!(found.is_empty(), "{} has {found:?}", path.display());
            read += 1;
        }
    }
    assert!(read > 1, "that isn't the portable part");
}
