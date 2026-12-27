# Gateway state

Use one `qqcord/state` cache per shard. Pass [Gateway dispatches](https://docs.discord.com/developers/events/gateway-events) in arrival order, including `READY`. The cache owns the JSON it keeps. A lookup returns a borrowed view valid until the next mutation. Copy a result with `str.buf_from(view)` before storing it, sending it to a worker or applying another event.

```qq
import qqcord/state
import std/str

test "keep an earlier version":
 c=state.cache(messages_per_channel=64)
 c.apply("MESSAGE_CREATE","{\"channel_id\":\"10\",\"id\":\"42\",\"content\":\"first\"}")?
 before=str.buf_from(c.message("10","42")?)
 c.apply("MESSAGE_UPDATE","{\"channel_id\":\"10\",\"id\":\"42\",\"content\":\"edited\"}")?
 assert(before.as_str()!=c.message("10","42")?)
```

Inside a Gateway callback, call `c.apply(event.name(),event.data())` and handle `badevent`. Unknown dispatch names are ignored. Inputs are raw `d` objects. Use canonical decimal strings for snowflake arguments. The cache is local to its owner and does not synchronize concurrent writes or fetch missing data.

## What the cache retains

| Lookup | Behavior |
| --- | --- |
| `me()` | Current user JSON. Empty before `READY` or `USER_UPDATE`. |
| `guild(id)` | Guild fields, roles, emoji and stickers. The five large collections below have separate indexes. |
| `channel(id)` | Channels and active threads. `state.is_thread(raw)` recognizes types 10, 11 and 12. |
| `member(guild,user)`, `presence(guild,user)`, `voice_state(guild,user)` | Separate records. A voice disconnect clears its record. A member removal also clears presence, voice and known thread memberships. |
| `thread_member(thread,user)` | Membership from inline thread data, list sync or member updates. |
| `role(guild,id)`, `emoji(guild,id)`, `sticker(guild,id)` | Individual objects from the current guild arrays. |
| `message(channel,id)` | Only retained messages. Edits merge into existing entries without changing their order. |

Missing objects return `none`. `permissions(user,channel)` uses parent overwrites for threads. It reports `missing` if a required snapshot is absent, including a channel known only from a message. `color(guild,user)` uses the highest applicable colored role. Incomplete permission data can produce `badpermissions`.

`READY` starts a new cache session. A resumed connection keeps its state. A supplied `unavailable` flag must be boolean. An unavailable guild keeps its prior records until a fresh [guild snapshot](https://docs.discord.com/developers/events/gateway-events#guild-create) arrives. A full snapshot replaces the indexed collections and keeps the message windows of surviving channels. Before a guild snapshot arrives, deleting a channel or its last retained message preserves unrelated member, presence and voice records. Leaving a guild releases its entries. Channel deletion also drops its threads. Explicit archive updates evict the thread and its history.

[Thread list sync](https://docs.discord.com/developers/events/gateway-events#thread-list-sync) replaces active threads for the supplied parent IDs. Omitted `channel_ids` covers the whole guild. An empty array covers no parents. A surviving thread keeps messages and known memberships of other users. The current user's membership follows the new sync. Conflicting guild IDs and mismatched nested user IDs in thread member additions return `badevent` before changing the affected records.

Member and presence coverage depends on [intents and guild size](https://docs.discord.com/developers/events/gateway-events#guild-create). Member chunks extend the cache. An online presence can supply only a user object, without roles. Patches retain omitted fields, including partial user data. Explicit `null` and replacement arrays take effect. Read merged objects by key because field order can change. Local edits use `remove_presence(guild,user)`, `set_emoji(guild,doc)` and `remove_emoji(guild,id)`. `GUILD_EMOJIS_UPDATE` replaces the full list.

## Sizing and replay

Message retention defaults to zero. A positive limit applies **per channel** in dispatch order, without a time limit. An edit for an evicted message is ignored. Deletes release retained payloads. `last_message_id` tracks message creation even with retention off. For forum and media channels, it tracks newly created posts.

Message indexing, unlinking and eviction take constant time on average, plus JSON processing. Bulk deletes scale with the supplied IDs. Guild replacement and deletion visit only that guild's channel index. Thread sync can scan that guild’s channels. Member removal visits only threads with cached memberships and skips this step when no such threads remain. Role and expression lookups scan their guild arrays. Cached data covers dispatched resources and the fields above. Use REST for authoritative data after a gap or for resources outside this scope.

Run `qq d src/state.qq src/_state_data.qq` for offline tests. The [native replay](../bench/state.qq) measures local cache work, excluding fixture generation and network I/O.
