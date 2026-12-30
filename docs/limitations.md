# QQ upgrade checklist

Use the compiler and standard library from the same [QQ release](https://github.com/qq-core/qq/releases). See [API coverage](coverage.md) for Discord-specific limits and [testing](testing.md) for the checks.

| QQ SDK | qqcord |
| --- | --- |
| 0.8.24 | [v0.4.1](https://github.com/a1eksis/qqcord/releases/tag/v0.4.1) |
| 0.8.23 | [v0.4.0](https://github.com/a1eksis/qqcord/releases/tag/v0.4.0) |
| 0.8.21 | [v0.3.2](https://github.com/a1eksis/qqcord/releases/tag/v0.3.2) |

## 1. Native UDP

[The voice driver](../voice_native/src/lib.qq) and [loopback relay](../voice_native/tests/relay.qq) use `std/net.UdpSocket`. Only the optional driver calls Discord’s libdave. It no longer needs a separate POSIX adapter or a `dl` link flag.

## 2. Stateful DEFLATE

**Resolved in 0.8.21.** The [Gateway codec](../src/_gateway_codec.qq) uses `std/deflate.Inflater` for both independent payloads and `zlib-stream`. A sync flush can span WebSocket messages. The decoder keeps its history across flushes, resets the output budget per payload and starts fresh on each socket, including Resume.

## 3. Zstandard

**Resolved in 0.8.21.** Set `gateway.Config{zstd_stream=true}` to use `std/zstd.Decoder`. [Discord flushes each payload](https://docs.discord.com/developers/events/gateway#transport-compression) inside one continuous frame. The decoder keeps the window across messages. Compressed input, decoded output and the window each have a 16 MiB limit.

## 4. Explicitly numbered enums

QQ assigns ordinary enum tags by declaration order. Discord uses sparse wire values. A component separator is `14` and a container is `17`. [Components](../src/components.qq), [commands](../src/commands.qq) and [interactions](../src/interactions.qq) expose named integer constants.

Adopt explicit discriminants when QQ supports assigned numeric values, checked integer conversion and numeric JSON serialization. Round-trip sparse values, preserve unknown numbers and retain the existing constants for callers. Permissions and intents remain bitmasks.

## 5. JSON views and optional fields

[Voice](../src/voice.qq) and [join events](../src/_voice_join.qq) use `std/json_view.read` with duplicate checks. The SDK requires a record of `Field` members. [The field reader](../src/_fields.qq) serves callers that need borrowed raw strings, including a `kind` alias for Discord’s `type`.

[Request records](../src/params.qq) omit absent optionals at every level. With `? ?T` an explicit null clears a field in a JSON body. Both absent and null query parameters are skipped. Nullable records can own text. [Request arrays](rest.md#optional-parameters) also accept owned values. The writer borrows fields with `f.ptr`. In QQ 0.8.24, `if x=*value` borrows the payload of a read-only optional.

The [cache](../src/_state_data.qq) uses `std/json_pull` to read member and voice IDs. The outer array iterator validates each complete row before the reader stops at the ID. Gateway envelopes still use byte offsets so their buffers can move between workers.

The [SDK’s sparse writer](https://github.com/qq-core/qq/blob/v0.8.24/std/serde_view.qq#L100-L125) takes a record root and per-record aliases. qqcord also accepts top-level arrays and applies the same Discord field names throughout a request. Keep those cases working without allocating an alias list on every call.

## 6. Unicode properties

QQ 0.8.24 exposes Unicode 17 categories and case mapping. [Command names](https://docs.discord.com/developers/interactions/application-commands#application-command-naming) also need Thai and Devanagari script properties. The [generated ranges](../src/_command_chars.qq) use Unicode 18.

When the SDK has matching data and script lookup, compare every Unicode scalar with [the pinned generator](../tools/names.qq). Include Thai and Devanagari signs, uncased letters and characters outside the BMP before retiring the table and its license notice.

## 7. Integrated profiling

[`qq profile`](performance.md#reproduce-the-cache-and-gateway-loops) captures optimized runs on x86-64 and ARM64 Linux. macOS can read and compare saved recordings. For local samples use `qq build -t native --profile` and `sample`. Repeat timings on an ordinary release build.

## 8. Line and branch coverage

**Branch tracking arrived in QQ 0.8.24.** The [native coverage check](testing.md#native-coverage) reads QQ’s LCOV output and checks named declarations. QQ reports branch outcomes, statements and match arms separately. A hit on a function leaves its other paths untested.

## 9. Nonblocking TLS and cancellation

**WebSocket reads resolved in 0.8.21.** [The shared transport](../src/_gateway_ws.qq) uses `std/tls_io`, `std/ws_io` and a persistent poller. Partial TLS records survive a return to the worker. A queued Gateway command wakes the poller, even when a partial frame arrives at the same time. Pending writes keep their deadline.

[REST cancellation](rest.md) prevents new work and bounds waits. An in-flight synchronous exchange still runs under its own deadline. Revisit this when the standard HTTP pool can cancel an active request and retire its connection safely.

## 10. WebSocket payload ownership

The [reader](../src/_gateway_ws.qq) uses `std/ws_session.Event.take_payload()` to move a validated message into the Gateway or voice driver. This removes one copy per completed message and keeps the existing `(byte,Buf)` driver contract.

## 11. Owned map updates in a dependency

**Resolved for the cache.** [Cache rows](../src/_state_data.qq) own their JSON buffers. A successful merge updates the existing map slot and releases the unused buffer. If the merge fails, the original row stays intact. The installed package needs no unsafe grants.

## 12. System certificate verification on macOS

**[Stdout interference](https://github.com/qq-core/qq/issues/48) resolved in 0.8.21.** The [macOS verifier](https://github.com/qq-core/qq/blob/v0.8.24/std/_tls_trust.qq) captures the output of `/usr/bin/security verify-cert`. The [reference tools](../tools/common.qq) now use the default trust settings and still check the expected SHA-256 digests.

An in-process binding to Apple’s [server policy](https://developer.apple.com/documentation/security/secpolicycreatessl%28_%3A_%3A%29) and [SecTrust evaluation](https://developer.apple.com/documentation/security/sectrustevaluatewitherror%28_%3A_%3A%29) could avoid launching a process. Preserve Keychain settings, hostname checks, network fetch policy and explicit CA bundles. Check timeouts, resource cleanup and clean JSON output on both success and failure.

## 13. Voice imports from internal SDK modules

[Voice negotiation](../src/_voice_media.qq) uses the public `std/net.udp_addr` parser for numeric IPv4 and IPv6 addresses. [RTP](../src/_voice_rtp.qq) and the [relay](../voice_native/tests/relay.qq) use `std/_tls_aes` for AES-GCM. Internal names can change across releases.

Once `std/aead` exposes AES-GCM, rerun the packet vectors, both negotiated modes and the encrypted loopback before removing the internal imports.

## 14. Native test libraries on macOS

The [macOS installer](https://github.com/qq-core/qq/issues/49) and [native test runner](https://github.com/qq-core/qq/issues/50#issuecomment-8145653043) preserve `DYLD_LIBRARY_PATH`. The [voice tests](voice.md#check-locally) can load a local libdave build with ordinary output, `--json` or `--coverage --lcov`.

## 15. Indexed PNGs

The [CDN decoder](cdn.md) now uses `std/png.decode_limited` for all supported images, including Discord’s indexed default avatars. The [palette fixtures](../tests/png_test.qq) check odd widths, all five row filters, split image data, transparency and invalid indices at 1, 2, 4 and 8 bits per pixel.

## 16. Temporary buffers borrowed as strings

**[QQ issue 52](https://github.com/qq-core/qq/issues/52) is closed.** The original reproducer showed zero leaked bytes with QQ 0.8.24 on macOS using the native and direct ARM64 backends. [Voice events](../src/_voice_media.qq) borrow ordinary IDs from the JSON payload and keep escaped IDs in a local buffer until conversion finishes.

## 17. Repeated HTTP headers

[Interaction requests](../src/server.qq) use `Req.raw_header_at` to reject duplicate signature headers. QQ 0.8.24 adds `Resp.raw_header_at`. When [decompressing REST responses](../src/rest.qq), qqcord now uses this accessor to keep repeated headers in wire order.
