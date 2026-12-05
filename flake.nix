{
  description = "Anki reviews in the Catppuccin Quickshell bar (plugin + helper)";

  inputs = {
    catppuccin-bar.url = "git+ssh://git@github.com/fdABB-Gym-Samuel/qsbar";
    nixpkgs.follows = "catppuccin-bar/nixpkgs";
  };

  outputs = { self, nixpkgs, catppuccin-bar }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f {
        inherit system;
        pkgs = import nixpkgs { inherit system; };
      });

      # Python with Anki's own library (nixpkgs' `anki`, lib output) on the path.
      pythonFor = pkgs: extra: pkgs.python3.withPackages (ps: pkgs.anki.dependencies ++ extra ps);
      pythonPathFor = pkgs: "${pkgs.anki.lib}/${pkgs.python3.sitePackages}";

      # The HSKStory HSK 1 deck (HSK 3.0, 2026; CC BY-SA 4.0), used by the tests only.
      testDeckFor = pkgs: pkgs.fetchurl {
        url = "https://audio.hskstory.com/downloads/anki/hskstory-hsk1-anki-v11.apkg";
        hash = "sha256-N0qRlQZXlrBSka9PYodijbMkKwyTl13tOcf5jveZa60=";
      };
    in
    {
      packages = forAllSystems ({ pkgs, ... }: rec {
        # `anki-bar login|serve`
        helper = pkgs.writeShellScriptBin "anki-bar" ''
          export PYTHONPATH=${pythonPathFor pkgs}:${./helper}''${PYTHONPATH:+:$PYTHONPATH}
          exec ${pythonFor pkgs (_: [ ])}/bin/python3 -m anki_bar "$@"
        '';
      });

      checks = forAllSystems ({ pkgs, ... }: {
        pytest = pkgs.runCommand "anki-bar-pytest" {
          nativeBuildInputs = [ (pythonFor pkgs (ps: [ ps.pytest ])) ];
          ANKI_BAR_TEST_DECK = testDeckFor pkgs;
        } ''
          export HOME=$TMPDIR
          export PYTHONPATH=${pythonPathFor pkgs}:${./helper}
          cd ${./helper}
          python3 -m pytest -q -p no:cacheprovider tests
          touch $out
        '';
      });

      devShells = forAllSystems ({ pkgs, ... }: {
        default = pkgs.mkShell {
          packages = [ (pythonFor pkgs (ps: [ ps.pytest ])) ];
          ANKI_BAR_TEST_DECK = testDeckFor pkgs;
          shellHook = ''
            export PYTHONPATH=${pythonPathFor pkgs}:$PWD/helper''${PYTHONPATH:+:$PYTHONPATH}
          '';
        };
      });
    };
}
