{
  self,
  lib,
  ...
}:
{
  perSystem =
    { pkgs, ... }:
    let
      python = pkgs.python3.withPackages (ps: [ ps.markdown-it-py ]);
      source = lib.fileset.toSource {
        root = ../.;
        fileset = ../mathdocs;
      };
      docs = pkgs.writeShellApplication {
        name = "math-docs";
        runtimeInputs = [
          pkgs.lychee
          pkgs.elan
          pkgs.git
          pkgs.coreutils
        ];
        text = ''
          export SSL_CERT_FILE="${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt"
          export PYTHONPATH="${source}"
          exec ${python}/bin/python3 -BP -m mathdocs "$@"
        '';
      };
    in
    {
      packages = {
        default = docs;
        math-docs = docs;
      };
      checks = {
        docs = pkgs.runCommand "math-docs-check" { } ''
          ${lib.getExe docs} check ${self}
          touch "$out"
        '';
        docs-tests =
          pkgs.runCommand "math-docs-tests"
            {
              nativeBuildInputs = [
                python
                pkgs.lychee
              ];
              SSL_CERT_FILE = "${pkgs.cacert}/etc/ssl/certs/ca-bundle.crt";
            }
            ''
              cd ${self}
              python3 -B -m unittest discover -s tests
              touch "$out"
            '';
      };
    };
}
