# Throughput and memory

These are local replays on an Apple M5 Max running macOS arm64. Each value in the table is the median **nanoseconds per item** from six fresh native release processes. Lower is faster. All three builds use the same [cache](../bench/state.qq) and [Gateway](../bench/gateway.qq) workloads. Each launch order runs once.

| Workload | Items | qqcord 0.2.1 / QQ 0.8.20 | qqcord 0.2.1 / QQ 0.8.21 | qqcord 0.3.0 / QQ 0.8.21 |
| --- | ---: | ---: | ---: | ---: |
| Member ingestion | 1,000,000 | 322.86 | 340.53 | 261.63 |
| Member lookup | 1,000,000 | 53.62 | 66.13 | 37.96 |
| Mixed cache churn | 1,000,000 | 160.49 | 159.81 | 158.73 |
| One channel retaining 4,096 messages | 1,000,000 | 239.98 | 237.85 | 234.88 |
| Gateway, 1 shard | 1,500,000 | 544.91 | 539.22 | 441.69 |
| Gateway, 4 shards | 4,000,000 | 216.61 | 159.71 | 147.17 |

On the same SDK, ingestion took 23% less time per member. The array iterator validates each complete row, so the ID lookup can stop at the first matching key. Putting the user and ID last in a separate replay left little difference. Median peak RSS for a million cached members was 278 MB. Mixed churn used 4.65 MB and message retention used 9.34 MB.

Gateway workers publish the number of bytes released by the handler queue. The socket worker can usually check the remaining capacity locally. Single-shard replay took 18% less time per dispatch on the same SDK. This host also ran other workloads. The four-shard results varied with scheduling and allocator activity, with peak RSS ranging from 2.64 to 19.87 MB in the six 0.3.0 runs. The lookup loop itself was unchanged. Measure on your own host before sizing a deployment.

[Earlier runs](https://github.com/a1eksis/qqcord/blob/v0.1.0/docs/performance.md) include eight shards, guild removal and burst traffic.

## Reading member IDs

The [cache](../src/_state_data.qq) validates each row with the array iterator. QQ 0.8.24’s `json_pull` lets it stop at the first user ID without scanning the rest of the nested user object again.

In six paired native release runs of `build/state members 1000000` on the same Mac, the median fell from 298 to 274 ns per member. Both versions used QQ 0.8.24 and the same [benchmark](../bench/state.qq). Only the ID reader changed. Peak RSS stayed near 279 MB. With the user object and ID last in a separate 300,000-member replay, the median fell from 335 to 308 ns per member.

## Refreshing a million members

The [member refresh](../bench/state.qq) seeds a million members and then applies a full update to each. Changing `mute` from `false` to `true` lets the new record fit in the original buffer. The benchmark checks every member after timing. It builds batches of 1,000 events outside the timer.

| QQ SDK | qqcord | Peak RSS | Time per update |
| --- | --- | ---: | ---: |
| 0.8.23 | 0.4.0 | 406 MB | 643 ns |
| 0.8.23 | [0.3.2](https://github.com/a1eksis/qqcord/tree/v0.3.2) | 406 MB | 952 ns |
| 0.8.21 | 0.3.2 | 406 MB | 1,144 ns |
| 0.8.21 | [0.3.1](https://github.com/a1eksis/qqcord/tree/v0.3.1) | 1,064 MB | 1,274 ns |

Compare versions within each SDK. The two pairs were measured separately. Each row gives the median of six native release runs on the same Mac, alternating launch order. Use the same `bench/state.qq` in both checkouts. Peak RSS covers the whole process, including the initial load.

In 0.4.0 the [cache](../src/_state_data.qq) keeps up to twelve fields on the stack, up from eight. The full member update now fits without building a lookup table. On QQ 0.8.23 this cut the median time per update by 32%. Over eight shorter runs per build with 2,097,152 events each, both versions had medians near 140 ns per mixed event and 145 ns per burst event. Median voice updates went from 200 to 202 ns. The middle half of the timings overlapped in all three workloads.

The memory drop in 0.3.2 came from reusing the original buffer when the result fits and doing so saves at least as many bytes as it copies. Growing records still take ownership of the new buffer.

## Updating an existing voice state

With QQ 0.8.21, replacing the cached buffer in the existing map slot reduced the median from 235.15 to 224.09 ns per update. Mixed cache churn measured 155.88 and 155.70 ns per event. Both builds used about 6 MB of peak resident memory during the voice replay.

These are eight runs per build on the same Mac, rotating launch order. To compare [0.3.0](https://github.com/a1eksis/qqcord/tree/v0.3.0) with 0.3.1, use the same [benchmark file](../bench/state.qq) in both checkouts. Run each with `voice 2097152` and `mix 2097152`.

## What the benchmarks exercise

- [State](../bench/state.qq) uses prebuilt Gateway data objects. The mixed loop rotates through 1,024 users and 64 channels. It adds a member, updates presence, connects voice, creates, edits and deletes a message, disconnects voice and removes the member. It checks the resulting removals. Each user leaves before the next joins. The memory figures measure churn. Long-lived large guilds require memory for each retained object.
- Voice replay starts 4,096 cached users in a third channel, then moves each user between two channels. It checks every final record. The timed loop excludes the initial joins and sends no audio.
- Burst replay uses the same eight event kinds, grouped by kind. All 1,024 members coexist before removals. Each channel retains 16 messages until the delete batch. Both mixed runs start with a populated channel index and check the final member count and last message ID.
- The hot channel cycles through 8,192 distinct IDs. Each new arrival evicts the oldest entry after the configured window fills. It checks the newest and evicted messages and the channel’s last message ID. Lookups and eviction use an ID index and linked ordering, so retaining more history primarily affects memory.
- The guild loop seeds READY placeholders before timing, applies a snapshot per guild and removes each guild using an ID-only payload. Guild-local channel indexes avoid sweeping all shards or all channels during removal.
- The member replay consumes 1,000 Gateway member chunks, retaining a million distinct records with a user, nickname, join timestamp, role and flags. One chunk is built at a time outside the measured interval. The lookup loop formats each ID as a decimal string, checks the corresponding record is present, then verifies guild removal after timing. The table counts member records for these two rows.
- [Gateway](../bench/gateway.qq) constructs a fresh message envelope and passes it through the real parser, queues and callback dispatch. It fails on loss or a sequence mismatch. Each shard uses an in-memory peer. Timing includes worker startup. TLS, WebSocket framing, Discord, storage, state updates and application work are outside this measurement.

## Reproduce the cache and Gateway loops

```sh
mkdir -p build
qq build --release -t native -o build/state bench/state.qq
qq build --release -t native -o build/gateway bench/gateway.qq
build/state mix 1000000
build/state mix 10000000
build/state burst 1048576
build/state voice 2097152
build/state hot 1000000 64
build/state hot 1000000 4096
build/state guilds 2048
build/state members 1000000
build/state refresh 1000000
build/gateway 1500000 1
build/gateway 4000000 4
build/gateway 10000000 8
```

Prefix each run with `/usr/bin/time -l` on macOS or `/usr/bin/time -v` on Linux to collect peak resident memory. macOS reports bytes and Linux reports KiB.

To sample a native build on macOS, compile with symbols and frame pointers. Use an ordinary release build for timings.

```sh
qq build --profile -t native -o build/gateway-profile bench/gateway.qq
build/gateway-profile 10000000 1 &
pid=$!
sample "$pid" 2 1 -file build/gateway.sample
wait "$pid"
```

On x86-64 or ARM64 Linux, capture a state replay with QQ’s profiler. Choose a new file for each recording. The `--allocations` build counts calls and requested bytes, including reallocations. Measure peak resident memory separately.

```sh
qq profile --save build/state.json bench/state.qq -- voice 2097152
qq profile --allocations --save build/allocations.json bench/state.qq -- voice 8192
qq profile --report build/state.json --top 20
```

You can also read these files on macOS. `qq profile --compare before.json after.json` requires matching settings and identical program output. The replay prints timings, so inspect its reports separately.

For a real bot, select only needed [intents](gateway.md), keep [message retention](state.md) bounded, and measure handler latency and queue pressure. Use [shards](sharding.md) for separate guild populations. One guild's traffic stays on its assigned shard. Schedule database work outside hot callbacks and give each REST worker its own [client fork](rest.md).

## Owned dispatch parsing

The [v0.3.0 replay kit](https://github.com/a1eksis/qqcord/releases/download/v0.3.0/qqcord-replay-v0.3.0.tar.gz) contains the cross-language comparison and loopback fixtures. Follow its README to check out qqcord alongside them. The kit uses synthetic data and temporary keys. It requires no Discord credentials.

Run `python3 run.py` to compare parsing an owned event. Each program cycles through the same 1,024 prebuilt `MESSAGE_CREATE` envelopes, verifies the event name and accumulates the sequence, payload size and boundary bytes. All checksums matched. These are median nanoseconds per event across nine single-threaded runs with rotated launch order.

| Envelope | Events per run | qqcord `gateway.parse` | Go `discordgo.Event` | Rust `serde_json` |
| --- | ---: | ---: | ---: | ---: |
| 418 bytes | 500,000 | 147.23 | 647.74 | 560.90 |
| 6,228 bytes with an embed | 50,000 | 633.96 | 4,512.61 | 1,710.83 |

QQ 0.8.21 retains the owned envelope. Go 1.27.4 uses `encoding/json` with [DiscordGo](https://github.com/bwmarrin/discordgo/tree/f43dd94faaacd5b163e9e783f14b5bd8be639fc9) and `json.RawMessage`. Rust 1.100.1 uses `serde_json` 1.0.157 with an owned event name and `Box<RawValue>`. They differ in validation and copying. The comparison excludes typed payload decoding, networking, dispatch and application work.

## Transport checks

Run `sh transport/run.sh` in the replay kit. It measures the time from calling `conn.voice` to the worker confirming a local TLS write. In a 40-command run the median was 19 µs and p95 was 25 µs. A worker waiting for incoming data wakes as soon as the handler queues a command. Discord’s network and response time are outside this measurement.

The TLS peer then sends one million messages per mode in batches of 64 with a two-millisecond pause. It splits one message in every 257 and requests a reconnect halfway through. The client checks every sequence, payload, cache insertion, eviction after 64 messages, heartbeat and Resume. The table shows one paced run per mode. Repetition in the fixture helps streaming compression.

| Gateway mode | Elapsed including Resume | Message frames before TLS | QQ peak RSS |
| --- | ---: | ---: | ---: |
| Plain JSON | 42.36 s | 419.90 MB | 3.15 MB |
| Payload zlib | 58.93 s | 282.92 MB | 3.23 MB |
| `zlib-stream` | 45.84 s | 23.13 MB | 3.39 MB |
| `zstd-stream` | 44.07 s | 17.54 MB | 15.86 MB |

## Signed interactions

The last step sends signed requests to the unmodified HTTP starter. It checks ping, invalid signatures, stale timestamps, duplicate keys, a command and a button. It then verifies private replies, disabled mentions and exact Unicode content for 10,000 echoes. The client queues 16 requests across four persistent connections to four workers.

Across five runs each batch used 40 sockets in total. Median time for 10,000 echoes was 478 ms. The median of the five p99 latencies was 0.72 ms, ranging from 0.70 to 1.33 ms. Timings include local signing, queueing and response parsing. TLS and reverse proxy work are excluded.
