#!/usr/bin/env python3
"""Install qqcord without grants in a fresh project and test the public examples."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def verify(work, source):
    env = dict(os.environ, QQ_HOME=str(work / "home"), QQ_CACHE=str(work / "packages"))

    def qq(*args):
        pipe = subprocess.PIPE if "--json" in args else None
        result = subprocess.run(["qq", *args], cwd=app, env=env, check=True, stdout=pipe)
        if result.stdout is not None:
            return json.loads(result.stdout)

    app = work
    qq("init", "consumer")
    app = work / "consumer"
    qq("add", source)
    qq("sync", "--locked")
    qq("pkg-verify")
    if "[allow-unsafe]" in (app / "qq.toml").read_text():
        raise SystemExit("The core library must not require unsafe grants")
    info = qq("info", "qqcord", "--json")
    (module,) = qq("s", "--pub", "--json", ROOT / "src/routes.qq")["modules"]
    expected = {"routes." + f["name"] for f in module["fns"]}
    actual = {s.partition("(")[0] for s in info["sigs"] if s.startswith("routes.")}
    if not expected or actual != expected:
        raise SystemExit(f"Installed route names differ from the checkout: {sorted(actual ^ expected)}")
    src = app / "src"
    for example, target in [("app", "main"), ("gateway", "dm")]:
        body = (ROOT / f"examples/{example}.qq").read_text()
        (src / f"{target}.qq").write_text(body.replace("import src/", "import qqcord/"))
    # Standalone fenced examples share only their installed dependency.
    snippets = app / "guides"
    snippets.mkdir()
    for doc in [ROOT / "README.md", ROOT / "ai.txt", *sorted((ROOT / "docs").glob("*.md"))]:
        for n, block in enumerate(re.findall(r"^```qq\n(.*?)^```", doc.read_text(), re.M | re.S), 1):
            (snippets / f"{doc.stem}_{n}.qq").write_text(block)
    files = sorted(src.glob("*.qq")) + sorted(snippets.glob("*.qq"))
    qq("check", "--warn-leaks", *files)
    qq("test", "--fail-only", "-t", "interp", "--strict-borrows", *files)
    qq("build", "-t", "native", "--release", "-o", work / "bot", src / "main.qq")
    subprocess.run([work / "bot", "help"], cwd=app, check=True)
    print(f"Verified {len(expected)} installed routes, the QQ starter, DM bot and {len(files)-2} guide examples")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="qqcord-consumer-") as directory:
        verify(Path(directory), sys.argv[1] if len(sys.argv) > 1 else str(ROOT))
