# 4. Subscriptions are a callback and a stop function

Accepted, 28 December 2026.

## Context

The design's `observe_jobs()` "returns local view state and emits committed changes", and asks to verify delivery and
disposal in NSH before the signatures are frozen. NSH offers two ways to push values from Rust to a screen: a signal
that Rust updates, or a callback.

## Decision

`observe…(…, listener)` calls the listener with the state now, then after each commit. It returns a function that
stops it. NSH also calls that when the component that subscribed goes, so a screen can't forget it.

## Why

- A signal from Rust is let go of only after TSX dropped it and Rust changed its value twice more. An idle store would
  hold on to the screens of a whole day. The exit test asks for a clean unsubscribe, and this isn't one.
- The first state comes through the same channel as the changes. If it were returned, a commit in between could be lost.

## Consequences

- An update that's already on its way when the subscription stops may still be sent. NSH doesn't run the callback of a
  component that's gone.
- A listener that also edits what it observes has to ignore the echo of its own saves, as the inspection form does.
- Each subscription is a task that never ends by itself. The function that marks such a task as idle is private to
  NSH's own crates, so tests have to wait for a text, not for the app to become quiet.
