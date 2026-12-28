//! Fieldroom's device-side core: what a device keeps, and how screens hear about it.
//!
//! This crate has no NSH types. A user interface reaches it through an adapter, such as
//! `fieldroom-nsh`.
//!
//! Milestone 0 only stores drafts. The outgoing commands, receipts and synchronization of the
//! design come later, once this is shown to work on the first two platforms.

//!
//! What decides something without a disk, a thread or a clock belongs in `portable`. It's all that's left without the
//! feature `store`, and then this crate has no `std`. So Linux alone can check it, for every platform.

#![cfg_attr(not(feature = "store"), no_std)]

extern crate alloc;

#[cfg(feature = "store")]
mod drafts;
mod portable;
#[cfg(feature = "store")]
mod schema;

#[cfg(feature = "store")]
pub use drafts::{DraftStore, DraftUpdate, Observation};
pub use portable::draft::{Draft, StoreError};
