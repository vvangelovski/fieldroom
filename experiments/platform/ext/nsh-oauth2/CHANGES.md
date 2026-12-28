# A copy, with changes

This is [nsh-oauth2](https://github.com/native-shell/nsh-oauth2) 0.3.0 at `f27f541`, Apache-2.0, see `LICENSE-APACHE`. Its release wants `nsh-core`
0.9, and Fieldroom pins 0.11.1. What we changed on 28 December 2026:

- `Cargo.toml` asks for NSH 0.11.1, is a workspace of its own and can't be published.
- What the crate exported to TSX is gone (`#[native_module]`, `OAuth2`, `OpenAuthSessionOptions`). With it a screen could have opened a
  sign-in and read the address that comes back, with the code in it. Only our Rust code uses the crate.

Take a release instead as soon as there's one for our NSH. Then the second point needs another answer.
