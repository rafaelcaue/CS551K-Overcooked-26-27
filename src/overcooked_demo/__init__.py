"""Local Overcooked match server."""

from pathlib import Path
import subprocess


def start_server():
    """Build and start the local match server with Docker Compose."""
    launcher = Path(__file__).resolve().with_name("up.sh")
    return subprocess.call([str(launcher)])
