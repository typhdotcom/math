def verify [] {
    ^math-docs check
    let bin = (^elan which lean | str trim | path dirname)
    $env.PATH = ($env.PATH | prepend $bin)
    ^lake comparator --config comparator/config.json
}

# Check the headline statements with Lean and Nanoda.
def main [
    project: path = "."
    --clean # Start with no .lake in a temporary copy of the working sources
] {
    cd $project
    if not $clean {
        verify
        return
    }

    let files = (^rg --files --hidden --null --no-require-git --no-ignore-parent
        --no-ignore-global -g '!.git' -g '!.jj' -g '!.devenv' -g '!.direnv' -g '!.lake'
        | split row (char nul) | where $it != "")
    let work = ^mktemp -d -t math-verify.XXXXXXXX | str trim
    try {
        for batch in ($files | chunks 256) {
            ^cp --parents -t $work -- ...$batch
        }
        do {
            cd $work
            $env.LAKE_ARTIFACT_CACHE = "false"
            $env.LAKE_CACHE_DIR = ""
            verify
        }
    } finally {
        rm -r $work
    }
}
