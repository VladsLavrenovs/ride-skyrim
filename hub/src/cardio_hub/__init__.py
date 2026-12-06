"""Skyrim Cardio Hub."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("cardio-hub")
except PackageNotFoundError:  # running from a source tree without install
    __version__ = "0.0.0"
