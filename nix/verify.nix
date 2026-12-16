{
  perSystem =
    { pkgs, config, ... }:
    let
      archive =
        repo: rev: hash:
        pkgs.fetchurl {
          url = "https://codeload.github.com/${repo}/tar.gz/${rev}";
          name = "source.tar.gz";
          inherit hash;
        };
      comparator =
        archive "leanprover/comparator" "v4.35.0"
          "sha256-mYMf9lT06nlY+h7MXHl1mv8ouVQV1GnlSDhRJPPbfAY=";
      exporter =
        archive "leanprover/lean4export" "5a9a355dc6c5fd82b69058d433e2ae2e8dfbf8fe"
          "sha256-l9C2ytzgYdneMi0/CAJiSS/mv/33VZ3AygSVJA38sYw=";
      nanoda = pkgs.rustPlatform.buildRustPackage {
        pname = "nanoda";
        version = "0.4.33";
        src =
          archive "ammkrn/nanoda_lib" "7aa17cf6d5aca6a298db935f5a317076db2d1e25"
            "sha256-vq6m7jSvUwNqxG6H/Yyx2AQMzoUg/xqVioXlsJ2UORs=";
        cargoHash = "sha256-CMH2WOvzBCl3nNLiwlZoO5ISkhE0c7EXHYS+civFlo8=";
      };
      sources = pkgs.runCommand "comparator-sources" { } ''
        mkdir -p $out/{comparator,lean4export}
        tar xzf ${comparator} --strip-components=1 -C $out/comparator
        tar xzf ${exporter} --strip-components=1 -C $out/lean4export
        sed -i '/^scope =/d; s|^rev = .*|path = "../lean4export"|' $out/comparator/lakefile.toml
        # Json.Parser.anyCore acquired a depth argument in Lean 4.37.
        substituteInPlace $out/lean4export/Export/Parse.lean \
          --replace-fail "Json.Parser.anyCore.run line" "Json.parse line"
      '';
      landrun = pkgs.writeScript "comparator-landrun" ''
        #!${pkgs.nushell}/bin/nu --no-config-file
        def --wrapped main [...args: string] {
          # NixOS wraps Lake in a shell script. Run the underlying Lake binary.
          let lake = (which lake | first | get path)
          let bin = if ($"($lake).orig" | path exists) { $"($lake).orig" } else { $lake }
          let cmd = ($args | each { |a| if $a == "lake" { $bin } else { $a } })
          let loaders = ([$bin (which git | first | get path)] | each { |p|
            ^patchelf --print-interpreter $p | str trim
          } | uniq | each { |p| ["--rox" $p] } | flatten)
          ^landrun ...$loaders ...$cmd
        }
      '';
    in
    {
      packages.verify = pkgs.writeShellApplication {
        name = "math-verify";
        runtimeInputs = [
          config.packages.math-docs
          pkgs.elan
          pkgs.landrun
          pkgs.patchelf
          pkgs.which
          pkgs.git
          pkgs.coreutils
          nanoda
        ];
        text = ''
          export COMPARATOR_LANDRUN=${landrun}
          exec ${pkgs.nushell}/bin/nu --no-config-file ${./verify.nu} ${sources} "$@"
        '';
      };
    };
}
