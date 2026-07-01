"""Entrypoint: `python -m crsf_tx`."""

from .app import main

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nCancelled.")
