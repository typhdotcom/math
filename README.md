# math

Tools for exploring and maintaining a collection of mathematics projects.

Browse the Lean projects beside this checkout. Each entry comes from the
opening of a project's README or one of its documentation pages. Edit the
page in its own project and the next scan picks up the change.

```nu
nix run . -- catalogue ..
```

Within a project, follow reading routes from the README, find library
modules by their titles and check links to Lean declarations as proofs move.

```nu
nix run . -- list ../incomplete
nix run . -- modules ../incomplete
nix run . -- check ../incomplete
```

Run one comparator check for a project's headline theorems. In a prepared
Lean checkout such as `pege`, the subject pages link to statements in a
shared challenge module.

```nu
nix run .#verify -- ../pege
```

The [documentation guide](docs/documentation.md) covers querying the
catalogue, writing a subject page, refreshing declaration links, checking
against a Lean build, verifying headlines and using the tool from another
flake.

Run `nix develop` for `math-docs` and its dependencies. `nix flake check`
checks this guide and runs the test suite. [Apache 2.0](LICENSE).
