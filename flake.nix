{
  description = "Audit the dependencies a pull request adds for phantom packages, typosquats and newborn names on npm and PyPI";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs =
    { self, nixpkgs }:
    let
      forAllSystems = nixpkgs.lib.genAttrs nixpkgs.lib.systems.flakeExposed;
    in
    {
      packages = forAllSystems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
        in
        {
          default = pkgs.python3Packages.buildPythonApplication (finalAttrs: {
            pname = "phantomdep-pr-gate";
            version = "0.3.1";
            pyproject = true;

            src = pkgs.fetchPypi {
              pname = "phantomdep_pr_gate";
              inherit (finalAttrs) version;
              hash = "sha256-aHRsdck5MBSyqBmVYTOQDjpgpLdU6AdHEoY1Xl2zmT8=";
            };

            build-system = with pkgs.python3Packages; [ setuptools ];

            pythonImportsCheck = [ "phantomdep" ];

            doInstallCheck = true;

            installCheckPhase = ''
              runHook preInstallCheck

              $out/bin/phantomdep --help > /dev/null

              runHook postInstallCheck
            '';

            meta = {
              description = "Audit the dependencies a pull request adds for phantom packages, typosquats and newborn names on npm and PyPI";
              homepage = "https://github.com/RakTikoo/phantomdep-pr-gate";
              license = pkgs.lib.licenses.mit;
              mainProgram = "phantomdep";
            };
          });
        }
      );

      apps = forAllSystems (system: {
        default = {
          type = "app";
          program = "${self.packages.${system}.default}/bin/phantomdep";
          meta = {
            description = "Audit the dependencies a pull request adds for phantom packages, typosquats and newborn names on npm and PyPI";
          };
        };
      });
    };
}
