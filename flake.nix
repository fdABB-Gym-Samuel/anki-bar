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
        # The bar plugin: add it to programs.catppuccinBar.plugins.
        # qtModules: videos in the Media tab need Qt Multimedia, which Quickshell isn't built with; the bar
        # takes it from its own nixpkgs (set in the metadata directly: works with bars from before mkPlugin
        # took it too).
        default = (catppuccin-bar.lib.mkPlugin pkgs {
          pname = "anki-bar";
          version = "0.1.0";
          src = ./qml;
          id = "anki";
          qmlModule = "AnkiBar";
          barItems.default = "AnkiPill.qml";
          tiles.default = "AnkiTile.qml";
          root = "AnkiRoot.qml";
          runtimeInputs = [ helper pkgs.pipewire ];
        }).overrideAttrs (old: {
          passthru = old.passthru // {
            catppuccinBarPlugin = old.passthru.catppuccinBarPlugin // { qtModules = [ "qtmultimedia" ]; };
          };
        });

        # Tests: a data dir whose collection already holds the HSKStory deck.
        seeded-data = pkgs.runCommand "anki-bar-seeded-data" {
          nativeBuildInputs = [ (pythonFor pkgs (_: [ ])) ];
        } ''
          export HOME=$TMPDIR
          mkdir -p $out
          PYTHONPATH=${pythonPathFor pkgs} python3 - <<'PY'
          import os
          from anki.collection import Collection, ImportAnkiPackageRequest
          from anki.import_export_pb2 import ImportAnkiPackageOptions
          col = Collection(os.environ["out"] + "/collection.anki2")
          col.import_anki_package(ImportAnkiPackageRequest(
              package_path="${testDeckFor pkgs}",
              options=ImportAnkiPackageOptions(with_scheduling=False)))
          col.close()
          PY
        '';

        # `anki-bar login|serve`
        helper = pkgs.writeShellScriptBin "anki-bar" ''
          export PYTHONPATH=${pythonPathFor pkgs}:${./helper}''${PYTHONPATH:+:$PYTHONPATH}
          exec ${pythonFor pkgs (_: [ ])}/bin/python3 -m anki_bar "$@"
        '';
      });

      # `nix run <this flake> -- login`
      apps = forAllSystems ({ system, ... }: {
        default = {
          type = "app";
          program = "${self.packages.${system}.helper}/bin/anki-bar";
        };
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
          packages = [
            (pythonFor pkgs (ps: [ ps.pytest ]))
            # tests/smoke.sh: qsbar's headless harness
            pkgs.quickshell
            pkgs.sway
            pkgs.grim
            pkgs.imagemagick
            pkgs.qt6.qtmultimedia   # tests/smoke.sh: the Media tab's videos
            pkgs.ffmpeg             # tests/smoke.sh: a clip to play
          ];
          ANKI_BAR_TEST_DECK = testDeckFor pkgs;
          # Glyphs + CJK characters for headless screenshots.
          FONTCONFIG_FILE = pkgs.makeFontsConf {
            fontDirectories = [ pkgs.nerd-fonts.jetbrains-mono pkgs.noto-fonts-cjk-sans ];
          };
          ANKI_BAR_QTMULTIMEDIA = pkgs.qt6.qtmultimedia;
          shellHook = ''
            export PYTHONPATH=${pythonPathFor pkgs}:$PWD/helper''${PYTHONPATH:+:$PYTHONPATH}
          '';
        };
      });
    };
}
