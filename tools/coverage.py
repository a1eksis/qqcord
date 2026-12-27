#!/usr/bin/env python3
"""Measure entry to qq functions, including private helpers, using the native test suite."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
# Build in a disposable copy. The published package has no probe library or C grants.
PROBE = r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdatomic.h>
static atomic_bool seen[FUNCTION_COUNT];
bool qqcord_hit(uint64_t n) {
    if (!atomic_exchange_explicit(&seen[n], true, memory_order_relaxed))
        fprintf(stderr, "qqcord-hit %llu\n", (unsigned long long)n);
    return true;
}
"""

def measure(project, voice):
    source = ROOT / "voice_native" if voice else ROOT
    for name in ("src", "tests"):
        shutil.copytree(source / name, project / name)
    manifest = (source / "qq.toml").read_text()
    if voice:
        manifest = manifest.replace('["src/media.c"]', '["src/media.c", "src/coverage.c"]')
        lib, fixture = (path.resolve() for path in voice)
        args = ["-L", lib, "-L", fixture, "-l", "external_sender", "src/lib.qq", "tests/interop.qq"]
    else:
        args = ["src", "tests"]
        manifest += '\n[link]\nc_sources = ["src/coverage.c"]\n'
    (project / "qq.toml").write_text(manifest)
    files = sorted((project / "src").glob("*.qq"))
    (project / "src/_coverage.qq").write_text(
        'extern "qqcord_hit" _hit(n uint) bool uses mem\n'
        'pkg hit(n uint) bool: trust { _hit(n) }\n')
    symbols = subprocess.check_output(["qq", "s", "--json", *files], cwd=project)
    functions = []
    for module in json.loads(symbols)["modules"]:
        path = Path(module["file"])
        lines = path.read_text().splitlines()
        for fn in module.get("fns", []):
            if fn["name"] == "main":
                continue
            index = fn["line"] - 1
            header, sep, body = lines[index].partition(":")
            if not sep or fn.get("req"):
                raise RuntimeError(f"Unknown function header in {path.name} at {index+1}")
            lines[index] = f"{header} req _coverage.hit({len(functions)}):{body}"
            functions.append(f'{path.stem}.{fn["name"]}')
        path.write_text("import _coverage\n" + "\n".join(lines) + "\n")
    (project / "src/coverage.c").write_text(PROBE.replace("FUNCTION_COUNT", str(len(functions))))
    result = subprocess.run(["qq", "test", "--fail-only", "-t", "native", *args],
                            cwd=project, text=True, stderr=subprocess.PIPE)
    hits = {int(n) for n in re.findall(r"^qqcord-hit (\d+)$", result.stderr, re.M)}
    print(re.sub(r"^qqcord-hit \d+\n", "", result.stderr, flags=re.M), file=sys.stderr, end="")
    result.check_returncode()
    missing = [name for n, name in enumerate(functions) if n not in hits]
    print(f"Native function coverage {len(hits)}/{len(functions)} ({len(hits) / len(functions):.2%})")
    for item in missing:
        print("miss", item)
    return bool(missing)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", type=Path, nargs=2, metavar=("LIB", "FIXTURE"),
                        help="Measure the optional driver with libdave and external_sender")
    with tempfile.TemporaryDirectory(prefix="qqcord-coverage-") as work:
        sys.exit(measure(Path(work), parser.parse_args().voice))
