{
  perSystem =
    { pkgs, config, ... }:
    {
      devShells.default = pkgs.mkShell {
        packages = [
          config.packages.math-docs
          pkgs.lychee
          (pkgs.python3.withPackages (ps: [ ps.markdown-it-py ]))
        ];
      };
    };
}
