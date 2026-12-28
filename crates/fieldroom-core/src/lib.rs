//! Fieldroom's device-side core: what a device keeps, and how screens hear about it.
//!
//! This crate has no NSH types. A user interface reaches it through an adapter, such as
//! `fieldroom-nsh`.
//!
//! Milestone 0 only stores drafts. The outgoing commands, receipts and synchronization of the
//! design come later, once this is shown to work on the first two platforms.

mod drafts;
mod schema;

pub use drafts::{Draft, DraftStore, DraftUpdate, Observation, StoreError};
