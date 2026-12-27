# Persistent app data

Keep Discord's current state in [a cache per shard](state.md). Rebuild it on READY. Use `qqcord/storage` for small, explicitly saved values such as guild preferences, the last message you processed, or an app-defined JSON document. The library never automatically writes Gateway events or credentials.

```qq
import qqcord/storage
import std/json

save(store *storage.Store,guild_id,channel_id,message_id str)!storage.KvErr|badid uses alloc io sync:
 settings=f"guild/{guild_id}/settings"
 prefs=json.object()
 prefs.add_str("locale","en-GB")
 store.put(settings,prefs.finish())?
 checkpoint=f"channel/{channel_id}/last_processed"
 _=store.advance(checkpoint,message_id)?
```

Open the file once with `store=storage.open("bot.wal")?` and give each worker a `store.clone()`. All handles share one lock. The last one closes the file automatically. One process owns the file. Separate hosts need an external shared store or disjoint data files.

- `store.get(key)` returns an optional owned buffer. The bytes remain valid after another worker writes.
- `put` skips unchanged values. `put_batch(keys,values)` validates the batch before appending. `del` reports whether a value was removed.
- `advance(key,id)` accepts canonical decimal snowflakes and advances only if the new value is greater. Use one key per ordered resource. Advance after processing a contiguous page, since out-of-order completion can otherwise skip work. Gateway sequence numbers are session-specific and are unsuitable as snowflake cursors.
- `stats()` reports live entries, log bytes, obsolete bytes, recovered frames and truncated bytes. `compact()` rewrites only live entries. At the configured size or frame limit, the store compacts obsolete frames and retries once. Leave room for appends and compact off the request path. Increase the limits on reopen if live data fills the log.

## Recovery

This uses qq 0.8.21's [std/kv](https://github.com/qq-core/qq/blob/v0.8.21/std/kv.qq) with a CRC-framed local write-ahead log. The defaults are 256 MiB and one million retained frames. The live index and values fit in memory. Reads and writes are synchronous. Batch checkpoints at a rate appropriate to the workload.

Opening a damaged log fails by default. After backing up the file, `storage.open(path,recover=true)` permits truncation from the first bad frame. Check `stats().truncated_tail_bytes`. Writes have process-crash recovery without a power-loss durability guarantee. Recovery can keep a complete prefix of a batch. For cross-key transactions or multiple writers across processes use a transactional database.
