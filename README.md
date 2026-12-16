# math

Tools for exploring and maintaining a collection of mathematics projects.

Run `nix develop github:typhdotcom/math` on x86-64 Linux to put the tools
on your path. From a directory of Lean projects, browse the collection.

```nu
math-docs catalogue .
```

Each entry comes from the opening of a project's README or one of its
documentation pages. Edit the page in its own project and the next scan
picks up the change.

From a project root, follow reading routes from the README, find library
modules by their titles and check links to Lean declarations as proofs move.

```nu
math-docs list
math-docs modules
math-docs check
```

For projects with a comparator challenge, run `math-verify` to check all
the headline theorems together.

In a project with a Blueprint chapter, the README can introduce the
subjects connected to its opening findings and link straight to the
headline statements. Edit a subject's own opening and refresh the
[reading list](docs/documentation.md#derive-the-readme-reading-list)
offline. After a full build, check the chapter against Lean.

```nu
math-docs update
math-blueprint
```

The [curation brief](docs/documentation.md#brief-for-a-curation-pass)
can be given to an agent reviewing a project.
The [documentation guide](docs/documentation.md) covers querying the
catalogue, writing a subject page, refreshing declaration links, checking
against a Lean build, verifying headlines and using the tool from another
flake.

`nix flake check` checks the guide and runs the test suite.
[Apache 2.0](LICENSE).
