"""Runs the test suite in groups at the same time, the same tests as `pytest src/tests/tests`.

Most tests wait for timeouts and fake devices instead of using the CPU, so the groups hardly slow each other down. The app
reads and writes config, media and database relative to the working directory, so every group runs in its own git worktree.
"""

import io
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
TESTS = "src/tests/tests"
GROUPS = {
    "devices": ["backends", "camera"],
    "plugins": ["plugins"],
    "services": ["services"],
}
# whatever is in no group above, so a new folder or file is never left out.
REST = [f"--ignore={TESTS}/{folder}" for folders in GROUPS.values() for folder in folders]


def start(name: str, args: list[str]) -> tuple[subprocess.Popen, Path]:
    folder = ROOT.parent / f"tests-{name}"
    subprocess.run(["git", "worktree", "add", "--quiet", "--detach", str(folder)], check=True)
    cmd = [sys.executable, "-m", "pytest", "--basetemp=./tests_tmp/", "-v", *args, "--cov-report=term", "--cov-report=xml:coverage.xml", "--cov"]
    # Python started by a test would otherwise import the app installed from ROOT.
    env = os.environ | {"PYTHONPATH": str(folder / "src")}
    with open(folder / "pytest.log", "wb") as log:
        return subprocess.Popen(cmd, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT), folder


def main() -> int:
    started = time.monotonic()
    running = {name: start(name, [f"{TESTS}/{folder}" for folder in folders]) for name, folders in GROUPS.items()}
    running["rest"] = start("rest", [TESTS, *REST])

    summary = []
    failed = False
    for name, (process, folder) in running.items():
        code = process.wait()
        lines = (folder / "pytest.log").read_text(encoding="utf-8", errors="replace").splitlines()
        print(f"::group::{name}, exit code {code}", *lines, "::endgroup::", sep="\n", flush=True)
        if code:
            failed = True
            summary.append(f"::error::tests of the group {name} failed with exit code {code}")
        summary += [
            f"{name}: {line}" for line in lines if line.startswith((f"FAILED {TESTS}", f"ERROR {TESTS}")) or (line.startswith("=") and " in " in line)
        ]
        if (folder / "coverage.xml").is_file():
            shutil.copy(folder / "coverage.xml", ROOT / f"coverage-{name}.xml")

    print(*summary, f"all groups finished after {time.monotonic() - started:.0f}s", sep="\n", flush=True)
    return int(failed)


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # the logs contain more than the default encoding of Windows can print
    sys.exit(main())
