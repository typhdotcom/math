{
  perSystem =
    { pkgs, config, ... }:
    {
      packages.verify = pkgs.writeShellApplication {
        name = "math-verify";
        runtimeInputs = [
          config.packages.math-docs
          pkgs.elan
          pkgs.bubblewrap
          pkgs.coreutils
          pkgs.git
          pkgs.ripgrep
        ];
        text = ''
          exec ${pkgs.nushell}/bin/nu --no-config-file ${./verify.nu} "$@"
        '';
      };
    };
}
