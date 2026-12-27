# Discord API coverage

qqcord targets the public Discord v10 API for bots, applications and authorized OAuth2 calls. Choose a [route](../src/routes.qq), pass the documented body and query, then read the result as JSON or [decode just the fields you need](rest.md). [Gateway](gateway.md) and [webhook](interactions.md#webhook-events) handlers keep the original event data, including fields added after release.

## What the checks prove

| Reference | Checked | Scope |
| --- | ---: | --- |
| [Discord OpenAPI](https://github.com/discord/discord-api-spec/blob/860a27080be053cf05dc1a7f810eec5e0631ef43/specs/openapi.json) | 250 / 250 operations | Function name, HTTP method and path template across 157 paths |
| [Developer reference](https://github.com/discord/discord-api-docs/tree/391bea74b9b5850901ccc1c61443f7adf31ce5d1/developers) | 238 / 238 routes | Method and path in explicit Route elements outside the change log, normalized for placeholder spelling |
| [Gateway](https://docs.discord.com/developers/events/gateway-events) | 79 / 79 dispatch names | Synthetic envelope parsing, sequence, raw data and intent mapping |
| [Webhook events](https://docs.discord.com/developers/events/webhook-events) | 12 / 12 names | Synthetic event envelopes |
| [Permissions](https://docs.discord.com/developers/topics/permissions) and [intents](https://docs.discord.com/developers/events/gateway#list-of-intents) | 52 bits, 21 flags | Name and bit position |
| Commands and interactions | 4 command, 11 option, 6 interaction, 9 callback and 24 component types | Numeric constants in OpenAPI |
| [DiscordGo](discordgo.md) | 383 / 383 names accounted for | Exported functions and methods on exported receivers, with 165 HTTP verb checks |

The union has **260 distinct HTTP bindings**. The two references overlap on 230 routes. OpenAPI adds 20 and the prose reference adds eight, including application identities, SKU listing, the deprecated nickname route and the disabled batch command permissions route. [OAuth2](oauth2.md) adds token exchange and revocation. A route can require particular scopes, permissions, feature access or enrollment. Discord disables some operations. Use per-command permission updates.

The [DiscordGo migration index](discordgo.md) maps 361 names to qqcord and eight to native QQ operations. Two applicable methods differ from the legacy API. The current edit application fields omit renaming, and reaction pagination uses `after`. Five retired and seven out-of-scope functions have no equivalent current public bot operation.

## Reproduce

From this checkout, run

```sh
qq run -t native tools/check.qq -- parity
```

The QQ tools verify pinned source digests. The generated [route checks](../tests/routes_test.qq) construct every URL with sample arguments. The [event checks](../tests/events_test.qq) exercise the production parsers. [Run all checks](testing.md) with `qq run -t native tools/check.qq`.

Use `qq run -t native tools/check.qq -- list` for a machine-readable index of operations and all 552 OpenAPI schemas. Use `show create_message` or `show MessageCreateRequest` after `--` for an individual contract. For offline use, append `path/to/specs/openapi.json` to the command. The pinned OpenAPI SHA-256 is `151e5dccfa5e3d111fe869c8f13859f17366c40513e7322106357cf38765ead3`.

## Limits

These counts measure discovery, wire bindings and selected constants. They do not prove every request body, status, event field, cache transition, rate limit, permission combination or deployment works against Discord. The schema index exposes upstream definitions as JSON. QQ applications choose their own projections. Unknown dispatches pass through and the [cache](state.md) updates only the collections listed there.

The Gateway uses JSON. The optional [voice driver](voice.md) uses QQ’s UDP sockets and libdave. See [testing](testing.md) for the opt-in live paths. `tools/coverage.qq` measures QQ function entry in an instrumented native build. It does not measure source lines, branches or end-to-end coverage.
