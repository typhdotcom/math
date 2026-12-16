{
  perSystem =
    { pkgs, config, ... }:
    {
      devShells.default = pkgs.mkShell {
        packages = [
          config.packages.math-docs
          config.packages.blueprint
          config.packages.verify
          pkgs.lychee
          (pkgs.python3.withPackages (ps: [ ps.markdown-it-py ]))
        ];
      };
    };
}
