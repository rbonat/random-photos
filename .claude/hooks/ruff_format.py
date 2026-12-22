"""Po każdej edycji pliku .py: formatuje go i zgłasza Claude błędy lintera."""

import json
import os
import subprocess
import sys

path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
if not path.endswith(".py") or not os.path.exists(path):
    sys.exit(0)

os.chdir(os.environ.get("CLAUDE_PROJECT_DIR", "."))
subprocess.run(["uv", "run", "ruff", "format", "--quiet", path], check=False)
# F401 pomijamy, bo import często powstaje chwilę przed kodem, który go używa.
result = subprocess.run(
    ["uv", "run", "ruff", "check", "--quiet", "--extend-ignore", "F401", path],
    capture_output=True,
    text=True,
)
if result.returncode:
    print(result.stdout + result.stderr, file=sys.stderr)
    sys.exit(2)  # kod 2 przekazuje stderr do Claude
