# Voice

`qqcord/voice` handles [Voice Gateway v8](https://docs.discord.com/developers/topics/voice-connections), UDP discovery, authenticated RTP and [DAVE](https://daveprotocol.com/) transitions. Audio is stereo Opus at 48 kHz. Bring an encoder or decoder for PCM.

The optional [voice_native](../voice_native) package uses `std/net.UdpSocket` and Discord’s libdave. The main package has no native dependencies or unsafe grants. The driver targets macOS and Linux and uses QQ’s native backend. It installs a process-wide quiet log sink for libdave because the default sink prints MLS traffic.

## Install libdave

For a bot, download [Discord’s libdave 1.3.0](https://github.com/discord/libdave/releases/tag/v1.3.0%2Fcpp) for your operating system and CPU. Extract it and set `lib` to the absolute path of the extracted `lib` directory. Add that directory to `DYLD_LIBRARY_PATH` on macOS or `LD_LIBRARY_PATH` on Linux if the loader cannot find the library. You can now [add the driver to your app](#use-with-the-package-manager).

## Build the test dependency

From this checkout, build [Discord's libdave](https://github.com/discord/libdave/tree/b5463c443df74db75a713c775b09a847621e6d62/cpp) with a C++ toolchain, CMake, Make and vcpkg. This build includes Discord's test sender for offline interoperability checks. The prebuilt archive does not contain the test sender.

```sh
git clone https://github.com/discord/libdave.git ../libdave
dave="$(cd ../libdave/cpp && pwd)"
git -C "$dave" checkout b5463c443df74db75a713c775b09a847621e6d62
git -C "$dave" submodule update --init --recursive
(
  cd "$dave" && ./vcpkg/bootstrap-vcpkg.sh &&
  make dev-shared BUILD_TYPE=Release &&
  cmake --build build --target external_sender
)
lib="$dave/build"
fixture="$lib/test/capi"
export LD_LIBRARY_PATH="$lib:$fixture"
export DYLD_LIBRARY_PATH="$lib:$fixture"
```

## Check locally

On macOS, if the [shell launcher](limitations.md#14-native-test-libraries-on-macos) clears `DYLD_LIBRARY_PATH`, select the compiler directly. Use the commands below only if `$HOME/.qq/current` contains the [matching SDK](limitations.md). Adjust the install prefix as needed. Skip this step for an unpacked SDK.

```sh
sdk="$HOME/.qq/current"
export QQ_STD="$sdk/std"
export PATH="$sdk/libexec:$PATH"
```

No Discord account or saved keys are needed. The first suite tests negotiation, packet vectors, heartbeat, resume and errors with in-memory transports. The native integration test creates a two-user MLS group with Discord's external sender. It exchanges key packages, commit and welcome messages, encrypts and decrypts Opus, then checks replay rejection and membership changes.

```sh
qq d src/voice.qq src/_voice*.qq
(
  cd voice_native &&
  qq test -t native -L "$lib" src/lib.qq &&
  qq test -t native -L "$lib" -L "$fixture" -l external_sender tests/interop.qq
)
qq run -t native tools/check.qq -- coverage "$lib" "$fixture"
```

Run the [two-client loopback](../voice_native/tests/loopback.qq) from the repository root.

```sh
qq run -t native tools/check.qq -- voice "$lib" "$fixture"
```

The runner builds a disposable application against both packages. Its temporary copy of the WebSocket client connects only to loopback and pins the QQ server’s fresh Ed25519 key. This exercises TLS, WebSocket upgrade and voice signaling. The real-channel probe below uses the production certificate and hostname checks. Two clients perform UDP discovery, establish DAVE, exchange encrypted Opus, acknowledge heartbeats and resume. The relay checks all 24 outgoing packets and counter continuity. Each client must decode six packets from the other before the server initiates a reconnect.

## Use with the package manager

After [installing qqcord](../README.md#getting-started), run `qq vendor` in your application. This gives you a local copy of the matching driver. Keep your existing `qqcord` entry in `[deps]` and add `voice_native` to the same section. Grant only the driver permission to call native code.

```toml
[deps]
# Keep qqcord here.
voice_native = { path = "vendor/qqcord/voice_native" }

[allow-unsafe]
voice_native = ["extern", "trust", "mem"]
```

Run `qq sync`, `qq vendor` and `qq pkg-verify`. Review both entries in `qq.lock`. If you use a sibling checkout instead, set the driver path to `../qqcord/voice_native`.

Import `qqcord/voice` and `voice_native/lib as native`. To use [the probe](../examples/voice.qq) in your app, replace `import src/` with `import qqcord/` and `import voice_native/src/lib` with `import voice_native/lib`. Build with `qq build -t native -L "$lib" -o bot`. Deploy libdave alongside the bot or install it in the runtime's library search path.

### Update a vendored driver

The driver ships inside `vendor/qqcord`. Start in your application directory to upgrade both packages together.

1. Run `qq rm voice_native` to detach the path dependency. QQ keeps its existing grants.
2. Move `vendor/qqcord` and `vendor/voice_native` to a backup directory. Repeat [`qq add`](../README.md#getting-started) with the new qqcord tag, then run `qq vendor`.
3. Run `qq add vendor/qqcord/voice_native` and `qq vendor` again. Check that the versions in `qq.lock` match and run `qq sync --locked` and `qq pkg-verify`.

If you call `Media.udp_connect`, `udp_send` or `udp_receive` directly, declare `uses io net`. QQ now provides the socket. You can drop `-l dl` from manual builds.

## Join, send and receive

Functions that call `voice.connect` or `call.resume` need `uses alloc io net sync` for the WebSocket poller. The [probe](../examples/voice.qq) shows Gateway coordination. The [loopback peer](../voice_native/tests/peer.qq) shows the media event loop, with an ephemeral public key pinned to the test server. For Discord, omit the third argument to `voice.connect` and use the default trust store.

1. Enable `intents.GUILD_VOICE_STATES`. Start `pending=voice.join(guild,channel,user)?` using decimal strings and the bot's own user ID from `READY.user.id`. Call `conn.voice(guild,channel)?` on the main Gateway.
2. Feed `pending.update(event.name(),event.data())?` until both matching dispatches arrive. A null endpoint waits for the replacement. On `left` the bot left or moved. Use fresh credentials on every join or move. Never log voice events, tokens or session keys.
3. Pass `pending.take()` to a worker while the main Gateway keeps accepting events. On that worker, create `driver=native.media()?` and `call=voice.connect(request,&driver)?`. Each call borrows one driver. Only set `stage=true` for a Stage channel that permits transport encryption alone. Ordinary channels require DAVE v1.
4. Keep calling `call.poll()?`, including during silence. A default poll waits up to 20 ms for new data. `none` means keep polling. `call.selected()` confirms WebSocket negotiation, UDP discovery and the transport key. In an empty channel this can happen before a peer joins. Wait for `.ready` or `call.ready()` before sending. Read `.speaking(info)` for SSRCs and `.opus(packet)` for owned audio, user ID, SSRC, sequence and timestamp. `call.wants(false,[ssrc])?` asks the server for only that source. Each update replaces the previous filter.
5. Pace `call.send(opus)?` at 20 ms per frame by default. For other frame lengths, pass the sample count per channel, one of `120`, `240`, `480`, `960`, `1920` or `2880`. The first packet sets the microphone flag. `call.stop()?` sends five paced silence frames and clears speaking. Poll between transmissions.
6. On network loss after selection or a `.closed(code)` accepted by `voice.can_resume(code)`, retry `call.resume()?` with backoff and poll for `.resumed`. An expired session or `rekey` requires a fresh join. See [voice close codes](https://docs.discord.com/developers/topics/opcodes-and-status-codes#voice).
7. End with `call.finish()?` and `conn.voice(guild,"")?`. Finishing also discards the transport key and join credentials, even after a resumable close. Keep the main Gateway running until the leave is sent. Drop the driver after the call to release its UDP socket and libdave state.

## Supply a custom driver

`voice.connect` accepts a pointer to any QQ type with the following methods. The [native driver](../voice_native/src/lib.qq) shows the complete signatures. Each method runs synchronously on the call worker. Treat the driver as trusted code. It owns the UDP socket and DAVE secrets and handles plaintext Opus. Never retain a borrowed input or output slice after returning.

| Methods | Contract |
| --- | --- |
| `udp_connect(host,port)`, `udp_send(datagram)` | Connect to the negotiated numeric address and accept datagrams only from that peer. Return `true` for success. |
| `udp_receive(out,wait_ms)` | Write one datagram into `out` and return its length as `int`. Return zero on timeout and a negative value on failure. A zero wait polls immediately. Fill the buffer on truncation so the extra guard byte detects oversized packets. |
| `recognize(user,connected)`, `external_sender(data)` | Update the recognized user set or install the MLS external sender. Either may arrive before the first key package. Return `true` for success. |
| `key_package(user,channel,ssrc)`, `proposals(data)` | Return an owned `?Buf` containing a fresh MLS key package or a commit with optional welcome. An empty proposal response sends nothing. Return `none` on failure. |
| `prepare(transition,welcome,data)`, `activate(transition)` | Prepare receiver keys and stage the sender key. Return `1` for success, `0` to ignore a commit or `-1` to rejoin. Activate the staged key only for its matching transition and return `true` on success. |
| `encrypt(opus,out)`, `decrypt(user,packet,out)` | Use a compliant DAVE implementation. Write the encrypted frame or authenticated Opus to `out` and return its byte count as `uint`, or zero on failure. QQ handles the outer RTP encryption. |

## Probe a real channel

[examples/voice.qq](../examples/voice.qq) joins muted and deafened, confirms signaling and UDP negotiation, then leaves. It works in an empty channel and sends no audio. It does not check end-to-end media exchange. Set `DISCORD_TOKEN`, `DISCORD_APPLICATION_ID`, `DISCORD_GUILD_ID` and `DISCORD_VOICE_CHANNEL_ID` for a test guild where the bot can view and connect to the voice channel. The channel defaults to `DISCORD_CHANNEL_ID` if the voice variable is unset.

For this standalone example, link the optional driver explicitly from the repository root.

```sh
out="$(mktemp -d)"
qq build -t native -L "$lib" -l dave -o "$out/probe" examples/voice.qq
"$out/probe"
```
