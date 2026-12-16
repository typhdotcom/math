{
  perSystem =
    {
      pkgs,
      config,
      lib,
      ...
    }:
    let
      archive =
        repo: rev: hash:
        pkgs.fetchurl {
          url = "https://codeload.github.com/${repo}/tar.gz/${rev}";
          name = "source.tar.gz";
          inherit hash;
        };
      blueprint =
        archive "leanprover/verso-blueprint" "3562ce452efa685fbe5ea7162f72b5f3bb43155c"
          "sha256-fug2ebhX7MyEtTusGN3rmxvqVI0sgwRT1aqp8KecRus=";
      runtime = pkgs.fetchurl {
        url = "https://github.com/leanprover/lean-vir/releases/download/v4.37.0-rc1/runtime-656c6c2f36e57e0b8ff40656aa9b402fa2b7643a.virres";
        hash = "sha256-7CsSA8F39M1wBpSwa18A31Z2kw4wxJXNhJvrTEb0fn0=";
      };
      deps = {
        rosetta =
          archive "ejgallego/rosetta" "806975db26df762543102445b8d38a244b05512d"
            "sha256-gNC9TKDFcUvNe8NaIamvtCEtS1yUbn2dTVP+sbs/bD0=";
        lean-vir =
          archive "leanprover/lean-vir" "656c6c2f36e57e0b8ff40656aa9b402fa2b7643a"
            "sha256-F6KSru6fGhEPpDU7g+t8+FKPxJeTOLqQ0loCmaM3AxI=";
        ProofWidgets4 =
          archive "leanprover-community/ProofWidgets4" "197b8bdfd8bbfea6dff6ac04170a710b231c3aaa"
            "sha256-T3is/veNv2SC5HBv1QL3HLOJQqx3jLnEI1K7Ach80ok=";
        subverso =
          archive "leanprover/subverso" "f9c40d40521bc71f0c33bff422d085dd86d359bd"
            "sha256-qwv3SAiy+VUG0xl4KgqTNSrbo9aYaBsiEICTfKGNYVE=";
        verso-slides =
          archive "leanprover/verso-slides" "ad0402e4d76c6efc8a397a3782ac4f652739264e"
            "sha256-hUnR9z1KK269jAT2jyHULB+cC4f3FhJ1q7w6OlTZElg=";
        verso =
          archive "leanprover/verso" "c0fce8ca212d6a33d010c3be09bec07dfa3b9ed4"
            "sha256-gcOL/vAr1k1HpEA5va8z8t+bqpky3yEjEhrdzcKjY80=";
        lean4-cli =
          archive "leanprover/lean4-cli" "c830de39b67d5d447d854a4e390fff9bb0a9c897"
            "sha256-1hoepFFlKGBKVBNClEW0245WabqzZjU1uufsBr+Gpp0=";
        illuminate =
          archive "leanprover/illuminate" "4e249858218b92b0fe8860eadfa59e97b0f37f2a"
            "sha256-VqREgNvL+N9wiCIMW6qb2NBbebEsliDfyZoKGBFE/JI=";
        plausible =
          archive "leanprover-community/plausible" "0d8633efc105d6b15b59a8103614ae0291ee8827"
            "sha256-KgJb/yIQGfdPWVA0UAtzL+H6+vlTycyqh0G/b6NQU+E=";
        md4lean =
          archive "acmepjz/md4lean" "31907cc18f48a95384f99cee5582c00fb39e0f67"
            "sha256-NyokhMgTweVhijQhfVkevTLXnLtx1d6zpu0NxMXTtpk=";
      };
      sources = pkgs.runCommand "blueprint-sources" { } ''
        mkdir -p $out/vbp
        tar xzf ${blueprint} --strip-components=1 -C $out/vbp
        ${lib.concatStrings (
          lib.mapAttrsToList (name: src: ''
            mkdir -p $out/deps/${name}
            tar xzf ${src} --strip-components=1 -C $out/deps/${name}
          '') deps
        )}
        cd $out
        cp vbp/lean-toolchain .
        cat > lakefile.toml <<'TOML'
        name = "Findings"
        [[require]]
        name = "VersoBlueprint"
        path = "vbp"
        [[lean_lib]]
        name = "Findings"
        TOML
        ${pkgs.jq}/bin/jq '.name="Findings" | .packages = [
          (.packages[] | {name,scope,configFile,manifestFile,
           dir:("deps/"+(.url|split("/")|last)+(if .subDir then ("/"+.subDir) else "" end)),
           type:"path", copy:false, inherited:true}),
          {name:"VersoBlueprint", dir:"vbp", scope:"", configFile:"lakefile.lean",
           manifestFile:"lake-manifest.json", type:"path", copy:false, inherited:false}
        ]' vbp/lake-manifest.json > lake-manifest.json
      '';
    in
    {
      packages.blueprint = pkgs.writeShellApplication {
        name = "math-blueprint";
        runtimeInputs = [
          config.packages.math-docs
          pkgs.elan
          pkgs.coreutils
        ];
        text = ''
          export MATH_BLUEPRINT_SOURCES=${sources}
          export VIR_RUNTIME_PACK=${runtime}
          exec math-docs blueprint "$@"
        '';
      };
    };
}
