"""Every data file the Lambda code reads is copied into the Lambda package."""
import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Read only by the local fixture provider, never on the live site.
LOCAL_ONLY = {"prompts/fixtures/replies.json"}


def test_every_read_json_path_in_the_code_is_packaged():
    spec = importlib.util.spec_from_file_location("package_lambda", ROOT / "infra/package_lambda.py")
    package = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    read = set()
    for source in (ROOT / "src/solarfix").glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "read_json" and node.args:
                argument = node.args[0]
                if isinstance(argument, ast.Constant):
                    read.add(argument.value)
                elif isinstance(argument, ast.JoinedStr):
                    read.add("".join(part.value for part in argument.values if isinstance(part, ast.Constant)).rsplit("/", 1)[0])
    missing = [path for path in read - LOCAL_ONLY if not any(path == asset or path.startswith(asset + "/") for asset in package.ASSETS)]
    assert read and missing == []
