import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "infra/.build"
ASSETS = (
    "schemas/contracts.json", "guidance/entries.json", "web/content/safety.json", "web/content/i18n",
    "config/appliance_defaults.json", "config/appliance_aliases.json", "config/place_names.json",
    "config/districts.json", "config/longhouses.json", "config/system_defaults.json",
    "config/demo_weather.json", "web/content/demos.json", "config/sares-villages.json",
)


def main():
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Build the Lambda package with Python 3.12")
    BUILD.mkdir(exist_ok=True)
    destination = BUILD / "lambda"
    if BUILD.resolve() != BUILD or destination.resolve() != destination:
        raise ValueError("Lambda build paths must remain under infra/.build")
    with tempfile.TemporaryDirectory(dir=BUILD) as temporary:
        work = Path(temporary)
        requirements = work / "requirements.txt"
        package = work / "lambda"
        subprocess.run([
            "uv", "export", "--project", "src", "--locked", "--no-dev", "--no-emit-project",
            "--output-file", str(requirements), "--quiet",
        ], cwd=ROOT, check=True)
        subprocess.run([
            "uv", "pip", "install", "--target", str(package), "--python", sys.executable,
            "--python-platform", "x86_64-manylinux_2_28", "--only-binary", ":all:", "--require-hashes",
            "--requirements", str(requirements),
        ], cwd=ROOT, check=True)
        shutil.copytree(ROOT / "src/solarfix", package / "solarfix", ignore=shutil.ignore_patterns("__pycache__"))
        for path in ASSETS:
            source, target = ROOT / path, package / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(package, destination)


if __name__ == "__main__":
    main()
