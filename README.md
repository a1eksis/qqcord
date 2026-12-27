<p align="center">
  <img src="brand/headset.svg" width="184" alt="Cocoa the qq quokka waving in a headset">
</p>

<h1 align="center">qqcord</h1>

<p align="center">Discord bots in <a href="https://qq-lang.com/">qq</a>. One interaction handler for the Gateway and signed HTTP.</p>

[Agent guide](llms.txt) · [Cheatsheet](ai.txt) · [API coverage](docs/coverage.md) · [DiscordGo index](docs/discordgo.md) · [Tests](docs/testing.md)

Use Discord's operation names directly. Pass decimal IDs as strings, build only the JSON you need, and keep the original response available for new fields. The core library requires **qq 0.8.20**, no external packages and no unsafe grants. Voice media has an [optional native driver](docs/voice.md).

## Start a bot

Create an app in the [Discord Developer Portal](https://discord.com/developers/applications). Choose **Guild Install** and leave the Interactions Endpoint URL empty for Gateway delivery. The included [starter](examples/app.qq) has `/ping` with a button and `/echo` with a required text option. Both reply privately.

```sh
git clone https://github.com/a1eksis/qqcord.git
cd qqcord
qq sync --locked
qq build -t native --release -o bot examples/app.qq
```

Set `DISCORD_TOKEN` to the raw bot token and `DISCORD_GUILD_ID` to your test server's ID in the process environment. The starter can discover the application ID from the token. Run `./bot invite` and open the printed URL to install the app. Then run

```sh
./bot check
./bot register
./bot
```

`check` reads the application, shard recommendation and registered command count. `register` creates or updates the starter's names in the selected guild. To update one name, run `./bot register ping`. An ambiguous name, a global-only definition in a guild batch or an invalid local definition stops registration before any writes. Other commands remain intact. Global registration requires `--global`. Starting the bot never registers commands.

To self-host over HTTPS, run `./bot http` with `DISCORD_PUBLIC_KEY` and follow the [signed HTTP setup](docs/interactions.md). The listener defaults to `127.0.0.1:8080/interactions` and needs no bot token.

## Add to a qq project

```sh
qq init mybot
cd mybot
qq add github.com/a1eksis/qqcord@v0.1.0 --dry-run --json
qq add github.com/a1eksis/qqcord@v0.1.0
qq sync --locked
qq pkg-verify
```

Review the resolved commit and effects. Commit both `qq.toml` and `qq.lock`. For a local checkout, use `qq add ../qqcord` instead. Put this in `src/main.qq` and build with `qq build -t native --release -o bot`.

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

## Work with the API

| Task | Start here |
| --- | --- |
| Make a request, decode a typed response, upload a file or handle limits | [REST and messages](docs/rest.md) |
| Use slash commands, autocomplete, components, modals or webhook events | [Interactions](docs/interactions.md) |
| Build a Gateway bot with custom intents or presence | [Gateway](docs/gateway.md) · [DM example](examples/gateway.qq) |
| Route events and spread work across shards | [Listeners](docs/events.md) · [Sharding](docs/sharding.md) |
| Cache guild state and resolve permissions | [State](docs/state.md) · [Benchmarks](docs/performance.md) |
| Persist settings, application data and cursors | [Storage](docs/storage.md) |
| Build install links or an OAuth2 flow | [OAuth2](docs/oauth2.md) |
| Work with mentions, emoji, avatars and signed files | [Formatting](docs/format.md) · [CDN](docs/cdn.md) |
| Send or receive encrypted Opus | [Voice](docs/voice.md) |

Use `qq s --pub --json src/routes.qq` in this checkout to discover operations. Run `sh tools/check.sh` to verify the package, tests and pinned upstream references. No bot token is required.

[Apache-2.0](LICENSE) · [Attribution](NOTICE) · Independent of Discord.
