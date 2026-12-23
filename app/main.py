"""Railway entry point: `python -m app.main`.

The bot itself lives in the top-level main.py (stdlib only). This wrapper
exists because Railway's start command runs the app package module.
"""
from main import main

if __name__ == "__main__":
    main()
