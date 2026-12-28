# Discord REST API

`qqcord/routes` exposes one function per v10 operation. Each returns a small `route.Route` borrowing its arguments. The route contains the HTTP method, path template, expected authorization and optional rate-limit key. Keep the arguments alive through the request. Log only the template (`r.pattern`) when an endpoint contains tokens.

## Read the fields you need

```qq
import qqcord/lib as discord
import qqcord/routes
import std/serde

struct User: id str,username Buf,bot ?bool

my_name(client *discord.Client) Buf!discord.Error|api|serde.SerdeErr uses alloc io net sync:
 resp=client.request(routes.get_my_user())?
 user=discord.decode<User>(&resp)?
 user.username.take()
```

`decode<T>` checks the HTTP status, then reads the fields you declared. Use `discord.project<T>(raw)?` to read a Gateway payload the same way. Fields like `bot ?bool` can be absent or null. Missing required fields, duplicate requested keys and invalid JSON are errors. Extra fields are skipped. A `str` borrows unescaped text from the source. A `Buf` owns decoded text including escaped Unicode. Use `std/json` for variable-length response arrays and unions.

- `discord.expect(resp)?` consumes a successful response and returns its body. A 204 yields an empty buffer.
- `discord.check(&resp)?` keeps the response intact. Read `resp.status`, `resp.header("...")`, `discord.code(&resp)` and `resp.body()` to handle structured errors. The transport returns non-2xx statuses to the caller.
- Pass decimal strings for snowflakes, including values above the JavaScript safe integer range. `snowflake.timestamp_ms` and `snowflake.cursor` convert between IDs and Unix millisecond boundaries.
- Pass decoded path segments. For example, pass `"✅"` or `"wave:123"` as the reaction name.

## Optional parameters

Use a QQ record for the parameters you want to send. `discord.query` URL-encodes the pairs without a leading `?` and skips absent values. An array or slice repeats its key. Pass a single string when the endpoint calls for a comma-separated list.

```qq
import qqcord/lib as discord
import qqcord/routes

struct Page: before,after ?str,limit uint

test "page through messages":
 query=discord.query(Page{before="123" limit=50})
 r=routes.list_messages("456")
 assert(r.path(query)?=="/channels/456/messages?before=123&limit=50")
```

`discord.body` omits optional fields set to `none`. It preserves empty strings, empty lists, `false` and zero. To explicitly clear a nullable field, give a nested optional an absent inner value. Use `type_` for `type`, `uses_` for `uses` and `errors_` for `_errors` in a field validation response. All other names keep their spelling.

Plain enum values serialize as their variant names. Use integers for Discord’s numeric codes. Enums with a payload or a custom `close()` are rejected at compile time.

```qq
import qqcord/lib as discord

struct MemberEdit: nick ? ?str,mute ?bool

test "clear a nickname without touching mute":
 edit=MemberEdit{}
 assert(discord.body(edit)?=="{}")
 clear ?str=none
 edit.nick=clear
 body=discord.body(edit)?
 assert(body=="{\"nick\":null}")
 patch=discord.project<MemberEdit>(body)?
 assert(patch.nick!=none&&patch.nick?==none&&patch.mute==none)
```

Pass `&edit` to `discord.body` or `discord.query` to keep using a record that owns buffers. Passing the record by value moves those buffers. Both functions return a new buffer. Send either or both with `client.request(route,body,query=query)?`.

Text fields accept `str` and `Buf`, even in a nullable record. With `? ?Buf`, an explicit null writes `null` in a JSON body and omits the key in a query. Arrays and slices can contain borrowed or owned text. For a `Vec<Buf>`, pass `items[..]` to a `const []Buf` field to keep ownership of the buffers. For the default mention policy, use `messages.draft` below.

## Write messages

`client.send(channel_id,text)?` sends plain text and returns the created message JSON. `messages.draft()` starts an extensible JSON object. These helpers suppress parsed mentions. Raw JSON supplied to `client.request` is sent as written.

```qq
import qqcord/messages
import qqcord/rest
import qqcord/routes
import qqcord/upload

publish(client *rest.Client,channel_id str) Buf!rest.Error|api|badembed uses alloc io net sync:
 detail=messages.field("State","Ready",inline=true)?
 card=messages.embed("Deployment","All checks passed.",0x2da36c,[detail.finish()])?
 cards=messages.embeds([card.finish()])?
 msg=messages.draft()
 msg.add_raw("embeds",cards)
 report=upload.File{"report.txt","All checks passed.\n","text/plain"}
 resp=client.request(routes.create_message(channel_id),msg.finish(),files=[report])?
 rest.expect(resp)?
```

- `messages.reply(id,text,soft=true)?` produces a draft that can fall back to a normal message if the target vanished. `messages.forward(source_channel,id)?` builds a snapshot reference.
- `messages.poll("When?",["Today","Tomorrow"],hours=12)?` returns the object to put in the draft's `poll` field. `messages.bulk_delete(ids)?` validates 2–100 unique IDs. Discord checks message age.
- For a partial edit, omit unchanged fields. Passing an empty string explicitly clears content. Pass `reason=` as unencoded UTF-8 for operations that support audit log reasons.
- `files=` uses `payload_json` plus numbered file parts. Use `upload.form` and `client.raw` for named multipart parts. Use [components](interactions.md) for action rows and Components V2.

## Authorization and networking

Create a client once per worker. `rest.bot(token)?` and `rest.bearer(token)?` take a raw token. `rest.anonymous()` works for public endpoints, tokenized webhooks and interaction callbacks. Authenticated clients omit credentials on anonymous routes. To mix identities, keep separate clients. See [OAuth2](oauth2.md).

`worker=client.fork()` gives a worker a separate HTTPS pool, a copy of the current settings and the same rate limiter. Reuse the worker. HTTPS uses qq's TLS 1.3 client with certificate and host validation. Supply a trusted PEM bundle or CA directory via `bundle_path` if needed. Requests advertise gzip, with a bound on both compressed and expanded bytes. Defaults are 16 MiB for a response and a 30-second timeout per attempt. `client.raw_with` accepts a trusted alternative transport implementing the `std/http_tls.Client.request` signature.

```qq
import qqcord/rest
import qqcord/routes
import std/context
import std/time

channels(bot *rest.Client,guild_id str) Buf!rest.Error|api uses alloc io net sync:
 deadline=context.with_timeout(none,time.from_sec(3))
 opts=rest.Options{locale="en-GB" ctx=&deadline retry_5xx=1}
 resp=bot.request(routes.list_guild_channels(guild_id),options=opts)?
 rest.expect(resp)?
```

`rest.Options.headers` accepts a slice of `rest.Header{name,value}`. Managed fields, framing overrides and control characters are rejected. Cancellation stops waits and prevents another request. In-flight synchronous I/O observes its timeout. DNS and system certificate checks can take longer.

## Rate limits and retries

The client learns [Discord buckets](https://docs.discord.com/developers/topics/rate-limits) from response headers. A shared limiter reserves remaining quota before each exchange. The lock covers bookkeeping only. Requests to separate channel, guild and webhook IDs can proceed independently. The first response supplies the initial quota. If a 429 arrives before Discord identifies the bucket, its wait survives later bucket discovery. Independent processes need their own coordination.

- The client retries confirmed HTTP 429 responses up to `client.retries` times (default 2). `client.max_wait_ms` bounds aggregate waiting per request (default 60,000). A known delay over budget fails with `ratelimited` before sending. If the server just responded and a retry is unaffordable, the caller keeps the HTTP response.
- A network failure might follow a successful write. The client never automatically replays transport errors. Only set `options.retry_5xx` for calls that can be repeated safely. The default is zero.
- Inspect `client.limiter.wait_ms(route)` without reserving quota. To group routes manually, assign a nonempty `route.bucket` key, including any major resource partition. A standalone `limits.new()` exposes `reserve` and `observe` for independent transports. The built-in client handles both.
