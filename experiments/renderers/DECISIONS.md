# Decisions made on the way

Short, in order. The report has the results.

1. **Based on the pull request's head, 301461d**, in a pull request of its own on top of it. `fieldroom-core` is used by path and not changed.
2. **The draft's answers carry an envelope**: revision, operation version, values, and the answers that a new version replaced. The core stores
   any JSON, so it needed no change. Answers without an envelope are from Milestone 0 and count as version 1.
3. **flutter_rust_bridge, not a C interface of our own.** It worked. Its build hooks replace cargokit, which 2.13 no longer needs.
4. **A save is put in the core's queue by a synchronous call** and only its end is awaited. The bridge's default runs every call on a pool of
   threads, which could change the order of two saves before the core sees them.
5. **Observing is split in three calls**: make, listen, cancel. The generator drops the return value of a function that takes a stream, and
   dropping the core's `Observation` ends it.
6. **One Drift statement for the answers and their version**, one queue for the order of saves, `synchronous = FULL` and `fullfsync` as in the core.
   Drift's own watch does the subscription.
7. **C's errors leave out the statement and its values.** Drift's texts would show what somebody typed.
8. **Nothing is saved before what's stored was read.** In Milestone 0's screen, typing before that saves a draft without the older answers. All
   three clients of the experiment wait. The original example is unchanged.
9. **A form that arrives while a text is being composed waits** until the input method is done.
10. **The Flutter apps aren't sandboxed on macOS**, because NSH's aren't. Android's backup is off in all three.
11. **On Linux the Flutter apps are pressed through their accessibility actions.** Asked where a control is, Flutter 3.50.4 asks itself over D-Bus and hangs
    for seconds.
12. **R12 has a result of its own, "gap"**: the screen reached what ADR 0005 keeps from it. That's not a broken scenario and not a pass.
