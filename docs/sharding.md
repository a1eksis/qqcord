# Run all Gateway shards in one process

`shards.run` reads [Get Gateway Bot](https://docs.discord.com/developers/events/gateway#get-gateway-bot), starts the recommended shards in order and joins them on shutdown. Give it the raw bot token and a factory. The factory runs once per shard on the calling thread. Each returned value moves to its own handler thread.

```qq
import qqcord/gateway
import qqcord/intents
import qqcord/rest
import qqcord/shards
import qqcord/state
import std/os

struct Bot: id,count uint,client rest.Client

Bot.handle(cache *state.Cache,conn gateway.Connection,event gateway.Event) bool uses alloc io net sync:
 cache.apply(event.name(),event.data()) !_: return false
 if event.name()=="READY": puts(f"Shard {id} of {count} ready")
 true

main()!shards.Error uses alloc io net sync:
 token=os.env("DISCORD_TOKEN") else badtoken
 client=rest.bot(token)?
 shards.run(token,.{intents=intents.GUILDS},|id,count| Bot{id,count,client.fork()})?
```

Set `DISCORD_TOKEN` through your service manager. Start one instance per bot. The example uses `client.fork()` to give each handler a separate HTTPS pool while sharing rate limit reservations. Omit the client for a receive-only bot.

## Route work

- Each handler receives events in dispatch order and keeps its fields and cache across reconnects. Call `cache.apply(event.name(),event.data())` for the events you want to cache. Message history defaults to zero. Pass `messages_per_channel=64` to `shards.run` to keep the last 64 messages per channel.
- Use `gateway.shard_for(guild_id,count)?` to find the shard for a guild. Discord routes DMs, entitlement and subscription events to shard zero. See [sharding](https://docs.discord.com/developers/events/gateway#sharding).
- Each live shard has a handler thread and a socket thread. The socket thread processes heartbeats and commands independently. The bounded queue holds 128 events or 32 MiB of payloads, whichever fills first. A full queue allows one pending event up to 100 ms to enter. If it stays full, the group returns `slowconsumer`. Hand expensive work to a bounded queue and keep its overload behavior explicit.
- Return `true` to keep receiving. Returning `false`, closing a shard with `conn.disconnect`, or canceling the optional `ctx` stops the entire group. A fatal failure on any shard cancels its peers and returns the first reported error. Shutdown waits for handlers and in-flight I/O, so bound your own RPCs.

## Control startup

For a preflight check, call `plan=shards.discover(token)?` or `plan=shards.parse(response.body())?` after checking an existing `routes.get_bot_gateway()` response. Inspect `plan.shards`, `plan.max_concurrency`, `plan.total`, `plan.remaining` and `plan.reset_after_ms`, then use `plan.run(token,cfg,make)?` once. The reset delay is relative. Get a fresh plan for each launch.

Leave `cfg.shard_id` at zero. A positive `cfg.shard_count` overrides the recommended count. The count stays fixed for the lifetime of the group. For [compressed transport](gateway.md#configure-shards-and-reconnects), set either `cfg.zstd_stream=true` or `cfg.zlib_stream=true`. Each socket gets its own decoder and a fresh history on reconnect. Follow Discord's [large bot sharding requirements](https://docs.discord.com/developers/events/gateway#sharding-for-large-bots) when overriding.

The scheduler admits the first `max_concurrency` shards together. Each subsequent batch waits for the preceding batch's Identify attempts. Shards with the same `shard_id % max_concurrency` wait at least five seconds between Identify writes. A reconnect that needs a fresh session competes for the same quota. A Resume bypasses it. See [Identify concurrency](https://docs.discord.com/developers/events/gateway#sharding-max-concurrency).

Each fresh dial reserves one [session start](https://docs.discord.com/developers/events/gateway#session-start-limit-object). Failures before Identify release it. An attempted Identify consumes it even when the write fails. Exhausted workers wait until the reported reset or cancellation. Subsequent daily windows start on first use and use the plan's total. The scheduler retries transient connection errors with jitter and stops after five consecutive fresh attempts without an established session.

The quota is shared inside one group. For multi-process deployments, coordinate session starts across hosts and use [individual Gateway sessions](gateway.md#configure-shards-and-reconnects). Running two groups with the same token creates independent counters.

## Replay a million dispatches offline

```sh
qq build -t native --release -o /tmp/qqcord-dispatch bench/gateway.qq
/tmp/qqcord-dispatch 1000000 1
/tmp/qqcord-dispatch 4000000 4
```

The arguments are total messages and concurrent shards. The [benchmark](../bench/gateway.qq) builds a fresh JSON envelope per message, runs the Gateway parser and worker queues, and checks every sequence number before reporting aggregate events per second. It fails on loss or reordering. It excludes Discord, TLS, WebSocket framing, rate-limited startup and application work. Use [the state benchmark](../bench/state.qq) to measure cache updates separately.
