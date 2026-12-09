"""Installed distribution version and first-party client identification."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("agentready-tools-client")
except PackageNotFoundError:
    __version__ = "0+unknown"

USER_AGENT = f"AgentReadyPython/{__version__}"
