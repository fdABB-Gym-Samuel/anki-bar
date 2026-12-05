"""anki-bar login | serve"""

import argparse
import getpass
import sys


def _login(args) -> int:
    from . import auth, paths
    if sys.stdin.isatty():
        user = input("AnkiWeb email: ").strip()
        password = getpass.getpass("AnkiWeb password: ")
    else:  # scripted / tests
        user = sys.stdin.readline().strip()
        password = sys.stdin.readline().rstrip("\n")
    try:
        auth.login(user, password, args.endpoint)
    except Exception as e:  # noqa: BLE001 - shown to the user
        print(f"Login failed: {e}", file=sys.stderr)
        return 1
    print(f"Logged in; key saved to {paths.auth_path()} (your password is not stored)")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="anki-bar", description="Anki helper for the Catppuccin bar")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_login = sub.add_parser("login", help="log in to AnkiWeb once (stores only the sync key)")
    p_login.add_argument("--endpoint", help="sync server URL (default: AnkiWeb)")
    sub.add_parser("serve", help="run the helper the bar talks to (JSON lines on stdin/stdout)")
    args = parser.parse_args(argv)
    if args.cmd == "login":
        return _login(args)
    from .serve import main as serve_main
    return serve_main()


if __name__ == "__main__":
    sys.exit(main())
