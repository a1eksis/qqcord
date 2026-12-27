# Ordered Gateway listeners

Use `gateway.run` directly for a single handler. To register several functions, create one `events.dispatcher<C>()` per shard. The type `C` is the context each listener borrows alongside the event. Here it is the live connection.

```qq
import qqcord/events
import qqcord/gateway

announce(conn const *gateway.Connection,event const *gateway.Event) bool uses alloc io sync:
 activity=gateway.presence("threads",gateway.Activity.watching) !_: return false
 conn.update_presence(activity) !_: return false
 true

observe(conn const *gateway.Connection,event const *gateway.Event) bool uses io:
 puts(event.name())
 true

run(token str)!gateway.Error uses alloc io net sync:
 bus=events.dispatcher<gateway.Connection>()
 _=bus.on("READY",announce,once=true)
 _=bus.on("*",observe)
 gateway.run(token,.{},|conn,event|bus.dispatch(&conn,&event))?
```

In this example `announce` runs on the first `READY`. Then `observe` receives that dispatch and every subsequent one. The default intent mask is zero. Choose the [Gateway intents](gateway.md#choose-intents) needed for your [event names](https://docs.discord.com/developers/events/gateway-events).

- Exact names and `"*"` share registration order. Each registration has its own ID, even if you reuse a function. Call `bus.cancel(id)` between dispatches to remove one registration.
- A listener returning `false` stops the current dispatch. Returning that result to `gateway.run` stops the shard. A one-shot listener is removed only after it runs, even if it returns `false`.
- Listeners run synchronously. The dispatcher stores function pointers and copies names. Both arguments are borrowed for the call. Keep mutable state in the enclosing Gateway handler or pass a context with a `std/sync` atomic or `std/par` shared lock.

## Replay an event offline

```qq
import qqcord/events
import qqcord/gateway
import std/sync

count(total const *sync.Atomic,event const *gateway.Event) bool uses sync:
 _=total.inc()
 true

test "cancel a listener after one message":
 bus=events.dispatcher<sync.Atomic>()
 total=sync.atomic(0)
 id=bus.on("MESSAGE_CREATE",count)
 event=gateway.parse("{\"op\":0,\"s\":1,\"t\":\"MESSAGE_CREATE\",\"d\":{}}")?
 assert(bus.dispatch(&total,&event))
 assert(bus.cancel(id))
 assert(bus.dispatch(&total,&event))
 assert(total.load()==1)
```

## Active threads in one channel

Pass the body of [List Active Guild Threads](https://docs.discord.com/developers/resources/guild#list-active-guild-threads) from `routes.get_active_guild_threads(guild_id)` or the `event.data()` of a [THREAD_LIST_SYNC](https://docs.discord.com/developers/events/gateway-events#thread-list-sync) to `events.active_threads`. The result preserves input order and joins the current user's memberships by thread ID. The row fields borrow the JSON, so keep its owner alive. A missing membership yields `none`.

```qq
import qqcord/events

test "list the threads under channel 10":
 raw="{\"threads\":[{\"id\":\"20\",\"parent_id\":\"10\"}],\"members\":[]}"
 rows=events.active_threads(raw,"10")?
 assert(rows.len==1&&rows[0].id=="20"&&rows[0].member==none)
```

## Display labels

Use `locale.name("en-GB")` for a [Discord locale](https://docs.discord.com/developers/reference#locales), `interactions.kind_name(interaction.kind)` for the incoming interaction and `commands.option_name(input.kind)` for a command option. Unknown codes return `none`. For example, `locale.name(code) ??code` preserves an unfamiliar language code.
