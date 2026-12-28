//! The part of the renderer comparison that candidates A and B share. It's an experiment: nothing
//! in Fieldroom uses it, and it isn't the protocol that Fieldroom will have.
//!
//! Drafts are not here. They stay in `fieldroom-core`, unchanged.

mod commands;
mod definition;
mod experiment;
mod forms;
mod http;

pub use commands::{Command, CommandQueue, Outcome, QueueError, Queued};
pub use definition::{Choice, Definition, DefinitionError, Field, MAX_BYTES};
pub use experiment::Experiment;
pub use forms::{Forms, FormsError};
