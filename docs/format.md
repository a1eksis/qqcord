# Message formatting

Use `qqcord/format` with decimal string IDs. In this checkout import `src/format`. Builders return an owned `Buf`. Add it to message content with QQ interpolation.

```qq
import qqcord/format
import qqcord/messages

test "announce an event":
 room=format.mention(.channel,"42")?
 when=format.timestamp(1782835200,"R")?
 text=f"Meet in {room} {when}."
 body=messages.text(text)
 assert(text=="Meet in <#42> <t:1782835200:R>.")
 assert(body.len>0)
```

[Discord markup](https://docs.discord.com/developers/reference#message-formatting) changes the rendered text. The message's [allowed mentions](https://docs.discord.com/developers/resources/message#allowed-mentions-object) determine who can receive notifications. `messages.text` disables mention parsing by default, including `@everyone` and `@here`.

| Need | QQ |
| --- | --- |
| User or member | `format.mention(.user,id)` |
| Legacy member syntax | `format.mention(.nickname,id)` |
| Role, channel or game profile | `format.mention(.role,id)`, `.channel` or `.game` |
| Slash command | `format.command("ping",id)`, `format.command("rules add",id)` or `format.command("team roles add",id)` |
| Guild navigation | `format.navigation("browse")`, `"customize"`, `"guide"` or `"linked-roles"` |
| Specific linked role | `format.navigation("linked-roles",id)` |
| Standard, custom or animated emoji | `format.emoji("🪴")`, `format.emoji("wave",id)` or `format.emoji("wave",id,animated=true)` |

Pass Unix **seconds** to `format.timestamp(seconds,style)`. Omit the style for the default. Discord renders [times and dates](https://docs.discord.com/developers/reference#message-formatting-timestamp-styles) in the viewer's locale. Use `t` or `T` for time, `d` or `D` for date, `f`, `F`, `s` or `S` for date and time, and `R` for relative time.

## Extract custom emoji

```qq
import qqcord/format
import qqcord/routes

test "use an animated emoji in a reaction":
 text="hi <@7> <a:quokka:42>"
 it=format.tokens(text,.emoji)
 x=it.next()?
 assert(x.name=="quokka"&&x.id=="42"&&x.animated)
 key=format.reaction(x.name,x.id)?
 route=routes.add_my_message_reaction("1","2",key)
 path=route.path()?
 assert(path=="/channels/1/messages/2/reactions/quokka%3A42/@me")
```

`format.reaction` returns the unescaped API value. For Unicode use `format.reaction("🪴")`. Routes handle percent encoding once.

`for t in format.tokens(text)` scans all supported angle-bracket markup in source order. Each token borrows the text and exposes `kind`, `raw` and byte offset `start`. Read `id`, `name`, `animated`, `seconds` or `style` where applicable. The scanner preserves repeats and skips malformed tags. It also recognizes markup inside code spans. Unicode emoji remain ordinary text.

## Show names

```qq
import qqcord/format
import qqcord/state

test "read cached nicknames":
 msg="{\"guild_id\":\"1\",\"content\":\"Hello <@!2>\",\"mentions\":[{\"id\":\"2\",\"username\":\"alex\"}]}"
 plain=format.replace_mentions(msg)?
 assert(plain=="Hello @alex")
 cache=state.cache()
 cache.apply("GUILD_CREATE","{\"id\":\"1\",\"members\":[{\"user\":{\"id\":\"2\"},\"nick\":\"Al\"}]}")?
 named=format.replace_mentions(msg,&cache)?
 assert(named=="Hello @Al")
```

`format.tag(user)` returns the username and appends the discriminator for legacy accounts. `format.display_name(user)` prefers a member's nickname, then the global name, then the username. Both accept User or Member JSON. Pass separate objects to `format.display_name(user,member)`.

`format.replace_mentions(message)` reads Message JSON, resolving usernames and explicit channel metadata. As in [DiscordGo](https://github.com/bwmarrin/discordgo/blob/master/message.go), passing a cache enables nicknames for legacy user mentions, mentionable roles listed in `mention_roles` and cached channel names. Voice channels and unresolved tags stay unchanged. Treat the result as display text. Cached names can be private and user-supplied names may contain markup.
