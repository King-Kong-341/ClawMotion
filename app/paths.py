"""Where settings, profiles, models and logs are: next to the program files."""
import pathlib, sys

APP = bool(getattr(sys, "frozen", False))
DATA = pathlib.Path(sys.executable).resolve().parent if APP else pathlib.Path(__file__).resolve().parent
BUNDLED = pathlib.Path(__file__).resolve().parent  # files that come with the app
