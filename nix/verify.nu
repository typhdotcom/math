def main [project: path = "."] {
    cd $project
    ^math-docs check
    let bin = (^elan which lean | str trim | path dirname)
    $env.PATH = ($env.PATH | prepend $bin)
    ^lake comparator --config comparator/config.json
}
