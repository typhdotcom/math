# math

Tools for exploring and maintaining a collection of mathematics projects.

`math-docs` answers two questions when you open an unfamiliar Lean project.
What can you read from its README? Where does the mathematics live in the
source? It follows links between pages, lists library modules by their own
titles, and keeps links to Lean declarations pointing at their statements
as proofs move.

From this checkout, point it at a project directory.

```nu
nix run . -- list ../incomplete
nix run . -- modules ../incomplete
nix run . -- check ../incomplete
```

The [documentation guide](docs/documentation.md) covers writing a subject
page, refreshing declaration links, checking against a Lean build, and
using the tool from another flake.

Run `nix develop` for `math-docs` and its dependencies. `nix flake check`
checks this guide and runs the test suite. [Apache 2.0](LICENSE).
