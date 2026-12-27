# Discord OAuth2

Import `qqcord/oauth2` in a consuming package or `src/oauth2` in this checkout. The URL and request builders run locally. Only `request.send(&client)` contacts Discord.

## Install the app

`oauth2.invite(client_id)?` uses the application's [default install settings](https://docs.discord.com/developers/resources/application#configuring-an-install-link-and-default-install-settings). Pass explicit scopes and a permission bitmask to customize the link. Enable the requested installation context in the Developer Portal.

```qq
import qqcord/oauth2
import qqcord/permissions
import std/str

test "install a bot in one guild or install commands for a user":
 app="42"
 mask=permissions.VIEW_CHANNEL|permissions.SEND_MESSAGES
 guild=oauth2.invite(app,["bot","applications.commands"],permissions=mask,
  guild_id="55",disable_guild_select=true,integration_type=oauth2.GUILD_INSTALL)?
 user=oauth2.invite(app,["applications.commands"],integration_type=oauth2.USER_INSTALL)?
 assert(str.contains(guild,"permissions=3072"))
 assert(str.contains(user,"integration_type=1"))
```

The example IDs stand in for the application ID and guild ID. A fixed guild selector guides installation. Verify guild membership through Discord before granting access to guild resources.

## Authorize with a code

Register the exact redirect URI in [Discord's Developer Portal](https://discord.com/developers/applications). Use HTTPS. The helper also accepts [local loopback HTTP](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.6) and [Discord's mobile callback](https://docs.discord.com/developers/discord-social-sdk/development-guides/account-linking-on-mobile) with PKCE.

Generate independent values per attempt. `nonce()` uses the operating system's secure random source. Save the state and verifier together in a short-lived record bound to the initiating browser session. Redirect the browser to the returned URL. The verifier stays private.

```qq
import qqcord/oauth2
import std/str

test "prepare an authorization and simulate its redirect":
 app="42"
 redirect="https://app.example/callback"
 state=oauth2.nonce()?
 verifier=oauth2.nonce()?
 link=oauth2.authorize(app,redirect,state,["identify"],verifier=verifier)?
 assert(str.contains(link,"code_challenge_method=S256"))
 query=f"code=example&state={state}&iss=https%3A%2F%2Fdiscord.com"
 code=oauth2.callback(query,state)?
 assert(code=="example")
 _=oauth2.exchange(app,code,redirect,verifier=verifier)?
```

On return, retrieve and consume the saved attempt once. Pass the original query string to `callback`. It checks the saved state and [Discord issuer](https://discord.com/.well-known/oauth-authorization-server), rejects duplicate OAuth parameters and returns the decoded code. Handle `denied` for a provider error and `badcallback` for invalid input. Never log the query, verifier, token requests or token responses.

Use `authorize` for additional scopes such as `webhook.incoming`. It also accepts the install options above and `prompt="consent"` or `prompt="none"`. Discord supports [S256 PKCE](https://docs.discord.com/developers/topics/oauth2#authorization-code-grant-pkce) for public and confidential apps, except for `role_connections.write`. For that scope, omit the verifier and exchange the code on a backend with `client_secret=secret`.

## Send a form

Use `rest.anonymous()` for the HTTP transport. The form carries the client ID and any client secret. Credentials stay out of request URLs. This example performs the code exchange when called.

```qq
import qqcord/oauth2
import qqcord/rest

exchange_code(app,redirect,query,saved_state,verifier str) Buf!rest.Error|badcallback|denied|badoauth|api uses alloc io net sync:
 code=oauth2.callback(query,saved_state)?
 request=oauth2.exchange(app,code,redirect,verifier=verifier)?
 client=rest.anonymous()
 rest.expect(request.send(&client)?)?
```

`send` returns the complete HTTP response. Use `rest.check(&response)?` to check status while retaining the body, or `rest.expect(response)?` for the successful JSON bytes. A token response can include `access_token`, `refresh_token`, `scope` and `expires_in` in seconds. Store tokens privately and use `rest.bearer(access_token)?` for authorized API calls.

| Request | Builder |
| --- | --- |
| Exchange a code using PKCE | `oauth2.exchange(app,code,redirect,verifier=verifier)?` |
| Refresh an authorization | `oauth2.refresh(app,refresh_token,client_secret=secret)?` |
| Obtain an application token | `oauth2.client_credentials(app,secret,["applications.commands.update"])?` |
| Revoke an authorization | `oauth2.revoke(app,token,client_secret=secret,token_type_hint="access_token")?` |

Only apps configured as **Public Client** can refresh without their secret. Keep client secrets on the backend. [Revocation](https://docs.discord.com/developers/topics/oauth2#authorization-code-grant-token-revocation-example) invalidates all access and refresh tokens for that authorization. The optional hint can also be `"refresh_token"`.

Run `qq test src/oauth2.qq` for offline tests including the [RFC 7636 example](https://www.rfc-editor.org/rfc/rfc7636.html#appendix-B), redirect validation and mock token requests.
