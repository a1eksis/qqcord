# Discord images and attachments

Use `qqcord/cdn` to build URLs without a network request. In this checkout import `src/cdn`. The builders return owned `Buf` values.

## Resolve avatars and banners

```qq
import qqcord/cdn

test "prefer a member avatar and fall back to the user banner":
 user="{\"id\":\"1\",\"avatar\":null,\"banner\":\"sky\"}"
 member="{\"avatar\":\"a_wave\",\"banner\":null}"
 p=cdn.profile(user,member,guild_id="2")?
 avatar=p.avatar(128)?
 banner=p.banner()?
 assert(avatar=="https://cdn.discordapp.com/guilds/2/users/1/avatars/a_wave.webp?size=128&animated=true")
 assert(banner=="https://cdn.discordapp.com/banners/1/sky.png")
```

`cdn.profile(user)` accepts user JSON or a member object with a nested user. Supply `guild_id` for member images when the payload omits it. The profile borrows its inputs. If you already have the fields, construct `cdn.Profile{user_id=id avatar_hash=hash}`.

The [member fallback order](https://github.com/bwmarrin/discordgo/blob/master/structs.go) is guild image, then user image. A missing banner returns `missing`. Avatars fall back to a fixed-size PNG. `cdn.default_index(user_id,discriminator)` uses `(user_id >> 22) % 6` for migrated users with discriminator `"0"` or no discriminator. Legacy usernames use the decimal discriminator modulo five.

## Build a URL

```qq
import qqcord/cdn

test "select static or animated output":
 icon=cdn.image(.guild_icon,"42","a_wave",size=128,format="png")?
 emoji=cdn.emoji("42",animated=true)?
 assert(icon=="https://cdn.discordapp.com/icons/42/a_wave.png?size=128")
 assert(emoji=="https://cdn.discordapp.com/emojis/42.webp?animated=true")
```

`cdn.image(kind,id,hash,size=0,format="")` uses decimal string IDs. Choose a [CDN endpoint](https://docs.discord.com/developers/reference#image-formatting-cdn-endpoints) from the table.

| Kind | ID and image field |
| --- | --- |
| `.guild_icon`, `.guild_splash`, `.discovery_splash`, `.guild_banner` | Guild ID and `icon`, `splash`, `discovery_splash` or `banner` |
| `.guild_tag_badge` | Identity guild ID and badge hash |
| `.user_avatar`, `.user_banner` | User ID and avatar or banner hash |
| `.application_icon`, `.application_cover` | Application ID and `icon` or `cover_image` |
| `.application_asset`, `.store_asset` | Application ID and asset ID |
| `.team_icon`, `.role_icon`, `.group_icon` | Team, role or group DM channel ID and icon hash |
| `.event_cover` | Scheduled event ID and image hash |

Other shapes use `cdn.achievement(application_id,achievement_id,hash)`, `cdn.decoration(asset)`, `cdn.pack_banner(asset_id)`, `cdn.emoji(id,animated=true)` and `cdn.sticker(id,format_type)`. Pass the sticker's [format type](https://docs.discord.com/developers/resources/sticker#sticker-object-sticker-format-types) directly. PNG and APNG share the PNG path. Lottie uses JSON. GIF stickers use the media host.

- Use a power of two from 16 through 4096 for `size`, or zero to omit it. Stickers and default avatars have fixed sizes.
- Static images default to PNG. Store assets default to an extensionless path. [Emoji](https://docs.discord.com/developers/resources/emoji#emoji-object-emoji-formats) and animated hashes on supported endpoints default to WebP. Animated WebP and AVIF requests include `animated=true`.
- Set `format` to `"png"`, `"jpg"`, `"jpeg"`, `"webp"`, `"avif"` or `"gif"` for animated resources. Discord recommends WebP or AVIF for [animated uploads](https://docs.discord.com/developers/reference#image-formatting). Unsupported formats, invalid sizes and invalid IDs return `badformat`, `badsize` and `badid`.

## Fetch bytes

```qq
import qqcord/cdn
import std/png

read_icon(guild_id,hash str) png.Image!cdn.Error|cdn.FetchError|png.PngErr|unexpected uses alloc io net:
 address=cdn.image(.guild_icon,guild_id,hash,128,"png")?
 resp=cdn.fetch(address,max_body=1024*1024)?
 resp.status==200&&resp.header("Content-Type")=="image/png" else unexpected
 cdn.decode_png(resp.body(),max_pixels=128*128)?
```

`cdn.fetch` sends an anonymous HTTPS GET to `cdn.discordapp.com` or `media.discordapp.net`. It returns an ordinary QQ HTTP response including redirects and error statuses. The defaults are a 20 MiB body limit and a 30 second timeout. Pass `pool=&client` with a `std/http_tls` client for repeated downloads. Check the status before consuming `resp.body()` or transferring its bytes with `resp.into_body()`.

`cdn.decode_png(data,max_pixels=png.DEFAULT_MAX_PIXELS)` returns an owned `png.Image` with `w`, `h` and row-major RGBA8 pixels from `image.as_bytes()`. It accepts non-interlaced 8-bit grayscale and truecolor PNGs with optional alpha plus [indexed PNGs](https://www.w3.org/TR/png-3/#11PLTE) at 1, 2, 4 and 8 bits per pixel, including palette transparency and Discord’s default avatars. The pixel budget defaults to 8,388,608 and applies independently of `max_body`. `png.PngErr` distinguishes invalid dimensions or budget (`badsize`), malformed or unsupported PNGs (`badpng`), checksum failures (`crc`), invalid compressed streams (`deflate`) and oversized compressed payloads (`oom`).

For [image data fields](https://docs.discord.com/developers/reference#image-data), `cdn.data_uri(bytes)?` base64-encodes PNG, JPEG or GIF. It identifies the MIME type by file header. Validate untrusted files separately.

## Signed attachments

Pass the original [signed attachment URL](https://docs.discord.com/developers/reference#signed-attachment-cdn-urls) to `cdn.fetch`. Keep its query private and intact. `meta=cdn.attachment(address)?` reads `meta.issued_at` and `meta.expires_at` in Unix seconds. Discord verifies the signature on retrieval. Fetch the message again for a fresh URL after expiry. For Discord embed fields use `meta.embed_url`, which borrows the original URL without its query.

Run `qq test src/cdn.qq tests/png_test.qq` for the offline suite.
