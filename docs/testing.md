# Verification

From a clean checkout with [qq 0.8.24](https://github.com/qq-core/qq/releases/tag/v0.8.24) and Git on PATH, run

```sh
qq run -t native tools/check.qq
```

This checks formatting, leak warnings, reachability, package integrity, strict borrows, interpreter/native agreement, the external consumer, function coverage and [source parity](coverage.md). Tests use loopback sockets for TLS and signed HTTP and never need a Discord token. The reference checks fetch pinned public files. To run offline, append `-- all /path/to/refs`. Supply a directory containing the three pinned Git checkouts named `discordgo`, `discord-api-docs` and `discord-api-spec`, plus `ucd/UnicodeData.txt` and `ucd/Scripts.txt` from the [Unicode 18.0 data files](https://www.unicode.org/Public/18.0.0/ucd/).

The core and driver have no QQ dependencies, so neither needs an empty `qq.lock`. In an application, commit `qq.toml` and `qq.lock` together. On a fresh machine without a cache or vendored packages, run `qq sync` and check that the lockfile is unchanged. Then run `qq sync --locked` and `qq pkg-verify` offline. Starting with `--locked` on an empty cache gives `cache_missing`.

| Focus | Command |
| --- | --- |
| Iterate on a file | `qq t -t interp --strict-borrows src/messages.qq` |
| Compare complete backends | `qq d src tests examples` |
| Verify documentation in an external project | `qq run -t native tools/check.qq -- consumer` |
| Verify a Git revision | `qq run -t native tools/check.qq -- consumer github.com/a1eksis/qqcord@REV` |
| Check [native coverage](#native-coverage) | `qq run -t native tools/check.qq -- coverage` |
| Verify routes, enums, events, command names and DiscordGo mappings | `qq run -t native tools/check.qq -- parity` |
| Regenerate the pinned bindings, tests and Unicode tables | `qq run -t native tools/check.qq -- generate` |
| Benchmark local replay | [Performance](performance.md) |
| Verify UDP and DAVE | [Voice](voice.md#check-locally) |

The tools and tests are written in QQ. The runner uses Git for the pinned repositories and the QQ SDK for HTTPS downloads, hashing, generation, installation and the test suite. For repeated lookups, build it once with `qq build -t native -o build/check tools/check.qq` after creating `build/`. Run `build/check help` for the command list.

`qq test` with no arguments checks the package source. Pass `tests` and `examples` explicitly to include generated contracts and example fixtures. The live programs only run when you invoke their entry points.

## Native coverage

`qq run -t native tools/check.qq -- coverage` requires a hit for every named function under `src/` except `main`. One exercised specialization covers its generic declaration. The [check](../tools/coverage.qq) matches QQ’s LCOV function records to source locations from `qq s`. The [voice driver](voice.md#check-locally) has its own check.

To find missing paths in the same suite, run

```sh
mkdir -p build
qq test -t native --coverage --json --lcov build/coverage.info src tests > build/coverage.json
```

In `build/coverage.json`, `coverage.by_kind` separates functions, statements, branches, error tags, match arms and generic instantiations. Read `coverage.uncovered` for the file, line and missed outcome. The LCOV file includes line and branch hits.

These totals include closures and live test entry points in the selected files. A single `?` can propagate several error tags. The declaration check uses a smaller denominator and reaching every declaration still leaves untested paths.

## Update an application

For apps using the bundled driver, follow the [voice upgrade steps](voice.md#update-a-vendored-driver). For the core package alone, repeat [`qq add`](../README.md#getting-started) with the new tag. If you vendor dependencies, move `vendor/qqcord` aside first and run `qq vendor` after the update. QQ reports `vendor_drift` if an existing copy differs from the new pin.

Review the changes to `qq.toml` and `qq.lock`, then run `qq sync --locked` and `qq pkg-verify`.

## Live checks

Read public resources and disconnect before Gateway Identify with

```sh
qq run -t native tests/live.qq
qq run -t native src/_gateway_live.qq
qq run -t native src/_gateway_live.qq -- zlib-stream
qq run -t native src/_gateway_live.qq -- zstd-stream
```

For a dedicated test bot and guild, compile the checks first. Pass environment variables only to the binaries you intend to run. Use one Gateway test at a time.

```sh
mkdir -p build
qq build -t native -o build/read tests/live_bot.qq
qq build -t native -o build/messages tests/live_messages.qq
qq build -t native -o build/commands tests/live_commands.qq
```

Set `DISCORD_TOKEN` and `DISCORD_GUILD_ID`. For the two write tests set `DISCORD_CHANNEL_ID` to an ordinary test text channel in that guild.

| Program | Scope |
| --- | --- |
| `build/read` | Read bot, app, guild, Gateway metadata and optional channel. Check READY, guild shard assignment and cache population. |
| `build/messages` | Send a test embed with a text attachment, download it, edit the message, add/list/remove a reaction and delete the test message. Verify five matching Gateway events over zlib-stream. |
| `build/commands` | Check app and command metadata, create a unique guild command, read and edit it. Run the printed command and click Confirm in its private reply within ten minutes. The test removes its own command. Requires Gateway delivery. |
| [Voice probe](voice.md) | Join muted and deafened, negotiate Voice Gateway and UDP, then leave. No audio is sent. |

Pass `payload`, `zlib-stream` or `zstd-stream` to `build/read` to check each Gateway compression mode. Omit the argument for plain JSON.

The write checks validate the target guild and attempt cleanup even on error. Forced termination or network failure can leave the test object behind. The commands test avoids bulk registration. Run it in an isolated guild with no concurrent command deployment. The messages test needs view, send, embed, attach, reaction and history permissions.
