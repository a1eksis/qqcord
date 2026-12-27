# QQ upgrade checklist

This tracks the shipped [qq 0.8.20 SDK](https://github.com/qq-core/qq/releases/tag/v0.8.20). Treat each item as a migration checklist. Keep the public API stable when replacing an implementation. The first priorities are UDP and streaming compression. See [coverage](coverage.md) for Discord-specific limits and [testing](testing.md) for reproducible checks.

## 1. Native UDP

[Voice](voice.md) uses the optional [UDP module](../voice_native/src/_udp.qq) for connected datagrams, deadlines and UDP discovery. It calls the operating system directly from QQ. The two-client test has a [small UDP relay](../voice_native/tests/relay.qq). The core library needs no unsafe grants. The driver requires a native build on macOS or Linux.

When `std/net` ships UDP, replace both socket implementations with its bind, connect, send, receive and readiness calls. Remove the dynamic lookup of errno, the platform constants, the link to `dl` and the matching build flags. Check address families, source selection, truncated packets, timeouts, reconnects and socket cleanup. Run the two-client voice loopback and a muted join. Keep libdave for encrypted media until an interoperable implementation can replace it independently.

## 2. Stateful DEFLATE

The SDK exposes whole-buffer inflation. Its incremental block state is package-private. The [Gateway codec](../src/_gateway_codec.qq) handles `zlib-stream` by carrying a 32 KiB maximum history across sync flushes. This costs a dictionary copy during decoding.

Switch to a public streaming inflater when it supports partial input, sync flushes and a per-message output limit. Keep separate state per connection and discard it on reconnect, including Resume. Test a continuous stream that exceeds 16 MiB in total while each individual message stays below the limit. Recheck split flushes, cross-packet history, malformed input, the 16 MiB ceiling and long-running memory use. Preserve the independent `compress=true` payload mode.

## 3. Zstandard

QQ has no standard Zstandard decoder in this release. The Gateway supports plain JSON, independent zlib payloads and `zlib-stream`. It does not negotiate `zstd-stream`.

When a streaming decoder ships, check [Discord's transport compression rules](https://docs.discord.com/developers/events/gateway#transport-compression). Preserve the decoder between messages even though a WebSocket message ends before the Zstandard frame does. Bound both input and output per message, and start a fresh decoder on a new socket. Test with actual Gateway traffic and a recorded multi-message stream before advertising support.

## 4. Explicitly numbered enums

QQ assigns ordinary enum tags by declaration order. Discord uses sparse wire values. For example, a component separator is `14` and a container is `17`. [Components](../src/components.qq), [commands](../src/commands.qq) and [interactions](../src/interactions.qq) expose named integer constants. Gateway opcodes are also wire numbers.

Adopt explicit enum discriminants once QQ supports assigned numeric values, checked integer conversion and numeric JSON serialization. Round-trip sparse values and retain unknown numbers for forward compatibility. Keep the existing constants available to callers. Permissions and intents remain bitmasks.

## 5. Borrowed JSON projections

`std/json` offers validated iterators and one- or two-key lookups. Repeated lookups can walk the same large document several times. [The field reader](../src/_fields.qq) uses QQ reflection to project raw fields in one pass. [State patches](../src/_state_data.qq) preserve omitted values and explicit nulls separately.

Compare a standard multi-field view against these helpers. Check escaped names, duplicate routing keys, unknown fields, malformed suffixes, exact snowflakes and owner lifetimes. Measure nested interactions and member chunks alongside smaller messages. Incremental speedups must preserve validation at the HTTP and Gateway boundaries.

[Sparse requests](../src/params.qq) omit absent optionals and preserve explicit nulls with `? ?T`. Compare a future standard patch writer and presence-aware decoder with these cases before replacing either. Check keyword aliases, repeated query keys, nested records, non-finite numbers, owned text and absent values. A failed write must never produce a partial request.

## 6. Unicode properties

`std/unicode` decodes scalars. [Generated ranges](../src/_command_chars.qq) supply the category, script and lowercase rules needed by [Discord command names](https://docs.discord.com/developers/interactions/application-commands#application-command-naming).

Once the SDK exposes these properties, compare the accepted code points against [the pinned Unicode generator](../tools/names.qq). Include Thai and Devanagari signs, uncased letters and characters outside the BMP. Review version differences before deleting the generator, its checks and its license notice.

## 7. Integrated profiling

The release CLI has no `qq profile` command. Use the [native replay programs](performance.md) for release timings. Where available, the standalone macOS sampler can identify hot functions and allocation requests. Instrumented timings include profiler overhead.

When profiling ships, capture the same workloads on arm64 and Linux. Preserve the compiler version, input size, output checks, timing distribution and peak RSS. Compare uninstrumented releases before accepting an optimization.

## 8. Line and branch coverage

The release CLI has no `qq test --coverage` flag. [The current probe](../tools/coverage.qq) instruments a disposable copy using native function-entry counters. The optional voice driver has its own check. These checks measure QQ functions, including private helpers. They do not measure branch coverage or external library internals.

Once built-in coverage is available, compare its inventory with the current one. Check generics, private helpers, error exits, implicit cleanup and native workers. Report functions, lines and branches separately. Remove the probe only after the new tool covers the measured targets.

## 9. Nonblocking TLS reads and cancellation

[WebSocket I/O](../src/_gateway_ws.qq) polls for socket readability before entering a timed TLS record read. A partially received record can hold that read until the I/O deadline. [REST cancellation](rest.md) prevents new work and bounds waits. A synchronous in-flight exchange observes its own deadline.

When `TlsStream.read_ready` ships, use it in the [WebSocket reader](../src/_gateway_ws.qq) and drop the single-socket poller. Recheck the cleanup effects of `net.Poller` in the voice test relay. Verify partial records, buffered plaintext, idle CPU, heartbeat latency, cancellation and close behavior. A readable TCP socket can still contain only part of a TLS record. Keep the record deadline and the bounds on framing and queue growth.

## 10. WebSocket payload ownership

The [frame decoder](../src/_gateway_ws.qq) passes data frames to `std/ws.Reassembler.push_owned`. This preserves the frame buffer but checks complete text for UTF-8 a second time. Control frames need a small copy. Moving the payload out of a protected `ws.Frame` directly requires a memory grant in this SDK.

When the SDK can transfer a validated frame through a safe consuming method, measure a mix of small dispatches, large Unicode messages and interleaved controls. Preserve aggregate size limits and continuation rules. Verify installation with no unsafe grants.

## 11. Owned map updates in a dependency

[Cache inserts](../src/_state_data.qq) use `get_or_put`. Updating an existing row can require a second lookup to replace the buffer. In qq 0.8.20, a helper that replaces a buffer through `*ptr` can pass `qq audit --summary --no-std` because it declares no `mem` effect. The package policy checks explicit dereferences separately and requires a `mem` grant. Check the installed dependency with `qq add ../qqcord --dry-run --json` from a sibling project.

Revisit this once the SDK offers safe in-place replacement for owned values. Check that replacement drops the previous buffer exactly once. Compare inserts, updates and memory retention, and run `qq run -t native tools/check.qq -- consumer` from the repository root.

## 12. System certificate verification on macOS

QQ handles the TLS connection. Its [macOS verifier](https://github.com/qq-core/qq/blob/v0.8.20/std/_tls_trust.qq) starts `/usr/bin/security verify-cert` to check the chain. The process can write diagnostics to stdout even when the caller only prints JSON. See [QQ issue 48](https://github.com/qq-core/qq/issues/48). For the pinned reference downloads, [the developer tool](../tools/common.qq) selects the system PEM bundle on macOS and checks the expected SHA-256 digest. The library still honors the caller's trust configuration.

Prefer an in-process QQ standard library binding to Apple's [server policy for the requested hostname](https://developer.apple.com/documentation/security/secpolicycreatessl%28_%3A_%3A%29) and [SecTrust evaluation](https://developer.apple.com/documentation/security/sectrustevaluatewitherror%28_%3A_%3A%29). Preserve Keychain trust settings, network fetch policy and explicit CA bundles. Keep blocking trust work off the Gateway event loop. Check trusted, expired, wrong-host and untrusted certificates, timeouts, resource cleanup and clean JSON stdout. Retire the tool workaround after verifying the release on macOS.

## 13. Voice imports from internal SDK modules

[Voice negotiation](../src/_voice_media.qq) uses `std/_tls_x509.is_ip_host` for numeric IPv4 and IPv6 addresses. [RTP](../src/_voice_rtp.qq) and the [relay](../voice_native/tests/relay.qq) use `std/_tls_aes` for AES-GCM. These internal names can change across releases.

Move address validation to a public IP parser when available. Keep UDP discovery restricted to numeric addresses. Once `std/aead` exposes AES-GCM, rerun the packet vectors, both negotiated modes and the encrypted loopback before removing the internal imports.

## Checking a new SDK

Use matching compiler and standard library versions in an isolated checkout. Run `qq run -t native tools/check.qq`, repeat the relevant [live or loopback checks](testing.md), then install the candidate revision into a fresh consumer. Update the documented minimum, CI binary and checksum together. Record the release that closed each item.
