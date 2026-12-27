#!/usr/bin/env python3
"""Check the DiscordGo migration table against both packages, without importing either."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "f43dd94faaacd5b163e9e783f14b5bd8be639fc9"
DIGEST = "1405a0dc2adebe18f0fb5b060524a3ba94d8cc298ad0d3067997c7f991596233"
URL = f"https://codeload.github.com/bwmarrin/discordgo/tar.gz/{COMMIT}"


def sources(folder):
    if folder:
        return {p.name: p.read_bytes() for p in folder.glob("*.go")}
    with urllib.request.urlopen(URL, timeout=30) as stream, tarfile.open(fileobj=stream, mode="r|gz") as archive:
        return {Path(f.name).name: archive.extractfile(f).read() for f in archive
                if f.isfile() and f.name.count("/") == 1 and f.name.endswith(".go")}


def discordgo(folder):
    # Hash file names and contents, independent of archive headers and checkout path.
    digest = hashlib.sha256()
    exports = set()
    try:
        files = sources(folder)
    except (OSError, tarfile.TarError) as err:
        raise SystemExit(f"Could not read DiscordGo ({err}). Try --source with a local checkout.") from err
    for name, body in sorted(files.items()):
        if name.endswith("_test.go"):
            continue
        digest.update(name.encode() + b"\0" + body + b"\0")
        for receiver, function in re.findall(r"^func (?:\(([^)]+)\) )?([A-Z]\w*)\(", body.decode(), re.M):
            if receiver:
                owner = receiver.split()[-1].lstrip("*")
                if not owner[0].isupper():
                    continue
                function = f"{owner}.{function}"
            exports.add(function)
    if digest.hexdigest() != DIGEST:
        raise SystemExit(f"Unexpected DiscordGo sources. Supply the root of commit {COMMIT}.")
    # Direct REST calls expose a literal verb. Forwarding wrappers often omit it.
    methods = re.findall(r"^func \(s \*Session\) (\w+)\((.+?)^\}", files["restapi.go"].decode(), re.M | re.S)
    verbs = {f"Session.{f}": set(re.findall(r'Request(?:Raw|WithBucketID)\("([A-Z]+)"', body))
             for f, body in methods}
    return exports, verbs


def qqcord():
    modules = {p.stem: p.read_text() for p in (ROOT / "src").glob("*.qq")}
    # QQ declarations start in column zero. Exclude pkg declarations and private names.
    decl = r"^([a-zA-Z]\w*)(?:<[^>\n]+>)?(\.[a-zA-Z]\w*)?(?:<[^>\n]+>)?\("
    functions = {name: {owner + method for owner, method in re.findall(decl, code, re.M)}
                 for name, code in modules.items()}
    exports = set()
    for name, code in modules.items():
        if name.startswith("_"):
            continue
        public = functions[name].copy()
        for source, imported in re.findall(r"^pub import (\w+): (.+)$", code, re.M):
            names = set(imported.replace(" ", "").split(","))
            public.update(f for f in functions[source] if f.split(".")[0] in names)
        exports.update(f"{name}.{f}" for f in public)
    routes = re.findall(r'^(\w+)\(.*?\).*?bind\("(\w+)"', modules["routes"], re.M)
    return exports, {f"routes.{name}": verb for name, verb in routes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Local root of the pinned DiscordGo checkout")
    expected, verbs = discordgo(parser.parse_args().source)
    targets, routes = qqcord()
    verbs_checked = 0
    listed = Counter()
    groups = Counter()
    prefix = ""
    for i, line in enumerate((ROOT / "docs/discordgo.md").read_text().splitlines(), 1):
        if not line.startswith("| "):
            continue
        names, entry, notes = (part.strip() for part in line.strip("|").split("|"))
        if entry == "qqcord":
            prefix = names + "." if names in ("Session", "State") else ""
        if not names.startswith("`"):
            continue
        go = [prefix + f for f in re.findall(r"`([^`]+)`", names)]
        qq = set(re.findall(r"`([^`]+)`", entry))
        group = "Mapped" if entry.startswith("`") else entry.split()[0]
        if group not in ("Mapped", "Partial", "QQ", "Missing", "Outside", "Retired") or not notes:
            raise SystemExit(f"docs/discordgo.md:{i} needs a disposition and notes")
        if not go or (not qq and group in ("Mapped", "Partial")) or qq - targets:
            raise SystemExit(f"docs/discordgo.md:{i} invalid mapping {entry}. Unknown QQ names {sorted(qq - targets)}")
        methods = {routes[f] for f in qq if f in routes}
        for f in go:
            if methods and verbs.get(f):
                if not verbs[f] & methods:
                    raise SystemExit(f"docs/discordgo.md:{i} HTTP method mismatch for {f}")
                verbs_checked += 1
        listed.update(go)
        groups[group] += len(go)
    if listed != Counter(expected):
        raise SystemExit(f"Missing {sorted(expected - listed.keys())}\n"
                         f"Unexpected {sorted(listed.keys() - expected)}\n"
                         f"Repeated {sorted(f for f, n in listed.items() if n > 1)}")
    sessions = sum(f.startswith("Session.") for f in expected)
    print(f"Checked {len(expected)} DiscordGo names including {sessions} Session methods and {verbs_checked} direct HTTP verbs.")
    print(", ".join(f"{key} {n}" for key, n in sorted(groups.items())))


if __name__ == "__main__":
    main()
