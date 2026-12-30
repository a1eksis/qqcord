# Self-hosting Discord interactions

[examples/app.qq](../examples/app.qq) serves `/ping` and `/echo text`. Both reply privately with mentions disabled. Discord delivers interactions through either an [HTTPS endpoint or the Gateway](https://docs.discord.com/developers/interactions/overview). Pick one per application. The HTTP listener needs only the public key for incoming requests.

## Run the example

1. Install the app in a test guild with the `applications.commands` scope. Copy its **Public Key** from the [Developer Portal](https://discord.com/developers/applications). Keep the bot token in your secret manager.
2. Build with QQ 0.8.24 from the repository root. Start the server with `DISCORD_PUBLIC_KEY` set to those 64 hexadecimal digits.

```sh
qq build -t native --release -o bot examples/app.qq
./bot http
```

3. Proxy `https://bot.example.com/interactions` to `http://127.0.0.1:8080/interactions`. Replace the hostname and preserve the original request body and both signature headers. For example, [Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) can use this configuration.

```caddyfile
bot.example.com {
    reverse_proxy /interactions 127.0.0.1:8080 {
        transport http {
            max_conns_per_host 4
            keepalive 500ms
        }
    }
}
```

4. Save the HTTPS URL as the app's **Interactions Endpoint URL**. Discord verifies it with a signed ping. To register the two [guild commands](https://docs.discord.com/developers/interactions/application-commands), run `./bot register` once in a separate process with `DISCORD_APPLICATION_ID`, `DISCORD_GUILD_ID` and `DISCORD_TOKEN` set. This creates or replaces only the two same-named slash commands in that guild. If the second request fails, the first can already have succeeded. Running the command again updates both.
5. Invoke `/ping` and `/echo text:hello` in the guild. The server process needs no bot token. Use `PORT` and `QQCORD_HOST` to change the listening address. Keep the listener private behind your proxy.

## What the server does

- `server.listen(key, port, handler)` binds to loopback by default. `while true: bot.accept()?` submits one connection per iteration to a bounded pool. Four workers run by default. Handlers can run concurrently. Keep mutable state synchronized and give each worker its own REST client.
- Each worker handles up to 256 requests on a connection and waits up to one second between requests. The server ends reuse on errors or when other clients are queued. For HTTP/1.1, limit total upstream connections to the worker count across all proxies. Set the proxy’s idle timeout below one second so it retires idle sockets first. Buffer slow uploads at the proxy.
- QQ checks the Ed25519 signature over the timestamp directly followed by the raw body before decoding JSON. Missing, duplicate, malformed and stale signature headers return HTTP 401. Keep host time synchronized. The maximum clock skew is 300 seconds. The body limit is 1 MiB. Read and write operations each have a three-second timeout.
- The listener rejects ambiguous routing fields such as duplicate `type` or `data` keys with HTTP 400, including escaped spellings. It answers interaction pings automatically. For other interactions, return a callback `Buf`. Return an empty buffer only after sending a separate REST callback. The listener then returns HTTP 202. Invalid callback types return 500. Never log `x.raw`, `x.token` or URLs containing interaction tokens.
- [Discord needs an initial response within three seconds](https://docs.discord.com/developers/interactions/receiving-and-responding). For slow work, enqueue a job and return `interactions.deferred(ephemeral=true)` promptly. Use the same interaction token to edit the original response within 15 minutes. A valid signature can arrive again within the freshness window. For example, store the interaction ID as a unique key alongside the queued job, and acknowledge duplicates without adding another job. Share that store across instances.
- To use your own HTTP stack, call `signer=server.key(public_key)?` once. For a QQ `http.Req`, `signer.respond(&req,unix_seconds,handler)` returns `status` and `body`. For another stack, reject duplicate headers, call `signer.verify(signature,timestamp,raw_body,unix_seconds)`, and only then call `interactions.parse(raw_body)?`.

## Commands and components

These examples use package imports. Inside this checkout replace `qqcord/` with `src/`. Builders return a standard QQ JSON object. Set optional fields before `finish()`. Its view borrows the builder. `into_buf()` transfers the finished object. A complete `commands.slash`, `components.message` or interaction response already owns its bytes.

```qq
import qqcord/commands
import qqcord/interactions

test "localized command and autocomplete":
 term=commands.option(commands.STRING,"term","Search term",required=true,autocomplete=true)?
 request=commands.command(commands.CHAT_INPUT,"search","Find a topic",[term.finish()])?
 request.add_raw("name_localizations","{\"fr\":\"chercher\"}")
 definition=commands.validate(request.finish())?
 assert(definition.name=="search"&&!definition.global_only)
 first=commands.choice("QUIC","quic")?
 result=interactions.autocomplete([first.finish()])?
 assert(interactions.valid_response(interactions.AUTOCOMPLETE,result))
```

Use `commands.slash` for a complete slash command. Use `commands.command` for user, message and primary entry-point commands, or to add fields before finishing. `commands.option` supports all 11 option types, including subcommands and groups. Pass `options=[child.finish()]` for nesting. Add required parameters first.

`app.run` validates finished commands before registration. When registering directly, call `commands.validate(body)?` after adding fields. It checks the option tree, choices, localizations and [8,000-character limit](https://docs.discord.com/developers/interactions/application-commands#slash-commands) across the entire slash command. Each name and description counts once at its longest localized or default length. Choice values count too. Slash command and option names follow the [Discord naming rule](https://docs.discord.com/developers/interactions/application-commands#application-command-naming) using Unicode 18.0. Use the lowercase form of cased letters. Discord validates extension fields and availability.

The returned definition owns its default `name` and includes `kind` and `global_only`. Register primary entry points and commands that specify `contexts`, `integration_types` or `dm_permission` globally. Send the original JSON as the registration body.

Build a list of up to 100 overrides with `entry=commands.permission(commands.ROLE_PERMISSION,role_id,true)?` and `commands.permissions([entry.as_str()])?`. Send the replacement with `routes.set_guild_application_command_permissions` and an authorized bearer token. A body from `commands.permissions()?` clears all overrides for that command.

```qq
import qqcord/components
import qqcord/interactions

test "a Components V2 response and a modal":
 title=components.text("## Feedback")?
 button=components.button("open","Leave feedback")?
 row=components.row([button.finish()])?
 card=components.container([title.finish(),row.finish()],accent_color=0x5865f2)?
 data=components.message([card.finish()],ephemeral=true)?
 reply=interactions.callback(interactions.MESSAGE,data)?
 assert(interactions.valid_response(interactions.COMMAND,reply))
 input=components.text_input("note",components.PARAGRAPH)?
 label=components.label("What could improve?",input.finish())?
 form=interactions.modal("feedback","Feedback",[label.finish()])?
 assert(interactions.valid_response(interactions.COMPONENT,form))
```

`components.message` sets the [Components V2 flag](https://docs.discord.com/developers/components/reference), limits the tree to 40 components, checks duplicate IDs and disables mention parsing. Use `legacy_content="..."` for the older message format with up to five action rows. For new modals, wrap each input in `components.label`. Legacy rows with a single text input are also supported. Use the standard JSON writer for fields beyond the convenience builders. Pass validated JSON only to `add_raw`.

## Reading an interaction

`interactions.parse(raw)?` owns the envelope, including `id`, `application_id`, `token`, `name` and `custom_id`. HTTP handlers receive this value directly. For a Gateway dispatch pass `event.data()` to `interactions.parse` once. Use the decoded fields for routing and keep the interaction alive while reading borrowed values.

| Need | QQ |
| --- | --- |
| Route by event | `x.kind` with `COMMAND`, `COMPONENT`, `AUTOCOMPLETE` or `MODAL_SUBMIT` |
| Full payload or data object | `x.raw` or `x.data()` |
| Invoking user in a guild or DM | `x.user()` |
| Interaction context and installation owner | `x.context()`, `x.authorizer(interactions.USER_INSTALL)` or `x.authorizer(interactions.GUILD_INSTALL)` |
| Target user or message of a context command | `x.target()` |
| Argument or focused autocomplete field | `x.option("term")` or `x.focused()` |
| Modal field or selected component | `x.field("note")` |
| Typed value | `input.text()`, `integer()`, `unsigned()`, `number()` or `boolean()` |
| Selected items or uploaded IDs | `input.selected(index)` |
| Object selected by an argument or menu | `x.resolve(&input)` or `x.resolve(&input,index)` |
| Users, roles, channels, messages or attachments | `x.resolved("attachments",id)` |

Lookups return optionals. An input borrows the interaction. `input.value` preserves the raw JSON, including arrays and explicit `null`. After lookup by name, scope a nested lookup with `subcommand.option("term")` if names repeat.

The [Discord OpenAPI specification](https://github.com/discord/discord-api-spec/blob/860a27080be053cf05dc1a7f810eec5e0631ef43/specs/openapi.json#L39174) also defines Social SDK purchase eligibility requests. Respond to `interactions.SKU_PURCHASE_ELIGIBILITY` with `interactions.callback(interactions.SKU_ELIGIBILITY_RESULT,data)?` where `data` is a JSON object with an `eligible` boolean.

## REST callbacks and follow-ups

Use `rest.anonymous()` with these routes. The path contains the interaction token. Pass `interactions.reply(...)` or another callback as the initial body. Edits and follow-ups take message bodies such as `messages.text(...)`.

| Action | Route |
| --- | --- |
| Initial callback | `routes.create_interaction_response(x.id,x.token)` |
| Read, edit or delete the original | `routes.get_original_webhook_message`, `update_original_webhook_message` or `delete_original_webhook_message` with `x.application_id,x.token` |
| Create a follow-up | `routes.execute_webhook(x.application_id,x.token)` |
| Read, edit or delete a follow-up | `routes.get_webhook_message`, `update_webhook_message` or `delete_webhook_message` with `x.application_id,x.token,message_id` |

## Webhook events

[Outgoing webhook events](https://docs.discord.com/developers/events/webhook-events) use a separate endpoint. Pass `events=on_event` to `server.listen`, proxy `/events` and save its HTTPS address as the **Webhook Events URL**. The server answers event pings with 204 and calls `on_event(e server.Event) bool uses alloc` for notifications. Read `e.name`, `e.timestamp` and `e.data()`. Return `true` after accepting the event or `false` for HTTP 503 to allow a retry. Acknowledge within three seconds. Discord may retry for up to ten minutes, so deliveries can repeat or arrive out of order. Make updates idempotent using the event type and relevant resource identity or version.

## Verify locally

```sh
qq test src/commands.qq src/components.qq src/interactions.qq src/_fields.qq src/server.qq examples/app.qq
```

The loopback test uses an ephemeral TCP port and signs the actual HTTP body. No Discord account or token is needed.
