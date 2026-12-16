# Documentation across projects

Start with the finding or question that makes the project worth opening.
Someone who stops at the README should still come away with the point.
When a subject deserves its own account, give it a page under `docs/` and
link to it where the reader would want the detail. A subject can start
with an observation and a question, long before there is a theorem.

## Browse the collection

From `math`, scan the working copies beside it. The catalogue reads visible
subdirectories with a `lakefile.toml` or `lakefile.lean`, one level deep.
It skips symlinked projects. No registration, commit or build is needed.

```nu
math-docs catalogue ..
math-docs catalogue .. --json | from json | where reachable == false
math-docs catalogue .. --json | from json | where { |page| 'droste/README.md' in $page.links }
```

The preview uses the first top-level paragraph before any subheading.
JSON includes the full paragraph as plain text in `lead`, the project
directory name in `project` and the page fields below. Paths and links
are relative to the workspace. A link to a sibling counts as a citation
in the catalogue. Reachability always starts at the page's own project
README and stays inside that project.

For a saved copy, compare the entries with a fresh scan.

```nu
let snapshot = ($nu.temp-path | path join math-catalogue.json)
math-docs catalogue .. --json | save $snapshot
math-docs catalogue .. --check $snapshot
```

`--check` lists added, removed and changed pages and exits nonzero on a
difference. Edits to a proof or later prose leave the catalogue current
when the indexed fields stay the same. This tells you whether the saved
view matches local pages. Assessing whether those pages still describe
the mathematics takes a review.

## Find a page or a module

Run these in the project, or pass its directory as the last argument.

```nu
math-docs list
math-docs modules
math-docs list --json | from json | where reachable == false
math-docs modules --json | from json | where module =~ 'Modal'
```

`list` starts at `README.md` and shows every visible Markdown page under
`docs/`, including any that a reader cannot reach. Links can go through
other pages. A link to a directory leads to its `README.md`. A filename in
a code span supplies no route. The JSON records include each page's title,
path, outgoing page links and reachability.

Research logs and evidence can stay alongside the work they document.
Links to them are checked, but files outside the reading path do not
become part of the catalogue by being cited. Hidden paths, `AGENTS.md`,
`CLAUDE.md` and `REVIEW.md` are outside the catalogue.

`modules` reads the library roots in `lakefile.toml` and looks for a title
in each source file's first `/-!` block. It lists conventional module trees
including untitled files, without building or loading dependencies. This
is a source inventory. Custom Lake globs and generated modules can make
the build differ.

## Cite a result

Write a normal Markdown link to a Lean file, with the declaration in
backticks or a `lean:` title. Use paths relative to the page.

```markdown
[`Incomplete.second_incompleteness`](../Incomplete/Obj/Second.lean)
[the second theorem](../Incomplete/Obj/Second.lean "lean:Incomplete.second_incompleteness")
```

`math-docs update` fills in the GitHub line range of the signature, such
as `#L225-L228`. It refreshes these ranges across all maintained pages
after validation succeeds. Run the project's Markdown formatter afterwards
if the links occur in aligned tables.

Use a qualified name when possible. An exact match wins, then a unique
suffix within the file. Keep declaration links inline on one line. A
plain file link like `[Proof](Proof.lean)` stays a file link. Handwritten
line links without a symbol, reference definitions with line ranges and
HTML line links cannot be refreshed reliably and are reported.

## Check the project

```nu
math-docs check
lake build
math-docs check --built
```

The first check works on a source checkout. It verifies reachability,
checks signature spans with a source scanner and runs Lychee offline for
local files and heading fragments. Neither check edits pages. Use
`update` to fix stale line numbers. If a declaration moved to another
file, change the link's path first.

`--built` also checks each linked name and its starting line against Lean's
declaration ranges under `.lake/build/lib/lean`. It requires the standard
Lake output location and rejects missing metadata and files older than
their source. Build first because timestamps alone cannot establish that
the build is current. The source scanner estimates the end of the signature
and can miss nonstandard syntax or macro-generated declarations. Neither
mode checks the mathematical claim in the surrounding prose.

## Use from a flake

The package is `packages.x86_64-linux.math-docs`. With the math flake as
an input named `math`, a flake-parts project can put the tool in its
shell and check its tracked source without a Lean build.

```nix
{ inputs, self, ... }:
{
  perSystem = { pkgs, system, ... }:
    let docs = inputs.math.packages.${system}.math-docs;
    in {
      devShells.default = pkgs.mkShell { packages = [ docs ]; };
      checks.docs = pkgs.runCommand "check-docs" { } ''
        ${docs}/bin/math-docs check ${self}
        touch "$out"
      '';
    };
}
```

The Markdown link handling and its test cases are adapted from
`incomplete/nix/lean-anchors.py` and `incomplete/nix/lean-anchors-test.py`.
