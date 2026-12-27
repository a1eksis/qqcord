<h1 align="center"><img src="brand/headset.svg" width="211" alt=""><br>qqcord</h1>

[![Tests](https://github.com/a1eksis/qqcord/actions/workflows/test.yml/badge.svg)](https://github.com/a1eksis/qqcord/actions/workflows/test.yml)

qqcord is a [qq](https://qq-lang.com/) library for building Discord bots. You can send messages, listen for events, handle slash commands and join voice channels.

The same command handler works over Discord’s Gateway or on your own [HTTP server](docs/interactions.md). The Gateway is the easiest way to get started. You can run the bot on your computer without a public URL.

## Getting started

Install [qq 0.8.21](https://github.com/qq-core/qq/releases/tag/v0.8.21). If you’re starting a new project, run `qq init mybot` and `cd mybot`. Then add qqcord.

```sh
qq add github.com/a1eksis/qqcord@v0.3.0
```

### Your first command

Here’s a bot that replies to `/ping`. Only the person who ran the command sees the reply. In a new project, save this as `src/main.qq`.

```qq
import qqcord/app
import qqcord/commands
import qqcord/interactions as ix

handle(x ix.Interaction) Buf uses alloc:
 if x.kind==ix.COMMAND&&x.name=="ping":
  return ix.reply("Pong!",ephemeral=true)
 ix.reply("Unknown command.",ephemeral=true)

main()!app.Error uses alloc io net sync:
 ping=commands.slash("ping","Check the bot")?
 app.run(handle,[ping.as_str()])?
```

[Create a Discord app](https://discord.com/developers/applications) with **Guild Install** enabled. Leave the **Interactions Endpoint URL** blank. Set `DISCORD_TOKEN` to the token from the **Bot** page and `DISCORD_GUILD_ID` to your test server’s ID.

```sh
qq build -t native --release -o bot
./bot invite
```

Open the link to invite your bot. Then register `/ping` in that server and start the bot.

```sh
./bot register ping
./bot
```

When you see `Ready for interactions`, try `/ping` in Discord. Next time, just run `./bot`. Register again when you change the command definition.

## Examples

- [Slash commands and buttons](examples/app.qq) — add an echo command and a button to the ping bot.
- [Gateway events](examples/gateway.qq) — reply to a direct message.
- [Voice](examples/voice.qq) — join a voice channel with the [optional native driver](docs/voice.md).

## Documentation

- [REST and messages](docs/rest.md) · [Formatting](docs/format.md) · [Images and files](docs/cdn.md)
- [Commands and interactions](docs/interactions.md) · [OAuth2](docs/oauth2.md)
- [Gateway](docs/gateway.md) · [Events](docs/events.md) · [Sharding](docs/sharding.md)
- [State and permissions](docs/state.md) · [Storage](docs/storage.md) · [Performance](docs/performance.md)

Coming from Go? The [DiscordGo index](docs/discordgo.md) maps functions to their qqcord equivalents.

## For agents

Start with [ai.txt](ai.txt) for a command you can test offline. Use [llms.txt](llms.txt) to find the guide for your task. In an installed project, `qq info qqcord --json` lists signatures, effects and errors.

## Contributing

[Issues](https://github.com/a1eksis/qqcord/issues) and pull requests are welcome. Run [the checks](docs/testing.md) with `qq run -t native tools/check.qq`. You don’t need a bot token.

[Apache-2.0](LICENSE) · [Credits](NOTICE) · [API coverage](docs/coverage.md) · [QQ limitations](docs/limitations.md)
