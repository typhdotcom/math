# Documentation across projects

Open the README with what the project studies, what it has established
and the setting in which that holds. In an exploration, explain the
question and what the current formalization lets someone investigate.
The first paragraph also represents the whole project in the catalogue.

Give readers the names they would search for. Someone looking for
Solovay’s completeness theorem should be able to find it from a README
even if the comparator challenge checks a particular decision procedure.
Link the subject guide where the reader can learn how the results fit
together. A few links to the main source directories can explain where
to start reading the implementation.

## Brief for a curation pass

> Curate this checkout for someone who might use its mathematics. Read
> the current proofs and experiments before trusting the existing pitch.
> Which branches would a reader miss if they saw only the opening example
> and the challenge statements? Compare the README with the library’s
> imports, major theorems and live questions. Restore missing routes and
> name the hypotheses that change the scope of the results.
>
> Read the assembled README and catalogue on their own. Can someone tell
> what the project is, find a result by its usual name and locate the code
> behind it? Check each compressed example against the theorem. If it
> compares two statements, did both survive the edit? Distinguish a
> deduction from a checked claim or an open question.
>
> Read the old account once more for a motive, counterexample or failed
> approach worth keeping. Remove superseded accounts and refresh generated
> material from its source. Try the published commands in a clean checkout.
> Fix missing dependencies in the build configuration.
> Report what you actually tried and what remains uncertain.

When delegating subjects, ask each reader to bring back the proposed
opening and the evidence that most changed it. One editor reads across
subjects and decides which arguments and introductions still earn their
space in the assembled project.

## Test the reader's build

Start from tracked files in a new directory, away from sibling projects.
Run the exact commands in the README from a fresh shell. A custom path,
a populated build directory or a local export can hide an undeclared
dependency. Put tools in the development environment and library sources
and revisions in the package configuration and lockfile. Repeat the test
after the fix. The reader should be able to leave tracked files unchanged.

Keep the distinction between building a proof, inspecting its axioms
and comparing it to an independent statement. Give the shortest tested
route to each advertised result. Put instructions specific to an audit
or experiment on the page that uses them.

## Browse the collection

Run `nix develop` in `math` to put the tools on your path. From a directory
of projects, scan the working copies there. The catalogue reads visible
subdirectories with a `lakefile.toml` or `lakefile.lean`, one level deep.
It skips symlinked projects. No registration, commit or build is needed.

```nu
math-docs catalogue .
math-docs catalogue . --json | from json | where reachable == false
math-docs catalogue . --json | from json | where { |page| 'droste/README.md' in $page.links }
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
math-docs catalogue . --json | save $snapshot
math-docs catalogue . --check $snapshot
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

## Publish findings from Blueprint

In a project with `docs/Blueprint.lean`, edit the chapter to change a
marked paragraph. The surrounding argument, examples and links live in
the Markdown page. Read `docs/findings.json` to find the page for a result
or follow a question back to the definitions it concerns.

```nu
open docs/findings.json | get findings.monomial
math-blueprint --update
math-blueprint
```

The runner uses the project's existing Lean build. Build every module
the chapter imports first, including `lake build Headlines` if applicable.
Use a trusted checkout. The runner executes the chapter in a separate
Lake project cached under `math-blueprint` in the user cache. This adapter
targets Lean 4.37.0-rc1. Blueprint stays outside the proof dependencies.

To start a chapter, use pege's `docs/Blueprint.lean` as a model. Import
the modules that supply the evidence and use the Lake package name for
the Blueprint project. Give each finding a stable label. For example, in a
`#docs (Manual)` block,

```lean
:::theorem "graph" (lean := "Pege.Central.price_three_four_twelve")
On one graph the smallest orbits modulo 3, 4 and 12 have sizes 3, 4 and 6.
:::
```

Place the paragraph once in the README or a subject page. Use a single
paragraph of prose that reads as Markdown. Keep links outside the markers.
Cite each supporting declaration on that page with its qualified name.

```markdown
<!-- finding:graph -->

<!-- /finding -->

[Orbit sizes](Pege/ChoiceCatalysis.lean "lean:Pege.Central.price_three_four_twelve")
```

`--update` replaces everything between the markers and writes the index.
Run the project's formatter afterwards. The publisher checks the
whole project before writing. Each comparator theorem needs a finding
backed by its solution. A theorem needs a complete proof and a definition
needs an implementation. For a deduction without its own proof, use
`:::corollary` with `(uses := "graph, quantum")`. A question can start
with just `:::proposition "label" (tags := "question")`.

In the index, `uses` records the premises named by the author. `direct`
comes from direct references between the selected Lean declarations,
including references in their types. Neither gives the full proof tree.

Ordinary `math-docs check` detects edits to the chapter, published prose,
placement or index offline. Rebuild and run `math-blueprint` to reassess the
evidence after changes to proofs. A completed proof alone says little
about the accuracy of a paraphrase. For a stronger check, pege uses
`Realizations.Authoring.expectNative` to require the exact three minima.
A proof of a strict saving alone would leave that finding unfinished.

## Derive the README reading list

Place this pair of comments where the reader needs the subject guides.
The list between them belongs to the publisher. A finding can live
entirely on a subject page.

```markdown
<!-- subjects -->

<!-- /subjects -->
```

The list includes every subject with a comparator solution and every
subject connected directly to a finding in the README. Both directions
count. In pege, the character-root proof uses the graph result, the
quantum argument cites it as a premise, and hyperfocal splitting has
its own challenge. Each page appears once, in path order, with links
to the corresponding challenge statements where applicable.

The preview uses the subject's title and opening paragraph, just like
the catalogue. When a page covers several results, introduce the subject
in that paragraph and put the narrower finding below it. The publisher
checks the routes it can derive. It cannot tell which mathematics the
reader would miss by following only those routes.

Use ordinary links for other reasons to keep reading. In pege a change
in the statement of a theorem leads to the axiom audit. A
subject several steps into an argument can be reached from its premise.
If an edit removes the last route to a page, the update stops before
writing. The complete map is available through `math-docs list`.

Run `math-docs update` after moving an unchanged finding or editing a
page's title or introduction. It checks the saved evidence and prose,
then updates page locations and the reading list offline. Chapter edits
go through `math-blueprint --update`, which refreshes both
the findings and the list in one pass.

## Verify headline theorems

A subject can have any number of headline results, including none. The
whole project shares one [comparator](https://github.com/leanprover/comparator)
configuration. Run these from the project root.

```nu
math-docs update
math-verify
```

To add a result, state it in `comparator/Challenge.lean` and leave its
proof as `sorry`. Readers have to trust the imports of that file. Use
Mathlib alone when it supplies the vocabulary. For a theorem about a
project's own formal system, identify the definitions it relies on and
keep the modules proving the result out of the challenge.
In `comparator/Solution.lean`, give
the same statement under the same qualified name and prove it from the
library. The modules build separately. Link the claim on the page where
you explain it, for example in `docs/hyperfocal-splitting.md`.

```markdown
[Challenge statement](../comparator/Challenge.lean "lean:Headline.hyperfocal_splitting")
```

`update` derives the theorem list in `comparator/config.json` and the
`#print axioms` commands in `comparator/axiom-audit.lean` from the challenge.
You can link to both files before the first run. The link check sees
the proposed files together before the update writes them.
Use ordinary named `theorem` or `lemma` declarations. Both `check` and
`update` report unmatched names and statements without a citation.

For the first result, also supply project metadata in
`comparator/formalization.yaml` and expose the two modules to Lake.
The tooling checks for the metadata file and leaves its contents to the
project. In `lakefile.toml` the library can be as small as

```toml
[[lean_lib]]
name = "Headlines"
roots = ["comparator.Challenge", "comparator.Solution"]
```

Build `lake build Headlines` before `check --built` if this library is
outside the default targets.

`math-verify` checks the documentation, then runs
`lake comparator --config comparator/config.json` with the project's
Lean toolchain. A reader can run that Lake command directly. It compares
the statements, checks the proofs with Lean and nanoda, and permits
`propext`, `Classical.choice` and `Quot.sound`. Read the challenge to
judge whether it expresses the intended claim.

The command uses the comparator bundled with Lean 4.37.0-rc1 on Linux.
For independent verification, start without a `.lake` directory and
review the trust assumptions in `lake help comparator`.

## Use from a flake

Add the public input to the project's `flake.nix`. Keep math's own Nixpkgs
pin so projects using the same tools can reuse the Blueprint build.

```nix
inputs.math.url = "github:typhdotcom/math";
```

In the project's flake-parts module, include the tools in its development
shell and check the tracked pages without a Lean build.

```nix
{ inputs, self, ... }:
{
  perSystem = { pkgs, system, ... }:
    let math = inputs.math.packages.${system};
    in {
      devShells.default = pkgs.mkShell {
        packages = [ math.math-docs math.blueprint math.verify ];
      };
      checks.docs = pkgs.runCommand "check-docs" { } ''
        ${math.math-docs}/bin/math-docs check ${self}
        touch "$out"
      '';
    };
}
```

Run `nix flake lock` once and commit the lockfile. To take a newer version
of the tools, run `nix flake update math` and `nix flake check`. Editing
the project's documentation requires no change to the pin.

The Markdown link handling and its test cases are adapted from
`incomplete/nix/lean-anchors.py` and `incomplete/nix/lean-anchors-test.py`.
