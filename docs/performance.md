# Throughput and memory

These are local replay measurements on an Apple M5 Max, macOS arm64, qq 0.8.20, native release builds. Each row gives the median of three fresh processes. Peak RSS includes the process, queues and fixtures. Times cover the measured loop. Reproduce the workload on your own host before sizing a deployment.

| Workload | Items | Time | Items/s | Peak RSS (MB) |
| --- | ---: | ---: | ---: | ---: |
| Mixed cache churn | 1,000,000 | 204.28 ms | 4,895,361 | 4.47 |
| Mixed cache churn | 10,000,000 | 2.043 s | 4,894,336 | 4.52 |
| One channel, retain 64 messages | 1,000,000 | 233.27 ms | 4,286,877 | 6.64 |
| One channel, retain 4,096 messages | 1,000,000 | 233.58 ms | 4,281,280 | 9.31 |
| Guild create, 8 channels each | 2,048 | 4.15 ms | 493,493 | 16.11 |
| Guild delete, same process | 2,048 | 1.96 ms | 1,044,365 | 16.11 |
| Members ingested in chunks of 1,000 | 1,000,000 | 314.56 ms | 3,179,013 | 278.23 |
| Member lookups, same process | 1,000,000 | 34.98 ms | 28,585,312 | 278.23 |
| Gateway, 1 shard | 1,000,000 | 481.11 ms | 2,078,544 | 2.13 |
| Gateway, 4 shards | 1,000,000 | 164.92 ms | 6,063,619 | 2.65 |
| Gateway, 8 shards | 10,000,000 | 945.24 ms | 10,579,312 | 15.79 |

### What the benchmarks exercise

- [State](../bench/state.qq) uses prebuilt Gateway data objects. The mixed loop rotates through 1,024 users and 64 channels. It adds a member, updates presence, connects voice, creates, edits and deletes a message, disconnects voice and removes the member. It checks the resulting removals. Each user leaves before the next joins. The memory figures measure churn. Long-lived large guilds require memory for each retained object.
- The hot channel cycles through 8,192 distinct IDs. Each new arrival evicts the oldest entry after the configured window fills. It checks the newest and evicted messages. Lookups and eviction use an ID index and linked ordering, so retaining more history primarily affects memory.
- The guild loop seeds READY placeholders, applies a snapshot per guild and removes each guild. Guild-local channel indexes avoid sweeping all shards or all channels during removal.
- The member replay consumes 1,000 Gateway member chunks, retaining a million distinct records with a user, nickname, join timestamp, role and flags. One chunk is built at a time outside the measured interval. The lookup loop formats each ID as a decimal string, checks the corresponding record is present, then verifies guild removal after timing. The table counts member records for these two rows.
- [Gateway](../bench/gateway.qq) constructs a fresh message envelope and passes it through the real parser, queues and callback dispatch. It fails on loss or a sequence mismatch. Each shard uses an in-memory peer. Timing includes worker startup. TLS, WebSocket framing, Discord, storage, state updates and application work are outside this measurement.

### Reproduce

```sh
mkdir -p build
qq build --release -t native -o build/state bench/state.qq
qq build --release -t native -o build/gateway bench/gateway.qq
build/state mix 1000000
build/state mix 10000000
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
