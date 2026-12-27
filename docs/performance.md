# Throughput and memory

These are local replay measurements of [qqcord 0.1.0](https://github.com/a1eksis/qqcord/tree/v0.1.0) on an Apple M5 Max, macOS arm64, qq 0.8.20, native release builds. The first table gives the median of three fresh processes for each workload. Peak RSS includes the process, queues and fixtures. Times cover the measured loop. Reproduce the workload on your own host before sizing a deployment.

| Workload | Items | Time | Items/s | Peak RSS (MB) |
| --- | ---: | ---: | ---: | ---: |
| Mixed cache churn | 1,000,000 | 162.26 ms | 6,162,834 | 4.64 |
| Mixed cache churn | 10,000,000 | 1.652 s | 6,054,958 | 4.59 |
| Burst replay, 1,024 active members | 1,048,576 | 180.02 ms | 5,824,677 | 6.59 |
| One channel, retain 64 messages | 1,000,000 | 244.73 ms | 4,086,085 | 6.65 |
| One channel, retain 4,096 messages | 1,000,000 | 241.29 ms | 4,144,390 | 9.34 |
| Guild create, 8 channels each | 2,048 | 3.78 ms | 542,085 | 16.55 |
| Guild delete, same process | 2,048 | 1.03 ms | 1,994,157 | 16.55 |
| Members ingested in chunks of 1,000 | 1,000,000 | 329.01 ms | 3,039,375 | 278.53 |
| Member lookups, same process | 1,000,000 | 45.85 ms | 21,808,823 | 278.53 |
| Gateway, 1 shard | 1,000,000 | 494.13 ms | 2,023,750 | 2.15 |
| Gateway, 4 shards | 1,000,000 | 182.78 ms | 5,471,117 | 2.72 |
| Gateway, 8 shards | 10,000,000 | 988.61 ms | 10,115,212 | 8.81 |

## What the benchmarks exercise

- [State](../bench/state.qq) uses prebuilt Gateway data objects. The mixed loop rotates through 1,024 users and 64 channels. It adds a member, updates presence, connects voice, creates, edits and deletes a message, disconnects voice and removes the member. It checks the resulting removals. Each user leaves before the next joins. The memory figures measure churn. Long-lived large guilds require memory for each retained object.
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
build/state hot 1000000 64
build/state hot 1000000 4096
build/state guilds 2048
build/state members 1000000
build/gateway 1000000 1
build/gateway 1000000 4
build/gateway 10000000 8
```

Prefix each run with `/usr/bin/time -l` on macOS or `/usr/bin/time -v` on Linux to collect peak resident memory. macOS reports bytes and Linux reports KiB.

For a real bot, select only needed [intents](gateway.md), keep [message retention](state.md) bounded, and measure handler latency and queue pressure. Use [shards](sharding.md) for separate guild populations. One guild's traffic stays on its assigned shard. Schedule database work outside hot callbacks and give each REST worker its own [client fork](rest.md).

## Owned dispatch parsing

The [replay kit](https://github.com/a1eksis/qqcord/releases/download/v0.1.0/qqcord-replay-v0.1.0.tar.gz) includes the three parser programs and the transport checks below. Run `python3 run.py` as described in its README. Each process cycles through the same 1,024 prebuilt `MESSAGE_CREATE` envelopes, validates the event kind and accumulates the sequence, payload size and boundary bytes. All checksums matched. These are median nanoseconds per event across nine single-threaded runs with rotated launch order. Lower is faster.

| Envelope | Events per run | qqcord `gateway.parse` | Go `discordgo.Event` | Rust `serde_json` |
| --- | ---: | ---: | ---: | ---: |
| 418 bytes | 500,000 | 151.62 | 675.29 | 579.10 |
| 6,228 bytes with an embed | 50,000 | 697.26 | 4,639.82 | 1,753.05 |

QQ retains the owned envelope. Go 1.27.4 uses `encoding/json` with [DiscordGo](https://github.com/bwmarrin/discordgo/tree/f43dd94faaacd5b163e9e783f14b5bd8be639fc9) and `json.RawMessage`. Rust 1.100.1 uses `serde_json` 1.0.157 with an owned event name and `Box<RawValue>`. These implementations do different amounts of validation and copying. The comparison excludes typed payload decoding, networking, dispatch and application work.

## Transport checks

Run `sh transport/run.sh` in the replay kit. It uses synthetic data and ephemeral keys on loopback. Keep the matching qqcord checkout beside the scripts as described in the kit. No Discord credentials are needed.

- The TLS WebSocket peer sends one million messages per mode in batches of 64, pausing two milliseconds between batches. It splits one message in every 257, requests a reconnect halfway through and checks the Resume sequence. Each run verified every message in order, each new cache entry, eviction after 64 messages, heartbeats and control frames. Plain JSON, per-payload zlib and `zlib-stream` all passed. Pacing and local peer processing limit throughput.
- The HTTP client signs each request and verifies the returned command and component data. The load phase queues 16 requests across four persistent connections to the starter’s four workers. It checks private replies, disabled mentions and exact Unicode content for 10,000 echoes. The timings include signing and queueing. TLS and reverse proxy work are excluded.

| Gateway mode | Elapsed including Resume | Message frames before TLS | QQ peak RSS |
| --- | ---: | ---: | ---: |
| Plain JSON | 37.18 s | 419.90 MB | 2.80 MB |
| Payload zlib | 45.59 s | 282.92 MB | 3.06 MB |
| `zlib-stream` | 41.06 s | 23.13 MB | 3.47 MB |

The table shows one paced run per mode. Each included 3,892 split messages. The fixture repeats much of the same text across events, which helps streaming compression.

Across five HTTP runs, each batch of 10,000 echoes used 40 sockets in total. Median elapsed time was 862 ms. The median of the five p99 latencies was 2.88 ms, with individual p99 values from 0.88 to 5.67 ms. A separate [Caddy](interactions.md) HTTPS check passed 10,000 echoes and requests on either side of the idle timeout. These loopback figures exclude Discord and internet latency.
