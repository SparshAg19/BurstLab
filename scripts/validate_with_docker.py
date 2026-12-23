import argparse
import json
import os
import shutil
from pathlib import Path

from burstlab.docker_validation.cold_start_probe import validate


def find_docker():
    if os.name == "nt" and not shutil.which("docker"):
        # Terminals opened before Docker installation still have the old PATH.
        local = Path.home() / "AppData/Local/Programs/DockerDesktop/resources/bin"
        system = Path("C:/Program Files/Docker/Docker/resources/bin")
        for folder in (local, system):
            if (folder / "docker.exe").is_file():
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")
                break
    return shutil.which("docker")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", default="python:3.12-slim")
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("results/docker"))
    args = parser.parse_args()
    if not find_docker():
        parser.error("Cannot find Docker CLI. Add the folder containing docker.exe to PATH.")
    validate(json.loads(Path("configs/default.yaml").read_text()), args.image,
             args.repeats, args.out)
