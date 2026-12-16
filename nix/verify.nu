def main [sources: path, project: path = "."] {
    cd $project
    let config = "comparator/config.json"
    if not ($config | path exists) { error make {msg: $"Missing ($config)"} }
    ^math-docs check

    let lean = (^elan which lean | str trim | path dirname)
    $env.PATH = ($env.PATH | prepend $lean)
    let cache = ($nu.cache-dir | path dirname | path join math-verify)
    let key = ([$sources $lean (^lean --githash)] | str join | hash sha256)
    let tools = ($cache | path join $key)
    if not ($tools | path exists) {
        mkdir $cache
        let tmp = (^mktemp -d -p $cache | str trim)
        ^cp -r $"($sources)/." $tmp
        ^chmod -R u+w $tmp
        do {
            cd ($tmp | path join comparator)
            ^lake update
            ^lake build comparator lean4export
        }
        ^mv -T $tmp $tools
    }
    $env.COMPARATOR_LEAN4EXPORT = ($tools | path join lean4export .lake build bin lean4export)
    let comparator = ($tools | path join comparator .lake build bin comparator)
    ^lake env $comparator $config
}
