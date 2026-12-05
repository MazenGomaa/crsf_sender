"""Entrypoint: `python -m crsf_tx` opens the GUI, `python -m crsf_tx --cli`
runs the command-line version (terminal menus and telemetry)."""

import argparse


def run(argv=None):
    parser = argparse.ArgumentParser(
        prog="crsf_sender",
        description="Keyboard/gamepad RC control over a CRSF/ExpressLRS module.")
    parser.add_argument(
        "--cli", action="store_true",
        help="run the command-line version instead of the GUI")
    args, _ = parser.parse_known_args(argv)

    if args.cli:
        from crsf_tx.cli_entry import run_cli
        run_cli()
    else:
        from crsf_tx.app import main_gui
        main_gui()


if __name__ == "__main__":
    run()
