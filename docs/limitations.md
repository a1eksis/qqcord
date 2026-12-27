# QQ upgrade checklist

These notes cover [QQ 0.8.21](https://github.com/qq-core/qq/releases/tag/v0.8.21). Item numbers stay stable so issues can refer to them. See [API coverage](coverage.md) for Discord-specific limits and [testing](testing.md) for the checks.

## 1. Native UDP

[Voice](voice.md) uses a small [POSIX adapter](../voice_native/src/_udp.qq) and a [loopback relay](../voice_native/tests/relay.qq), both written in QQ. Only the optional driver requires native grants. It works on macOS and Linux.

When `std/net` exposes UDP, replace both implementations and remove the errno lookup, platform constants and `dl` link flags. Check address families, source selection, truncated packets, timeouts, reconnects and cleanup. Repeat the two-client loopback and a muted join. Discord’s libdave remains a separate dependency for encrypted voice.

## 2. Stateful DEFLATE

**Resolved in 0.8.21.** The [Gateway codec](../src/_gateway_codec.qq) uses `std/deflate.Inflater` for both independent payloads and `zlib-stream`. A sync flush can span WebSocket messages. The decoder keeps its history across flushes, resets the output budget per payload and starts fresh on each socket, including Resume.

## 3. Zstandard

**Resolved in 0.8.21.** Set `gateway.Config{zstd_stream=true}` to use `std/zstd.Decoder`. [Discord flushes each payload](https://docs.discord.com/developers/events/gateway#transport-compression) inside one continuous frame. The decoder keeps the window across messages. Compressed input, decoded output and the window each have a 16 MiB limit.

## 4. Explicitly numbered enums

QQ assigns ordinary enum tags by declaration order. Discord uses sparse wire values. A component separator is `14` and a container is `17`. [Components](../src/components.qq), [commands](../src/commands.qq) and [interactions](../src/interactions.qq) expose named integer constants.

Adopt explicit discriminants when QQ supports assigned numeric values, checked integer conversion and numeric JSON serialization. Round-trip sparse values, preserve unknown numbers and retain the existing constants for callers. Permissions and intents remain bitmasks.

## 5. JSON views and optional fields

[Voice](../src/voice.qq) and [join events](../src/_voice_join.qq) use `std/json_view.read` with duplicate checks. The SDK requires a record of `Field` members. [The field reader](../src/_fields.qq) serves callers that need borrowed raw strings, including a `kind` alias for Discord’s `type`.

[Request records](../src/params.qq) omit absent optionals and distinguish explicit nulls with `? ?T`. The current standard patch writer applies omission at the top level. Before switching, check nested optionals inside arrays, aliases at each level, repeated query keys, owned text, non-finite numbers and exact snowflakes. Preserve the difference between clearing a [cached field](../src/_state_data.qq) and leaving it unchanged.

## 6. Unicode properties

QQ 0.8.21 exposes Unicode 17 categories and case mapping. [Command names](https://docs.discord.com/developers/interactions/application-commands#application-command-naming) also need Thai and Devanagari script properties. The [generated ranges](../src/_command_chars.qq) use Unicode 18.

When the SDK has matching data and script lookup, compare every Unicode scalar with [the pinned generator](../tools/names.qq). Include Thai and Devanagari signs, uncased letters and characters outside the BMP before retiring the table and its license notice.

## 7. Integrated profiling

`qq build -t native --profile` adds symbols and frame pointers. Use a platform sampler to find hot functions, then repeat the [benchmarks](performance.md) with `--release` for timing. The SDK has no `qq profile` command yet. Compare future integrated profiles on arm64 and Linux with the same workload, output checks and peak RSS.

## 8. Line and branch coverage

[The coverage probe](../tools/coverage.qq) instruments a disposable copy using native function-entry counters. The optional voice driver has its own check. Lines, branches and external library internals remain unmeasured.

When built-in coverage arrives, compare inventories. Check generics, private helpers, error exits, implicit cleanup and native workers. Report functions, lines and branches separately.

## 9. Nonblocking TLS and cancellation

**WebSocket reads resolved in 0.8.21.** [The shared transport](../src/_gateway_ws.qq) uses `std/tls_io`, `std/ws_io` and a persistent poller. Partial TLS records survive a return to the worker. A queued Gateway command wakes the poller, even when a partial frame arrives at the same time. Pending writes keep their deadline.

[REST cancellation](rest.md) prevents new work and bounds waits. An in-flight synchronous exchange still runs under its own deadline. Revisit this when the standard HTTP pool can cancel an active request and retire its connection safely.

## 10. WebSocket payload ownership

`std/ws_session` validates and assembles data frames. The [reader](../src/_gateway_ws.qq) copies a completed payload once because moving the protected buffer out of `Event` requires a memory grant in 0.8.21.

Use a safe consuming accessor once available. Check Unicode text, fragmented binary messages, interleaved controls, size limits and installation without unsafe grants. Compare allocation counts and peak memory on large dispatches.

## 11. Owned map updates in a dependency

[Cache inserts](../src/_state_data.qq) use `get_or_put`. Replacing a buffer can require a second lookup. Explicit pointer writes and `std/mem.swap` require a `mem` grant in an installed dependency. A local `qq audit` alone cannot verify the consumer’s package policy.

When QQ offers safe in-place replacement, confirm the previous buffer is dropped exactly once. Compare inserts, updates and memory retention. Run `qq run -t native tools/check.qq -- consumer` from the repository root.

## 12. System certificate verification on macOS

**[Stdout interference](https://github.com/qq-core/qq/issues/48) resolved in 0.8.21.** The [macOS verifier](https://github.com/qq-core/qq/blob/v0.8.21/std/_tls_trust.qq) captures the output of `/usr/bin/security verify-cert`. The [reference tools](../tools/common.qq) now use the default trust settings and still check the expected SHA-256 digests.

An in-process binding to Apple’s [server policy](https://developer.apple.com/documentation/security/secpolicycreatessl%28_%3A_%3A%29) and [SecTrust evaluation](https://developer.apple.com/documentation/security/sectrustevaluatewitherror%28_%3A_%3A%29) could avoid launching a process. Preserve Keychain settings, hostname checks, network fetch policy and explicit CA bundles. Check timeouts, resource cleanup and clean JSON output on both success and failure.

## 13. Voice imports from internal SDK modules

[Voice negotiation](../src/_voice_media.qq) uses `std/_tls_x509.is_ip_host` for numeric IPv4 and IPv6 addresses. [RTP](../src/_voice_rtp.qq) and the [relay](../voice_native/tests/relay.qq) use `std/_tls_aes` for AES-GCM. Internal names can change across releases.

Move address validation to a public IP parser when available. Keep UDP discovery restricted to numeric addresses. Once `std/aead` exposes AES-GCM, rerun the packet vectors, both negotiated modes and the encrypted loopback before removing the internal imports.

## 14. Native test libraries on macOS

In QQ 0.8.21, the installed shell launcher drops `DYLD_LIBRARY_PATH` before `qq run` or `qq test` starts. The [voice tests](voice.md#check-locally) can use the compiler directly when loading a local build of libdave. Standalone bot executables work with the usual loader configuration.

Track [QQ issue 49](https://github.com/qq-core/qq/issues/49). When the launcher changes, verify the installed SDK against the native driver tests and the two-client loopback before removing the extra setup.
