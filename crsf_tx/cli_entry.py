"""Command-line entrypoint. Also the script for the console build
(crsf_sender-cli), which does not need PySide6."""


def run_cli():
    from crsf_tx.app import main
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")


if __name__ == "__main__":
    run_cli()
