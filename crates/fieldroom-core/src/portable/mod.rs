//! What the core decides from its arguments alone, the same on every platform.
//!
//! A change here is only tested on Linux before it's merged, so nothing in this folder may depend on where it runs.
//! Without the feature `store` there's no `std`, and a file, a thread, a clock or SQLite doesn't compile.
//! `tests/boundary.rs` refuses what the compiler can't: code for one platform, and a file from elsewhere.

// Without the store nothing calls some of this. The tests still do.
#![cfg_attr(not(feature = "store"), allow(dead_code))]

pub(crate) mod draft;
