# Moving from DiscordGo

This index covers the exported functions and methods declared on exported types in [DiscordGo at f43dd94](https://github.com/bwmarrin/discordgo/tree/f43dd94faaacd5b163e9e783f14b5bd8be639fc9). Search for a Go name to find the corresponding QQ call. The first column header names the Go receiver for `Session` and `State`. Other methods include the receiver inline.

Use `rest.bot(token)?`, `rest.bearer(token)?` or `rest.anonymous()` to choose the HTTP identity. Pass a route to `client.request(route,body,query=...,reason=...,files=...)?`. The body and query are optional. Supply decimal ID strings, decoded path segments and a query without its leading question mark. Check the HTTP status with `rest.check(&response)?` or consume the response with `rest.expect(response)?`. Results are owned JSON bytes or borrowed views. Keep owners alive while reading views with `std/json`.

- A mapping can require several steps. A route covers the HTTP operation. The caller supplies payload fields, query parameters, pagination and any cache fallback described below.
- **Partial** marks a difference in behavior or a missing option. **QQ** uses language or standard library operations.
- **Outside** means the older operation lacks a matching current public bot endpoint. **Retired** refers to explicit Discord changes. Neither label implies that a request should be sent to a legacy URL.

## Client and transport

| Package | qqcord | Migration |
| --- | --- | --- |
| `New` | `rest.bot`, `rest.bearer`, `rest.anonymous`, `gateway.run` | Construct the HTTP client separately from the Gateway. Pass a raw token. |
| `WithClient` | `rest.Client.raw_with` | Supply a compatible HTTPS worker for this call. The worker receives credentials and must enforce TLS and protect headers. |
| `WithRetryOnRatelimit` | `rest.Client.request` | Set `client.retries` to zero to disable 429 retries. Bound waits with `max_wait_ms`. |
| `WithRestRetries` | `rest.Client.request` | Set retry_5xx in rest.Options per call. Defaults to zero. A transport failure never replays a possibly accepted mutation. |
| `WithHeader`, `WithLocale` | `rest.Client.request` | Set headers or locale in rest.Options. The client owns framing, credentials, compression and audit headers. |
| `WithAuditLogReason` | `rest.Client.request`, `rest.Client.raw` | Pass `reason=` with the unencoded reason. |
| `WithContext` | `rest.Client.request` | Pass ctx in rest.Options. Cancellation interrupts waits and prevents new requests. A pending HTTPS operation observes its deadline. |
| `NewRatelimiter` | `limits.new` | Client.fork() shares a limiter. Independent new clients have separate quotas. |
| `NewState` | `state.cache` | Opt into message retention with `messages_per_channel`. |
| `MakeIntent` | QQ | Combine `intents` constants with bitwise OR. |
| `SnowflakeTimestamp` | `snowflake.timestamp_ms` | Returns Unix milliseconds. |
| `MultipartBodyWithJSON` | `upload.attachments`, `upload.form` | `client.request` accepts files directly. |
| `VerifyInteraction` | `server.key`, `server.Key.verify`, `server.Key.respond` | Supply the exact HTTP body, signed timestamp and current Unix seconds. |
| `GuildAllChannelsID` | `commands.guild_all_channels_id` | Guild ID minus one. |
| `NewMessageEdit` | `messages.draft`, `routes.update_message` | Put the channel and message IDs on the route. |
| `MessageComponentFromJSON` | `components.parse` | Keeps the component's raw fields and numeric kind. |

| Session | qqcord | Migration |
| --- | --- | --- |
| `Request`, `RequestRaw` | `rest.Client.request`, `rest.Client.raw` | Use bound routes for the Discord v10 origin. For other origins use std/http_tls with distinct authentication. |
| `RequestWithBucketID`, `RequestWithLockedBucket` | `rest.Client.request`, `limits.Limiter.reserve` | Set route.bucket to group calls under a custom key. For manual reservation use your own transport and call observe after the exchange. |

| Other methods | qqcord | Migration |
| --- | --- | --- |
| `RateLimiter.GetBucket`, `RateLimiter.LockBucket`, `RateLimiter.LockBucketObject`, `Bucket.Release` | `limits.Limiter.reserve`, `limits.Limiter.observe` | The bound route identifies the bucket. Reserve a slot atomically, wait and retry on a positive delay, then report the response. No mutex is held across I/O. |
| `RateLimiter.GetWaitTime` | `limits.Limiter.wait_ms`, `rest.retry_after_ms` | Inspect the bucket before a request or read a retry delay from the response. |
| `TooManyRequests.UnmarshalJSON`, `RateLimitError.Error` | `rest.retry_after_ms`, `rest.check` | Inspect the status and delay in milliseconds. Avoid printing URLs with tokens. |
| `RESTError.Error` | `rest.check`, `rest.code` | Read Discord's error code and body before dropping the response. |

## Applications, users and guilds

For the supported application lifecycle see [Discord's application resource](https://docs.discord.com/developers/resources/application). The old `/oauth2/applications` administration methods differ from [OAuth2 authorization and grants](oauth2.md).

| Session | qqcord | Migration |
| --- | --- | --- |
| `Application` | `routes.get_application`, `routes.get_my_application`, `routes.get_my_oauth2_application` | Use the explicit ID route or the current application variant. |
| `ApplicationUpdate` | Partial `routes.update_application`, `routes.update_my_application` | PATCH supports fields such as description, icon and tags. The legacy name edit is unavailable. |
| `Applications`, `ApplicationCreate`, `ApplicationDelete` | Outside | Manage owned apps in the [Developer Portal](https://discord.com/developers/applications). |
| `ApplicationAssets` | Outside | No asset-list operation. `cdn.image` renders an application asset URL given its ID. |
| `ApplicationBotCreate` | Retired | Discord [creates a bot for every application](https://docs.discord.com/developers/topics/oauth2#bot-users). |
| `User` | `routes.get_user`, `routes.get_my_user` | Use the second route for `@me`. |
| `UserAvatar`, `UserAvatarDecode` | `routes.get_user`, `cdn.profile`, `cdn.Profile.avatar`, `cdn.fetch`, `cdn.decode_png` | Choose PNG and [decode the downloaded bytes](cdn.md#fetch-bytes) to RGBA8. |
| `UserUpdate` | `routes.update_my_user`, `cdn.data_uri` | Supply username, avatar or banner fields. |
| `UserConnections` | `routes.list_my_connections` | Requires appropriate user authorization. |
| `UserChannelCreate` | `routes.create_dm` | Send `recipient_id`. |
| `UserGuildMember` | `routes.get_my_guild_member` | Current user's guild member. |
| `UserGuilds` | `routes.list_my_guilds` | Pass pagination and `with_counts` in the query. |
| `UserChannelPermissions` | `state.Cache.permissions`, `routes.get_channel_member_permissions`, `permissions.resolve` | Handle a cache miss explicitly. |
| `UserVoiceState` | `routes.get_voice_state`, `routes.get_self_voice_state` | Select the self route for `@me`. |
| `Guild`, `GuildWithCounts` | `routes.get_guild` | Add `with_counts=true` for counts. |
| `GuildPreview` | `routes.get_guild_preview` | Guild preview. |
| `GuildCreate`, `GuildCreateWithTemplate` | Retired | Discord [removed guild creation by apps](https://docs.discord.com/developers/change-log#guild-create-deprecation). |
| `GuildDelete` | Outside | No bot deletion endpoint. Discord [transferred ownership](https://docs.discord.com/developers/change-log#deprecating-guild-creation-by-apps). Leaving a guild preserves it. |
| `GuildEdit` | `routes.update_guild` | Send partial fields. Voice regions are channel settings. |
| `GuildLeave` | `routes.leave_guild` | Removes the current bot's membership. |
| `GuildBans` | `routes.list_guild_bans` | Query `before`, `after` or `limit`. |
| `GuildBan` | `routes.get_guild_ban` | Look up one user. |
| `GuildBanCreate`, `GuildBanCreateWithReason` | `routes.ban_user_from_guild` | Use `delete_message_seconds` in the body and `reason=` on the request. |
| `GuildBanDelete` | `routes.unban_user_from_guild` | Remove a ban. |
| `GuildMembers` | `routes.list_guild_members` | Paginate with `after`. |
| `GuildMembersSearch` | `routes.search_guild_members` | Pass `query` and optional `limit`. |
| `GuildMember` | `routes.get_guild_member` | Select a member by user ID. |
| `GuildMemberAdd` | `routes.add_guild_member` | Requires the user's authorized `guilds.join` access token in the body. |
| `GuildMemberDelete`, `GuildMemberDeleteWithReason` | `routes.delete_guild_member` | Optional `reason=` on the request. |
| `GuildMemberEdit`, `GuildMemberEditComplex` | `routes.update_guild_member` | Supply only changed fields. |
| `GuildMemberMove`, `GuildMemberMute`, `GuildMemberDeafen`, `GuildMemberTimeout` | `routes.update_guild_member` | Set `channel_id`, `mute`, `deaf` or `communication_disabled_until`. JSON null disconnects or clears a timeout. |
| `GuildMemberNickname` | `routes.update_guild_member`, `routes.update_my_guild_member`, `routes.update_my_guild_nick` | Use `nick`. Prefer the current member route for the bot. |
| `GuildMemberRoleAdd` | `routes.add_guild_member_role` | One role at a time. |
| `GuildMemberRoleRemove` | `routes.delete_guild_member_role` | One role at a time. |
| `GuildChannels` | `routes.list_guild_channels` | Fetch active threads separately. |
| `GuildChannelCreate`, `GuildChannelCreateComplex` | `routes.create_guild_channel` | Include type and name. |
| `GuildChannelsReorder` | `routes.bulk_update_guild_channels` | Send an array of position changes. |
| `GuildInvites` | `routes.list_guild_invites` | All guild invites. |
| `GuildRoles` | `routes.list_guild_roles` | All guild roles. |
| `GuildRole` | `routes.get_guild_role` | One role. |
| `GuildRoleCreate` | `routes.create_guild_role` | Send permission bits as decimal strings. |
| `GuildRoleEdit` | `routes.update_guild_role` | Partial role fields. |
| `GuildRoleReorder` | `routes.bulk_update_guild_roles` | Send an array of positions. |
| `GuildRoleDelete` | `routes.delete_guild_role` | Remove a role. |
| `GuildRoleMemberCounts` | `routes.guild_role_member_counts` | Map of role IDs to counts. |
| `GuildPruneCount` | `routes.preview_prune_guild` | Query `days` and optional roles. |
| `GuildPrune` | `routes.prune_guild` | Send prune parameters in the body. |
| `GuildIntegrations` | `routes.list_guild_integrations` | Retrieve [guild integrations](https://docs.discord.com/developers/resources/guild#get-guild-integrations). |
| `GuildIntegrationCreate`, `GuildIntegrationEdit` | Outside | The current documented guild API offers list and delete only. |
| `GuildIntegrationDelete` | `routes.delete_guild_integration` | Remove an integration. |
| `GuildIcon`, `GuildSplash` | `routes.get_guild`, `cdn.image`, `cdn.fetch`, `cdn.decode_png` | Use the guild icon or splash hash. Choose `format="png"` and [decode the response](cdn.md#fetch-bytes). |
| `GuildEmbed` | `routes.get_guild_widget_settings` | The legacy embed endpoint is the guild widget settings resource. |
| `GuildEmbedEdit` | `routes.update_guild_widget_settings` | Change widget settings. |
| `GuildAuditLog` | `routes.list_guild_audit_log_entries` | Supply filters and pagination as query parameters. |

## Emoji, templates and channels

| Session | qqcord | Migration |
| --- | --- | --- |
| `GuildEmojis`, `GuildEmoji` | `routes.list_guild_emojis`, `routes.get_guild_emoji` | List a guild's emoji or read one by ID. |
| `GuildEmojiCreate`, `GuildEmojiEdit`, `GuildEmojiDelete` | `routes.create_guild_emoji`, `routes.update_guild_emoji`, `routes.delete_guild_emoji` | Encode an uploaded image with `cdn.data_uri`. |
| `ApplicationEmojis`, `ApplicationEmoji` | `routes.list_application_emojis`, `routes.get_application_emoji` | The application list response wraps its entries under `items`. |
| `ApplicationEmojiCreate`, `ApplicationEmojiEdit`, `ApplicationEmojiDelete` | `routes.create_application_emoji`, `routes.update_application_emoji`, `routes.delete_application_emoji` | Use an application ID. |
| `GuildTemplate`, `GuildTemplates` | `routes.get_guild_template`, `routes.list_guild_templates` | Fetch one by code or list by guild ID. |
| `GuildTemplateCreate`, `GuildTemplateSync` | `routes.create_guild_template`, `routes.sync_guild_template` | Sync takes a guild ID and template code. |
| `GuildTemplateEdit`, `GuildTemplateDelete` | `routes.update_guild_template`, `routes.delete_guild_template` | Supply the template code. |
| `Channel`, `ChannelDelete` | `routes.get_channel`, `routes.delete_channel` | A delete also closes a DM. |
| `ChannelEdit`, `ChannelEditComplex` | `routes.update_channel` | Send a partial channel or thread object. |
| `ChannelTyping` | `routes.trigger_typing_indicator` | One indication per call. |
| `ChannelInvites`, `ChannelInviteCreate` | `routes.list_channel_invites`, `routes.create_channel_invite` | The creation body controls limits and expiry. |
| `ChannelPermissionSet`, `ChannelPermissionDelete` | `routes.set_channel_permission_overwrite`, `routes.delete_channel_permission_overwrite` | Use the role or member ID as the overwrite ID. |
| `ChannelNewsFollow` | `routes.follow_channel` | Set `webhook_channel_id`. |
| `Invite`, `InviteWithCounts`, `InviteComplex` | `routes.invite_resolve` | Use `with_counts` or `guild_scheduled_event_id`. Read `expires_at` on the invite directly. |
| `InviteDelete` | `routes.invite_revoke` | Revokes the invite. |
| `InviteAccept` | Retired | Discord [discontinued bot invite acceptance](https://docs.discord.com/developers/change-log#deprecation-accept-invite-endpoint). Use a bot [installation link](oauth2.md). |

## Messages, reactions and threads

QQ message builders disable mention parsing by default. Extend `messages.draft()` with JSON fields, then pass the finished object to the appropriate route. For files, pass `files=` to the request.

| Session | qqcord | Migration |
| --- | --- | --- |
| `ChannelMessages`, `ChannelMessage` | `routes.list_messages`, `routes.get_message` | Use a single cursor such as `before` for a page. |
| `ChannelMessageSend` | `rest.Client.send`, `routes.create_message` | The shortcut returns the created message as owned JSON. |
| `ChannelMessageSendComplex`, `ChannelMessageSendTTS` | `routes.create_message`, `messages.draft` | Add `tts=true` or other fields to a draft. |
| `ChannelMessageSendEmbed`, `ChannelMessageSendEmbeds` | `routes.create_message`, `messages.embed`, `messages.embeds` | Add the finished embeds array to the draft. |
| `ChannelMessageSendReply`, `ChannelMessageSendEmbedReply`, `ChannelMessageSendEmbedsReply` | `routes.create_message`, `messages.reply`, `messages.embeds` | A reply builder accepts additional fields. |
| `ChannelMessageEdit`, `ChannelMessageEditComplex` | `routes.update_message`, `messages.draft` | Omit unchanged fields. |
| `ChannelMessageEditEmbed`, `ChannelMessageEditEmbeds` | `routes.update_message`, `messages.embeds` | Replace the embeds array. |
| `ChannelMessageDelete` | `routes.delete_message` | One message. |
| `ChannelMessagesBulkDelete` | `routes.bulk_delete_messages`, `messages.bulk_delete` | Supply 2–100 unique IDs. Skip an empty list, delete one directly and split larger inputs explicitly. |
| `ChannelMessagePin`, `ChannelMessageUnpin`, `ChannelMessagesPinned` | `routes.create_pin`, `routes.delete_pin`, `routes.list_pins` | The current list supports `before` and `limit`. |
| `ChannelFileSend`, `ChannelFileSendWithMessage` | `routes.create_message`, `upload.attachments` | Supply file bytes, filenames and optional content. |
| `ChannelMessageCrosspost` | `routes.crosspost_message` | Publish an announcement. |
| `MessageReactionAdd` | `routes.add_my_message_reaction` | Pass Unicode or `name:id`. The route encodes the segment. |
| `MessageReactionRemove` | `routes.delete_my_message_reaction`, `routes.delete_user_message_reaction` | Use the first route for `@me`. |
| `MessageReactionsRemoveAll`, `MessageReactionsRemoveEmoji` | `routes.delete_all_message_reactions`, `routes.delete_all_message_reactions_by_emoji` | Clear the whole message or one emoji. |
| `MessageReactions` | Partial `routes.list_message_reactions_by_emoji` | Paginate with `after`. The current documented options omit the old `before` argument. |
| `PollAnswerVoters`, `PollExpire` | `routes.get_answer_voters`, `routes.poll_expire` | To create a poll, add `messages.poll` to a draft. |
| `MessageThreadStart`, `MessageThreadStartComplex` | `routes.create_thread_from_message` | Use the parent message ID. |
| `ThreadStart`, `ThreadStartComplex` | `routes.create_thread` | Supply the channel ID and thread settings. |
| `ForumThreadStart`, `ForumThreadStartComplex`, `ForumThreadStartEmbed`, `ForumThreadStartEmbeds` | `routes.create_thread`, `messages.draft`, `messages.embeds` | Put the starter message under `message`. |
| `ThreadJoin`, `ThreadLeave` | `routes.join_thread`, `routes.leave_thread` | Changes the bot's own membership. |
| `ThreadMemberAdd`, `ThreadMemberRemove` | `routes.add_thread_member`, `routes.delete_thread_member` | Supply the other user's ID. |
| `ThreadMember`, `ThreadMembers` | `routes.get_thread_member`, `routes.list_thread_members` | Use `with_member` for member details. |
| `GuildThreadsActive` | `routes.get_active_guild_threads` | [Active threads](https://docs.discord.com/developers/resources/guild#list-active-guild-threads) for a guild. |
| `ThreadsActive` | `routes.get_active_guild_threads`, `events.active_threads` | Fetch the guild list, then [select the parent channel](events.md#active-threads-in-one-channel) and join memberships by thread ID. |
| `ThreadsArchived`, `ThreadsPrivateArchived`, `ThreadsPrivateJoinedArchived` | `routes.list_public_archived_threads`, `routes.list_private_archived_threads`, `routes.list_my_private_archived_threads` | The joined-private cursor is a thread ID. The other cursors are archive timestamps. |

## Webhooks, commands and interactions

Token routes use `rest.anonymous()`. Keep tokens out of logs. See the [interaction guide](interactions.md) for self-hosted HTTP and inline responses.

| Session | qqcord | Migration |
| --- | --- | --- |
| `WebhookCreate` | `routes.create_webhook` | Supply a name and optional avatar. |
| `ChannelWebhooks`, `GuildWebhooks` | `routes.list_channel_webhooks`, `routes.get_guild_webhooks` | Choose channel or guild scope. |
| `Webhook`, `WebhookWithToken` | `routes.get_webhook`, `routes.get_webhook_by_token` | Bot credentials or webhook token. |
| `WebhookEdit`, `WebhookEditWithToken` | `routes.update_webhook`, `routes.update_webhook_by_token` | Moving a webhook requires the bot route. |
| `WebhookDelete`, `WebhookDeleteWithToken` | `routes.delete_webhook`, `routes.delete_webhook_by_token` | Use the route matching the credential. |
| `WebhookExecute`, `WebhookThreadExecute` | `routes.execute_webhook` | Use `wait=true` for a message response or `thread_id` for a target thread. |
| `WebhookMessage`, `WebhookMessageEdit`, `WebhookMessageDelete` | `routes.get_webhook_message`, `routes.update_webhook_message`, `routes.delete_webhook_message` | Supply webhook ID, token and message ID. |
| `ApplicationCommandCreate` | `routes.create_application_command`, `routes.create_guild_application_command`, `commands.command` | Pick global or guild registration. |
| `ApplicationCommandEdit` | `routes.update_application_command`, `routes.update_guild_application_command` | Supply the command ID and changed fields. |
| `ApplicationCommandBulkOverwrite` | `routes.bulk_set_application_commands`, `routes.bulk_set_guild_application_commands` | Replaces the entire command list in the chosen scope. |
| `ApplicationCommandDelete` | `routes.delete_application_command`, `routes.delete_guild_application_command` | Remove one command. |
| `ApplicationCommand` | `routes.get_application_command`, `routes.get_guild_application_command` | Look up one command. |
| `ApplicationCommands` | `routes.list_application_commands`, `routes.list_guild_application_commands` | Optional `with_localizations`. |
| `GuildApplicationCommandsPermissions`, `ApplicationCommandPermissions` | `routes.list_guild_application_command_permissions`, `routes.get_guild_application_command_permissions` | All overrides or one command's overrides. |
| `ApplicationCommandPermissionsEdit` | `routes.set_guild_application_command_permissions`, `commands.permissions` | Requires an authorized OAuth2 bearer token. |
| `ApplicationCommandPermissionsBatchEdit` | Retired `routes.batch_edit_application_command_permissions` | Discord [disabled the batch endpoint](https://docs.discord.com/developers/interactions/application-commands#batch-edit-application-command-permissions). The constructor documents the path only. Edit one command at a time. |
| `InteractionRespond` | `routes.create_interaction_response`, `interactions.callback`, `interactions.reply`, `app.dispatch` | Send one initial callback or respond inline to an HTTP delivery. |
| `InteractionResponse`, `InteractionResponseEdit`, `InteractionResponseDelete` | `routes.get_original_webhook_message`, `routes.update_original_webhook_message`, `routes.delete_original_webhook_message` | Use the application ID and interaction token. |
| `FollowupMessageCreate` | `routes.execute_webhook` | Use the application ID as the webhook ID. |
| `FollowupMessageEdit`, `FollowupMessageDelete` | `routes.update_webhook_message`, `routes.delete_webhook_message` | Also supply the follow-up message ID. |

## Stages, scheduling, moderation and billing

| Session | qqcord | Migration |
| --- | --- | --- |
| `StageInstanceCreate`, `StageInstance` | `routes.create_stage_instance`, `routes.get_stage_instance` | Identify a stage by channel ID. |
| `StageInstanceEdit`, `StageInstanceDelete` | `routes.update_stage_instance`, `routes.delete_stage_instance` | Update or end a live stage. |
| `GuildScheduledEvents`, `GuildScheduledEvent` | `routes.list_guild_scheduled_events`, `routes.get_guild_scheduled_event` | Add `with_user_count=true` for counts. |
| `GuildScheduledEventCreate`, `GuildScheduledEventEdit`, `GuildScheduledEventDelete` | `routes.create_guild_scheduled_event`, `routes.update_guild_scheduled_event`, `routes.delete_guild_scheduled_event` | External events require location metadata and an end time. |
| `GuildScheduledEventUsers` | `routes.list_guild_scheduled_event_users` | Optional `with_member`, cursor and limit. |
| `GuildOnboarding`, `GuildOnboardingEdit` | `routes.get_guilds_onboarding`, `routes.put_guilds_onboarding` | Retrieve or update onboarding. |
| `AutoModerationRules`, `AutoModerationRule` | `routes.list_auto_moderation_rules`, `routes.get_auto_moderation_rule` | List all or fetch one. |
| `AutoModerationRuleCreate`, `AutoModerationRuleEdit`, `AutoModerationRuleDelete` | `routes.create_auto_moderation_rule`, `routes.update_auto_moderation_rule`, `routes.delete_auto_moderation_rule` | Use guild ID and, for existing rules, rule ID. |
| `ApplicationRoleConnectionMetadata`, `ApplicationRoleConnectionMetadataUpdate` | `routes.get_application_role_connections_metadata`, `routes.update_application_role_connections_metadata` | Manage the application's linked role fields. |
| `UserApplicationRoleConnection`, `UserApplicationRoleConnectionUpdate` | `routes.get_application_user_role_connection`, `routes.update_application_user_role_connection` | Requires user authorization. |
| `SKUs` | `routes.list_skus` | List an application's SKUs. |
| `Entitlements`, `EntitlementConsume` | `routes.get_entitlements`, `routes.consume_entitlement` | Filter by user or guild, or consume one entitlement. |
| `EntitlementTestCreate`, `EntitlementTestDelete` | `routes.create_entitlement`, `routes.delete_entitlement` | Test entitlements only. |
| `Subscriptions`, `Subscription` | `routes.get_sku_subscriptions`, `routes.get_sku_subscription` | List for a SKU or fetch a specific subscription. |

## Gateway and voice

The [Gateway guide](gateway.md) explains dispatch order, handler lifetime and reconnects. [Voice](voice.md) uses a separate worker with the optional native media driver. The caller pumps voice events and paces Opus audio.

| Session | qqcord | Migration |
| --- | --- | --- |
| `Gateway`, `GatewayBot` | `routes.get_gateway`, `routes.get_bot_gateway` | Use the bot variant for shard and start-limit data. |
| `Open` | `gateway.run` | Runs one shard until stopped. Use a worker if the caller needs to continue. |
| `AddHandler`, `AddHandlerOnce` | `events.dispatcher`, `events.Dispatcher.on`, `events.Dispatcher.cancel`, `events.Dispatcher.dispatch`, `gateway.run` | [Register listeners](events.md) by Gateway name or `"*"` in delivery order. Set `once=true` or cancel by registration ID. |
| `HeartbeatLatency` | `gateway.run` | Read `conn.latency_ms` at dispatch time. Absent before the first ACK. |
| `UpdateGameStatus`, `UpdateWatchStatus`, `UpdateStreamingStatus`, `UpdateListeningStatus`, `UpdateCustomStatus` | `gateway.presence`, `gateway.Connection.update_presence` | Pass the activity kind, stream URL when needed and idle time in milliseconds. Use an empty activity list to clear. |
| `UpdateStatusComplex` | `gateway.Connection.update_presence` | Pass the complete presence JSON. |
| `RequestGuildMembers`, `RequestGuildMembersList` | `gateway.Connection.members`, `gateway.Connection.members_by_id` | Request a prefix, the full list or up to 100 IDs. Correlate chunks by nonce. |
| `RequestGuildMembersBatch`, `RequestGuildMembersBatchList` | `gateway.Connection.members_many`, `gateway.Connection.members_by_id_many` | Group IDs by shard. The helper validates the full batch, then [sends one request per guild](https://docs.discord.com/developers/events/gateway-events#request-guild-members). |
| `GatewayWriteStruct` | `gateway.Connection.send` | [Encode the data with std/serde](gateway.md) and pass its opcode separately. All five application opcodes are supported. The worker owns Identify, Resume and heartbeats. |
| `Close`, `CloseWithCode` | `gateway.Connection.disconnect` | Default close code 1000. A handler can also return false. |
| `VoiceRegions` | `routes.list_voice_regions` | Global region list. |
| `ChannelVoiceJoinManual` | `gateway.Connection.voice` | Signals the voice state change. |
| `ChannelVoiceJoin` | `gateway.Connection.voice`, `voice.join`, `voice.Join.update`, `voice.connect` | Collect both matching dispatches and open a media session. |

| Other methods | qqcord | Migration |
| --- | --- | --- |
| `VoiceConnection.Speaking` | `voice.Session.speaking`, `voice.Session.stop` | Set speaking flags or send the silence tail and clear speaking. |
| `VoiceConnection.ChangeChannel` | `gateway.Connection.voice`, `voice.join`, `voice.connect` | Gather fresh credentials when moving. |
| `VoiceConnection.Disconnect`, `VoiceConnection.Close` | `voice.Session.finish`, `gateway.Connection.voice` | Close the media session. Use an empty channel ID to leave on the main Gateway. |
| `VoiceConnection.AddHandler` | `voice.Session.poll` | Handle speaking events from the media loop. |

## State

Call `cache.apply(event.name(),event.data())?` in dispatch order. Read a cached view before the next mutation. Updates take Discord dispatch JSON and may affect related indexes, so a synthetic removal can change more than one object.

| State | qqcord | Migration |
| --- | --- | --- |
| `OnInterface` | `state.Cache.apply` | Unknown event names leave the cache unchanged. |
| `Guild`, `Channel`, `Member` | `state.Cache.guild`, `state.Cache.channel`, `state.Cache.member` | Member and channel collections have separate indexes. |
| `Presence`, `VoiceState` | `state.Cache.presence`, `state.Cache.voice_state` | Use guild and user IDs. |
| `Role`, `Emoji` | `state.Cache.role`, `state.Cache.emoji` | Look up an entry in the guild snapshot. |
| `Message` | `state.Cache.message` | Requires a positive retention limit. |
| `GuildAdd`, `GuildRemove` | `state.Cache.apply` | Feed `GUILD_CREATE` or `GUILD_DELETE`. An unavailable guild keeps its snapshot. |
| `MemberAdd`, `MemberRemove` | `state.Cache.apply` | Feed `GUILD_MEMBER_ADD`, `GUILD_MEMBER_UPDATE` or `GUILD_MEMBER_REMOVE`. |
| `PresenceAdd` | `state.Cache.apply` | Feed `PRESENCE_UPDATE`. |
| `PresenceRemove` | `state.Cache.remove_presence` | Remove one cached presence without evicting the member. |
| `RoleAdd`, `RoleRemove` | `state.Cache.apply` | Feed guild role create, update and delete events. |
| `ChannelAdd`, `ChannelRemove` | `state.Cache.apply` | Feed channel or thread create, update and delete events. |
| `ThreadListSync`, `ThreadMembersUpdate`, `ThreadMemberUpdate` | `state.Cache.apply`, `state.Cache.thread_member` | Apply each dispatch, then query thread membership. |
| `EmojiAdd`, `EmojisAdd` | `state.Cache.set_emoji`, `state.Cache.apply` | Use set_emoji for a single object or apply GUILD_EMOJIS_UPDATE with a replacement list. |
| `MessageAdd`, `MessageRemove` | `state.Cache.apply` | Create, update and delete events respect the per-channel retention limit. |
| `UserChannelPermissions` | `state.Cache.permissions` | Thread permissions use the parent channel. |
| `MessagePermissions` | `permissions.resolve` | Pass the guild, message member, channel and author ID. |
| `UserColor`, `MessageColor` | `state.Cache.color`, `permissions.color` | Pass a guild ID with the user ID, or guild and member JSON. Handle missing data explicitly. |

## Messages, identity and images

| Other methods | qqcord | Migration |
| --- | --- | --- |
| `User.String` | `format.tag` | Legacy discriminators are preserved. |
| `User.DisplayName`, `Member.DisplayName` | `format.display_name` | Nickname, global name, then username. |
| `User.Mention`, `Member.Mention`, `Role.Mention`, `Channel.Mention` | `format.mention` | Select `user`, `nickname`, `role` or `channel`. Formatting alone does not enable notifications. |
| `Channel.IsThread` | `state.is_thread` | Checks announcement, public and private thread types. |
| `Emoji.APIName`, `Emoji.MessageFormat` | `format.reaction`, `format.emoji` | Choose the reaction identifier or message markup. |
| `Message.GetCustomEmojis` | `format.tokens`, `format.Tokens.next` | Filter on `format.Kind.emoji`. |
| `Message.ContentWithMentionsReplaced`, `Message.ContentWithMoreMentionsReplaced` | `format.replace_mentions` | Pass a cache to look up nicknames, channels and mentionable roles. |
| `Message.Reference`, `Message.SoftReference`, `Message.Forward` | `messages.reply`, `messages.forward` | These build bodies. Use `soft=true` if the original may be gone. |
| `MessageEdit.SetContent`, `MessageEdit.SetEmbed`, `MessageEdit.SetEmbeds` | `messages.draft`, `messages.embed`, `messages.embeds` | Add the completed embeds array before finishing the draft. |
| `Message.UnmarshalJSON`, `MessageCreate.UnmarshalJSON`, `MessageUpdate.UnmarshalJSON`, `MessageDelete.UnmarshalJSON` | `gateway.Event.data`, `components.parse` | Read the dispatch data as JSON. Updates may be partial. |
| `Role.IconURL`, `GuildPreview.IconURL`, `Guild.IconURL`, `Guild.BannerURL` | `cdn.image` | Choose the relevant kind, ID, hash, size and format. |
| `User.DefaultAvatarIndex` | `cdn.default_index` | Supply the ID and optional legacy discriminator. |
| `User.AvatarURL`, `Member.AvatarURL`, `User.BannerURL`, `Member.BannerURL` | `cdn.profile`, `cdn.Profile.avatar`, `cdn.Profile.banner` | Pass user or member JSON and the guild ID for [guild-specific media](cdn.md). |
| `Roles.Len`, `Roles.Less`, `Roles.Swap` | QQ | Go sort helpers. Sort a QQ collection by descending position when needed. |
| `Locale.String` | `locale.name` | Look up a case-sensitive locale code. Use `??code` to preserve an unknown code. |
| `Activity.UnmarshalJSON`, `TimeStamps.UnmarshalJSON` | QQ | Read raw JSON with `std/json`. Normalize timestamp representation where needed. |
| `GuildScheduledEventParams.MarshalJSON`, `GuildMemberParams.MarshalJSON` | QQ | Set explicit null fields with `add_null` and omit unchanged fields. |

## Interaction data and components

| Other methods | qqcord | Migration |
| --- | --- | --- |
| `Interaction.UnmarshalJSON`, `InteractionCreate.UnmarshalJSON`, `ModalSubmitInteractionData.UnmarshalJSON` | `interactions.parse`, `interactions.Interaction.field` | Parse the full envelope. Find a submitted field by custom ID. |
| `Interaction.ApplicationCommandData`, `Interaction.MessageComponentData`, `Interaction.ModalSubmitData` | `interactions.Interaction.data` | Check `x.kind` and read the raw data object. |
| `ApplicationCommandInteractionData.Type`, `MessageComponentInteractionData.Type`, `ModalSubmitInteractionData.Type` | `interactions.parse` | Read `x.kind` on the parsed interaction. |
| `ApplicationCommandOptionType.String`, `InteractionType.String` | `commands.option_name`, `interactions.kind_name` | Pass the numeric type. Unknown IDs return `none`. |
| `ApplicationCommandInteractionData.GetOption`, `ApplicationCommandInteractionDataOption.GetOption` | `interactions.Interaction.option`, `interactions.Input.option` | Scope to a nested group or subcommand to disambiguate names. |
| `ApplicationCommandInteractionDataOption.IntValue`, `ApplicationCommandInteractionDataOption.UintValue`, `ApplicationCommandInteractionDataOption.FloatValue` | `interactions.Input.integer`, `interactions.Input.unsigned`, `interactions.Input.number` | Read integers directly from JSON without converting through a float. |
| `ApplicationCommandInteractionDataOption.StringValue`, `ApplicationCommandInteractionDataOption.BoolValue` | `interactions.Input.text`, `interactions.Input.boolean` | Typed reads return optionals. |
| `ApplicationCommandInteractionDataOption.ChannelValue`, `ApplicationCommandInteractionDataOption.RoleValue`, `ApplicationCommandInteractionDataOption.UserValue` | `interactions.Interaction.resolve`, `routes.get_channel`, `routes.get_guild_role`, `routes.get_user` | Try the interaction's resolved objects first. Fetch additional data explicitly if needed. |

To read a component's `Type`, use `components.parse(raw)?` and inspect `kind`. To write it, use the listed builder and pass `finish()` to its parent. Builders return QQ JSON objects. Unknown optional fields in received objects remain available through `raw`.

| Other methods | qqcord | Migration |
| --- | --- | --- |
| `ActionsRow.MarshalJSON`, `ActionsRow.UnmarshalJSON`, `ActionsRow.Type` | `components.row`, `components.parse` | Group actions or one select menu. |
| `Button.MarshalJSON`, `Button.Type` | `components.button`, `components.link`, `components.premium` | Choose by target type. |
| `SelectMenu.MarshalJSON`, `SelectMenu.Type` | `components.select`, `components.choice` | Supply choices for a string select. |
| `TextInput.MarshalJSON`, `TextInput.Type` | `components.text_input` | Wrap the input in a label. |
| `Section.MarshalJSON`, `Section.UnmarshalJSON`, `Section.Type` | `components.section`, `components.parse` | Include the accessory. |
| `TextDisplay.MarshalJSON`, `TextDisplay.Type` | `components.text` | Markdown text for a modal or V2 message. |
| `Thumbnail.MarshalJSON`, `Thumbnail.Type` | `components.thumbnail` | A section accessory. |
| `MediaGallery.MarshalJSON`, `MediaGallery.Type` | `components.gallery`, `components.gallery_item` | Supply one to ten gallery items. |
| `FileComponent.MarshalJSON`, `FileComponent.Type` | `components.file` | Use the uploaded filename. |
| `Separator.MarshalJSON`, `Separator.Type` | `components.separator` | Optional divider and spacing. |
| `Container.MarshalJSON`, `Container.UnmarshalJSON`, `Container.Type` | `components.container`, `components.parse` | Optional accent color and spoiler flag. |
| `Label.MarshalJSON`, `Label.UnmarshalJSON`, `Label.Type` | `components.label`, `components.parse` | One input per modal label. |
| `FileUpload.MarshalJSON`, `FileUpload.Type` | `components.file_upload` | Set minimum and maximum file counts. |

## Check the index

Run `qq run -t native tools/check.qq -- parity` to fetch the pinned sources. For local copies, follow the [offline instructions](testing.md). The [QQ check](../tools/discordgo.qq) verifies the digest of the package's non-test Go files, checks each exported name appears exactly once here and verifies the QQ function names in the middle column, including re-exports. For a direct REST call with a literal HTTP method, the script checks that at least one route in the same row uses that method.

The check excludes unexported receivers, fields, variables, constants, generated handler types and Go interface declarations. The counts measure the inventory. They cannot establish runtime compatibility, account permissions, successful Discord requests or code coverage.
