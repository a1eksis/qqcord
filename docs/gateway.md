# Self-host a Gateway bot

[examples/gateway.qq](../examples/gateway.qq) answers a direct message containing `!ping` with `Pong!`. It opens outbound HTTPS and WebSocket connections. No inbound port, public endpoint or privileged intent is required.

1. Create a bot in the [Developer Portal](https://discord.com/developers/applications), install it in a test guild and enable DMs between members of that guild.
2. Build from the repository root with QQ 0.8.21.

```sh
qq build -t native --release -o qqcord-gateway examples/gateway.qq
```

3. Have your service manager set `DISCORD_TOKEN` to the raw bot token when launching `./qqcord-gateway`. Keep the token out of command arguments, source control and logs. Start one instance.
4. After the ready message appears, DM the bot `!ping`. The example ignores messages from bots, webhooks and guild channels. For self-hosted HTTP callbacks see [interactions](interactions.md).

## Receive events

In another QQ project use package imports. In this checkout use `src/` in place of `qqcord/`. This example watches a shard for up to one minute and stops at the first guild.

```qq
import qqcord/gateway
import qqcord/intents
import std/context
import std/os
import std/time

main()!gateway.Error uses alloc io net sync:
 token=os.env("DISCORD_TOKEN") else badtoken
 ctx=context.with_timeout(none,time.from_sec(60))
 activity=gateway.presence("guilds",gateway.Activity.watching)?
 cfg=gateway.Config{intents=intents.GUILDS presence=activity}
 gateway.run(token,cfg,|_,event|{
  puts(event.name())
  event.name()!="GUILD_CREATE"
 },ctx=&ctx)?
```

`gateway.run` invokes the handler in dispatch order. Return `true` to continue or `false` to close normally. The optional context also stops reconnects. A worker handles heartbeats, ACKs and the socket while your handler runs. The queue holds at most 128 events and 32 MiB of payloads. When full, the worker holds one pending event for up to 100 ms while it continues processing heartbeat timers and commands. Sustained backlog returns `slowconsumer`. For lengthy work, transfer the owned `gateway.Event` to a bounded worker queue.

- `event.name()` is the exact dispatch name. Unrecognized names pass through.
- `event.sequence()` is the unsigned sequence number. Resume uses the last received sequence, including zero.
- `event.data()` is raw JSON for `d`. Feed it to `std/json`, `interactions.parse` for `INTERACTION_CREATE`, or `cache.apply(event.name(),event.data())` for a `state.cache()`.
- `event.raw()` is the whole JSON envelope. The returned strings borrow the event. Raw payloads can contain tokens, private messages and session details. Log only the necessary fields.

Use `gateway.parse` in offline tests to exercise the same dispatch parser. For a full scripted connection, `gateway.run_with(driver,token,cfg,handle)?` accepts a trusted WebSocket dialer like [the dispatch benchmark](../bench/gateway.qq). Its socket receives the raw token. Use a fixture token for tests.

```qq
import qqcord/gateway
import qqcord/intents
import std/json

test "replay a message":
 raw="{\"op\":0,\"s\":1,\"t\":\"MESSAGE_CREATE\",\"d\":{\"id\":\"42\"}}"
 event=gateway.parse(raw)?
 assert(intents.for_event(event.name(),dm=true)==intents.DIRECT_MESSAGES)
 assert(json.obj_get(event.data(),"id")=="\"42\"")
```

## Choose intents

Combine [intent bits](https://docs.discord.com/developers/events/gateway#gateway-intents) with `|`. The default mask is zero. `intents.for_event(name,dm=false)` covers all 79 documented dispatch names. It returns the primary subscription bit, zero for an ungated event, or `none` for an unknown name.

`intents.STANDARD` excludes the three privileged bits in `intents.PRIVILEGED`. Enable any required privileged intents in the Developer Portal and obtain approval where needed. `MESSAGE_CONTENT` controls access to fields. DMs with your bot are an exception. `GUILD_MEMBERS` adds thread changes involving other users and permits full member lists. The bot's own member update can arrive even without it.

## Send commands

The first handler argument is a `gateway.Connection`. Each method returns after the worker writes the command or reports a local error. Discord sends results separately through dispatches. Use decimal strings for snowflakes.

In qqcord 0.3, helpers that own a connection or send commands need `uses alloc io sync`. Queuing a command on the built-in transport wakes the socket worker, even during a partial TLS read. A custom `run_with` driver should return from `read` within the requested timeout so the worker can service commands and heartbeats.

| Task | Call on `conn` |
| --- | --- |
| Change activities | Bind `p=gateway.presence("music",gateway.Activity.listening)?` then call `conn.update_presence(p)?` |
| Clear activities | Bind `clear=gateway.presence()?` then call `conn.update_presence(clear)?` |
| Join, move or leave voice | `conn.voice(guild,channel,mute=true,deaf=true)?` or `conn.voice(guild,"")?` |
| Request all members | `conn.members(guild,nonce="scan")?` |
| Search by prefix or IDs | `conn.members(guild,"al",25)?` or `conn.members_by_id(guild,[user])?` |
| Query several guilds on this shard | `conn.members_many(guilds,"al",25)?` or `conn.members_by_id_many(guilds,[user])?` |
| Request soundboard sounds | `conn.soundboard([guild])?` |
| Request ephemeral voice channel fields | `conn.channel_info(guild)?` |
| Send a raw JSON data object | `conn.send(op,data)?` for application opcodes 3, 4, 8, 31 and 43 |
| Stop the shard with a close code | `conn.disconnect(1000)?` |

Use `?` in a fallible helper that declares `!gateway.SendError`. Include `|badpresence` when building a presence. Inside a boolean handler, use a local catch such as `conn.members(guild) !_: return false`. A clone from `conn.clone()` can move to another worker. Replace it on `READY` or `RESUMED`. A stale sender returns `disconnected`. `conn.latency_ms` is the latest ACK latency at dispatch time, absent before the first ACK.

- `gateway.presence` supports playing, streaming, listening, watching, custom and competing activities. Streaming needs a Twitch or YouTube HTTPS URL. Optional fields include `status`, `since_ms` and `afk`. Pass a complete presence JSON object for multiple activities.
- [Member requests](https://docs.discord.com/developers/events/gateway-events#request-guild-members) target one guild each. Prefix and ID searches return up to 100 matches. Correlate `GUILD_MEMBERS_CHUNK` dispatches with a nonce of at most 32 bytes. Requesting presence data requires `GUILD_PRESENCES`.
- Both batch calls validate every ID and frame size before sending one request per guild in order. Group IDs by `gateway.shard_for` first. Correlate chunks by guild ID and nonce. A write failure or rate limit stops the batch and leaves earlier requests in effect.
- For audio, pair `VOICE_STATE_UPDATE` and `VOICE_SERVER_UPDATE` as shown in [examples/voice.qq](../examples/voice.qq). Request `GUILD_VOICE_STATES`.
- Invalid typed inputs return `badcommand`. Raw sends require you to supply the opcode's data schema. Complete frames over 4096 payload bytes return `toolarge`. The worker reserves three of the [120 sends per minute](https://docs.discord.com/developers/events/gateway#rate-limiting) for protocol traffic, limits presence updates to five per 20 seconds, and permits [one full member request per guild per 30 seconds](https://docs.discord.com/developers/change-log#introducing-rate-limit-when-requesting-all-guild-members). Local exhaustion returns `ratelimited`. Handle Discord's `RATE_LIMITED` dispatch separately.

For a structured command, encode just the `d` object with `std/serde`. The client adds the envelope and applies the same opcode and size checks as a raw send.

```qq
import qqcord/gateway
import std/serde

struct Fields: guild_id str,fields str[1]

status(conn gateway.Connection,guild str)!gateway.SendError uses alloc io sync:
 data=Fields{guild,["status"]}
 body=serde.to_json_buf(&data)
 conn.send(43,body)?
```

## Configure shards and reconnects

For one process, [`shards.run`](sharding.md) discovers the recommended count, schedules Identifies and gives each shard an independent handler and cache.

For manual scheduling, use `client.request(routes.get_bot_gateway())?` and `rest.check(&response)?` to discover the recommended `shards`, `url` and `session_start_limit`. Run one `gateway.run` per shard with the same `shard_count` and distinct zero-based `shard_id` values. Leave both at zero for an unsharded session.

```qq
import qqcord/gateway

test "plan shard ownership and startup":
 assert(gateway.shard_for("8388608",3)?==2)
 assert(gateway.start_delay_ms(17,8)?==10000)
```

`start_delay_ms(shard_id,max_concurrency)` gives the earliest batch offset. Coordinate actual Identify sends across workers and hosts. Shards sharing `shard_id % max_concurrency` must Identify at least five seconds apart. Track [remaining starts and reset time](https://docs.discord.com/developers/events/gateway#session-start-limit-object) across the entire bot. Standalone `gateway.run` bounds its own retries and has no shared quota store.

The client uses [Gateway v10](https://docs.discord.com/developers/events/gateway) JSON over verified TLS. `Config.url` defaults to `wss://gateway.discord.gg` and accepts Discord Gateway hosts only. `large_threshold` accepts 50 through 250 or zero to omit it. Plain JSON is the default.

| Compression setting | Behavior |
| --- | --- |
| `zlib_stream=true` | Request [zlib-stream transport compression](https://docs.discord.com/developers/events/gateway#zlib-stream) on every dial. Each socket keeps up to 32 KiB of DEFLATE history and joins binary messages through the next sync flush. Reconnecting starts a fresh stream, including during Resume. |
| `zstd_stream=true` | Request [zstd-stream](https://docs.discord.com/developers/events/gateway#zstd-stream). Each WebSocket message completes one Gateway payload. The decoder keeps its history until the socket closes. |
| `compress=true` | Set [Identify payload compression](https://docs.discord.com/developers/events/gateway#payload-compression). Each compressed message has an independent zlib stream. Uncompressed text messages are also accepted. |

Choose at most one flag in `gateway.Config`. Combining flags returns `badgateway`. The client limits compressed input and decoded output to 16 MiB each per Gateway payload. Zstandard has a separate 16 MiB window limit. Commands always use JSON text. A custom `run_with` driver must request the configured transport in the WebSocket URL with `&compress=zlib-stream` or `&compress=zstd-stream`. ETF is unsupported.

With `gateway.run`, an initial transport failure returns `net`. Once connected, transient failures retry with randomized backoff up to one minute. Discord reconnect requests can resume immediately. Invalidated sessions start fresh. Five failed fresh connection attempts return `startlimit`. [Fatal close codes](https://docs.discord.com/developers/topics/opcodes-and-status-codes#gateway-gateway-close-event-codes) return `badtoken`, `badshard`, `shardingrequired`, `gatewayversion`, `badintents` or `disallowedintents`. Resolve configuration errors before restarting.

## Verify

The ordinary test suite uses scripted peers and encrypted loopback. It requires no credentials or Internet access.

```sh
qq test src/gateway.qq src/_gateway*.qq src/shards.qq src/intents.qq examples/gateway.qq
```

For an optional live WebSocket check, run `qq run -t native src/_gateway_live.qq` with no argument or append `-- zlib-stream` or `-- zstd-stream`. Each command verifies Discord TLS and decodes a Hello frame, then closes before Identify. For a read-only authenticated smoke test, see [tests/live_bot.qq](../tests/live_bot.qq).
