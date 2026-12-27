#!/usr/bin/env python3
"""Check the QQ surface against Discord's independently pinned reference and OpenAPI."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import routes

COMMIT = "391bea74b9b5850901ccc1c61443f7adf31ce5d1"
DIGEST = "aa4d24cb5b7cd7e27241069425f92f93ecbb70edf984dc882550950d94c7a82c"
URL = "https://github.com/discord/discord-api-docs.git"
ROOT = routes.ROOT


def docs(source, tmp):
    if not source:
        # Fetch the 3 MiB reference only. The repository also contains hundreds of MiB of media.
        source = Path(tmp)
        for args in (["init", "-q"], ["remote", "add", "origin", URL],
                     ["config", "remote.origin.promisor", "true"],
                     ["config", "remote.origin.partialclonefilter", "blob:none"],
                     ["fetch", "-q", "--depth=1", "--filter=blob:none", "origin", COMMIT],
                     ["sparse-checkout", "set", "--cone", "developers"],
                     ["checkout", "-q", "--detach", COMMIT]):
            subprocess.run(["git", *args], cwd=source, check=True)
    root = source / "developers"
    h = hashlib.sha256()
    pages = {}
    for path in sorted(root.rglob("*.mdx")):
        name, raw = path.relative_to(root).as_posix(), path.read_bytes()
        h.update(name.encode() + b"\0" + raw + b"\0")
        pages[name] = raw.decode()
    if h.hexdigest() != DIGEST:
        raise SystemExit(f"Unexpected reference files. Supply discord-api-docs at {COMMIT}.")
    return pages


def verify(actual, expected, what):
    if expected != actual:
        raise SystemExit(f"{what}: missing {sorted(expected - actual)}, extra {sorted(actual - expected)}")


def http(pages, spec):
    def normalize(path):
        return re.sub(r"{[^}]+}", "{}", path)
    declared = set()
    for name, body in pages.items():
        if name.endswith("change-log.mdx"):
            continue
        for line in body.splitlines():
            if "<Route " in line:
                match = re.search(r'<Route method="([A-Z]+)">(.*)</Route>', line)
                if not match:
                    raise SystemExit(f"Unreadable route in {name}")
                path = re.sub(r"\[([^]]*)\]\([^)]+\)", r"\1", match[2].replace("\\", ""))
                declared.add((match[1], normalize(path)))
    generated = (ROOT / "src/routes.qq").read_text()
    actual = set(re.findall(r'^(\w+)\(.*?\) Route: bind\("([A-Z]+)","([^"]+)"', generated, re.M))
    operations = {(op["operationId"], verb.upper(), path)
                  for path, group in spec["paths"].items() for verb, op in group.items()
                  if verb != "parameters"}
    by_wire = {(verb, normalize(path)) for _, verb, path in actual}
    verify(actual & operations, operations, "OpenAPI bindings")
    verify(by_wire & declared, declared, "Reference routes")
    extra = {("POST", "/oauth2/token"), ("POST", "/oauth2/token/revoke")}
    verify(by_wire, declared | {(v, normalize(p)) for _, v, p in operations} | extra, "Known wire paths")
    if len(actual) != len(by_wire):
        raise SystemExit("Duplicated wire path")
    print(f"{len(operations)} OpenAPI operations, {len(declared)} reference routes, "
          f"{len(actual)} distinct bindings including OAuth2")


def bits(module, expected):
    src = (ROOT / f"src/{module}.qq").read_text()
    actual = set(re.findall(r"^const (\w+)=1<<(\d+)$", src, re.M))
    verify(actual, set(expected), module)
    return len(actual)


def kinds(spec):
    shapes = spec["components"]["schemas"]
    aliases = {
        "ApplicationCommandType": {"CHAT": "CHAT_INPUT", "USER": "USER_COMMAND", "MESSAGE": "MESSAGE_COMMAND"},
        "InteractionTypes": {"APPLICATION_COMMAND": "COMMAND", "MESSAGE_COMPONENT": "COMPONENT",
                             "APPLICATION_COMMAND_AUTOCOMPLETE": "AUTOCOMPLETE",
                             "SOCIAL_LAYER_SKU_PURCHASE_ELIGIBILITY": "SKU_PURCHASE_ELIGIBILITY"},
        "InteractionCallbackTypes": {"CHANNEL_MESSAGE_WITH_SOURCE": "MESSAGE",
                                     "DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE": "DEFERRED",
                                     "DEFERRED_UPDATE_MESSAGE": "DEFERRED_UPDATE", "UPDATE_MESSAGE": "UPDATE",
                                     "APPLICATION_COMMAND_AUTOCOMPLETE_RESULT": "SUGGESTIONS",
                                     "SOCIAL_LAYER_SKU_PURCHASE_ELIGIBILITY": "SKU_ELIGIBILITY_RESULT"},
    }
    for key, module in [("ApplicationCommandType", "commands"), ("ApplicationCommandOptionType", "commands"),
                        ("InteractionTypes", "interactions"), ("InteractionCallbackTypes", "interactions"),
                        ("MessageComponentTypes", "components")]:
        names = aliases.get(key, {})
        expected = {(names.get(o["title"], o["title"]), str(o["const"])) for o in shapes[key]["oneOf"]}
        text = (ROOT / f"src/{module}.qq").read_text()
        actual = set(re.findall(r"^const (\w+)=(\d+)$", text, re.M))
        verify(actual & expected, expected, key)
        print(f"{key} {len(expected)}")
    refs = {r.split("/")[-1] for r in re.findall(r'"\$ref": "(#/components/schemas/[^"]+)"', json.dumps(spec))}
    if not refs <= shapes.keys():
        raise SystemExit(f"Broken schema references: {refs - shapes.keys()}")
    for name in shapes:
        if routes.lookup(spec, name) != shapes[name]:
            raise SystemExit(f"Schema lookup mismatch for {name}")
    print(f"{len(shapes)} schemas available for lookup")


def events(pages):
    section = pages["events/gateway-events.mdx"].split("## Receive Events")[1].split("#### Hello")[0]
    names = {s.upper().replace(" ", "_") for s in re.findall(r"^\| \[([^]]+)\]", section, re.M)}
    names -= {"HELLO", "RECONNECT", "INVALID_SESSION"}
    intents = pages["events/gateway.mdx"].split("### List of Intents")[1].split("```")[1]
    groups = {}
    for line in intents.splitlines():
        if match := re.match(r"^(\w+) \(1 << (\d+)\)", line):
            group = match[1]
            groups[group] = []
        elif match := re.match(r"^\s+- (\w+)", line):
            if group == "GUILD_MEMBERS" and match[1] == "THREAD_MEMBERS_UPDATE":
                continue  # Additional scope for updates to other users' threads.
            groups[group].append(match[1])
    count = bits("intents", re.findall(r"^(\w+) \(1 << (\d+)\)", intents, re.M))
    flags = bits("permissions", re.findall(r"^\| ([A-Z_]+).*?\(1 << (\d+)\)", pages["topics/permissions.mdx"], re.M))
    gated = {n for events in groups.values() for n in events}
    verify(gated & names, gated, "Intent table")
    groups["0"] = sorted(names - gated)
    webhooks = re.findall(r"^\| \[.+?\s+\| `([A-Z_]+)`", pages["events/webhook-events.mdx"], re.M)
    print(f"{len(names)} dispatches, {count} intents, {flags} permission bits, {len(webhooks)} webhook events")
    return groups, webhooks



def replay(groups, webhooks):
    def array(names):
        return json.dumps(names, separators=(",", ":"))
    yield f"// Generated by tools/parity.py from Discord's event tables at {COMMIT[:8]}."
    yield from '''import src/gateway
import src/intents
import src/server
import std/json

_dispatch(names const []str,expected uint,dm bool=false)!badgateway uses alloc:
 for name in names:
  packet=json.object()
  packet.add_str("t",name)
  packet.add_u64("s",42)
  packet.add_u64("op",0)
  packet.add_raw("d","{}")
  event=gateway.parse(packet.finish())?
  assert(event.name()==name&&event.sequence()==42&&event.data()=="{}")
  assert(intents.for_event(name,dm)==expected)

test "all documented Gateway dispatches and intent groups":'''.splitlines()
    for key, names in groups.items():
        if names:
            expected = "0" if key == "0" else "intents." + key
            dm = ",true" if key.startswith("DIRECT_") else ""
            yield f" _dispatch({array(names)},{expected}{dm})?"
    yield ""
    yield 'test "all documented outgoing webhook events":'
    yield f" for name in {array(webhooks)}:"
    yield from '''  event=json.object()
  event.add_str("type",name)
  event.add_str("timestamp","2026-01-01T00:00:00Z")
  event.add_raw("data","{}")
  packet=json.object()
  packet.add_u64("type",1)
  packet.add_u64("version",1)
  packet.add_str("application_id","1")
  packet.add_raw("event",event.finish())
  parsed=server.parse_event(packet.finish())? else badevent
  assert(parsed.name.as_str()==name&&parsed.data()=="{}")'''.splitlines()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, help="Pinned discord-api-docs checkout")
    parser.add_argument("--spec", type=Path, help="Local copy of pinned openapi.json")
    parser.add_argument("--write", action="store_true", help="Update the event replay tests")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        pages = docs(args.docs, tmp)
    spec = routes.load(args.spec)
    http(pages, spec)
    kinds(spec)
    code = "\n".join(replay(*events(pages))) + "\n"
    dest = ROOT / "tests/events_test.qq"
    if args.write:
        dest.write_text(code)
    elif dest.read_text() != code:
        raise SystemExit("Run python3 tools/parity.py --write")


if __name__ == "__main__":
    main()
