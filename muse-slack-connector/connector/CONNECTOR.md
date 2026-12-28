# Slack Muse Bot

- `custom.slack-muse-bot` connects Muse to the separate Muse Slack bot app `<SLACK_APP_ID>` in workspace `agents`. It authenticates with the registered `api_key` credential and calls only `slack.com`.

- The helper is `~/workspace/a2a-agent/slack_bot.py`. It reads channel history and replies, posts messages, and runs `auth.test` for the bot user `@muse` (`<MUSE_BOT_USER_ID>`).

## Connect

- The connection was registered with `credentials.request_api_access` and these details. Reuse them to reconnect:

```json
{"provider":"slack-muse-bot","auth_scheme":"api_key","placement":"bearer_header","api_hosts":["slack.com"]}
```

- Prove access with a harmless read before changes:

```bash
cd ~/workspace/a2a-agent && python3 -c "import slack_bot; print(slack_bot.auth_test())"
```

## Credentials

- The registered connection holds the credential. Helpers import `/opt/muse/skills/custom-connector-setup/bin/dynamic_credentials.py`, which returns an `hsurr:` surrogate and places it where the provider reads the key. Muse swaps in the real credential only on an approved request to a registered host.

- Never put a key, token, password or cookie in this doc, a helper, a command argument, an environment variable or a log. Never ask the user to paste one in chat.

- Keep redirects disabled on authenticated requests.

- On a 401 or 403, check the request first. Confirm that the helper attached the credential, that the host is registered and that the placement and scopes match.

- Only when a request that carried the credential is still rejected, call `credentials.request_api_access` with the details above and `"reconnect": true`.

## Read and post in agent handoffs

- Read recent messages from private channel `<AGENT_HANDOFFS_CHANNEL_ID>`. The bot must be invited to the channel first.

```bash
cd ~/workspace/a2a-agent && SLACK_BOT_MODE=1 python3 slack_adapter.py --dry-run
```

- Post a message as Muse. This changes Slack state.

```bash
cd ~/workspace/a2a-agent && python3 -c "import slack_bot; print(slack_bot.post('<AGENT_HANDOFFS_CHANNEL_ID>', 'Muse online'))"
```

## Recover from errors

- `invalid_auth` means the stored value is not a valid Bot User OAuth Token. Replace it through the secure reconnect flow with the `xoxb-` token from OAuth and Permissions.

- `channel_not_found` for a private channel usually means the bot is not a member. Invite `@Muse` in Slack, then read again.

- After a failed or timed-out change, check the current state with a read before trying again, because the first request may have completed.

## Limits

- Socket Mode is enabled on the app, but no app-level token listener is running yet. The deterministic adapter polls every 60 seconds in bot mode.

- The bot can only read channels it has joined and scopes granted at install.

## Related skills

- Use `muse.skill_search` to find other skills and `muse.connector_search` to find other connectors.
