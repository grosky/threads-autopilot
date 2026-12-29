# Automate Threads from your chat

Your agent writes the posts. A separate worker runs the queue after the chat closes. You can connect the hosted service or run the worker yourself. They have separate accounts, permissions, tool names and queues.

## ChatGPT and Claude with hosted itreds

1. [Connect Threads in itreds and open MCP settings](https://itreds.com/app/settings?utm_source=github&utm_medium=guide&utm_campaign=threads_scheduler_chat#mcp). This path needs a paid itreds plan and access to custom connectors with write actions. The hosted dashboard is primarily in Russian.
2. In [ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) add a custom MCP server. In [Claude](https://claude.ai/settings/connectors) add a custom connector. Use the URL below and OAuth. Workspace owners may need to enable access.
3. Choose the correct workspace. Grant draft and publishing access only when needed. Never send credentials in chat. Your client can ask for confirmation of individual actions.

```text
https://api.itreds.com/mcp
```

Try this with a short brief or a release note attached.

> Turn these notes into five distinct Threads posts. Use only facts in the notes. Check my calendar for next week. Show the destination account, full copy and five open weekday slots at 9 AM in Europe/Berlin. Wait for my approval. Then create the drafts, schedule them and read back the calendar. Show which items were actually scheduled. If interrupted, check the calendar before trying again.

Hosted tools include `create_draft`, `schedule_post`, `unschedule_post`, `publish_post` and `list_calendar`. Hosted scheduling is per post. An immediate publication requires a separate confirmation. The local batch tools below belong to the open source server.

## Local setup

Start in **simulation**, without Meta credentials. Python 3.12+ on macOS or Linux, from the repository root in terminal one:

```sh
python3 app.py --connect --port 8765
```

Use the private link printed there. In **MCP & agents → Local MCP**, check the profile. For a test with no manual scheduling, turn on **Autopilot** on the simulation profile. Click **Create agent key** and copy it. Keep the process running.

In a second terminal in the same folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-mcp.txt
.venv/bin/python agent.py link studio
.venv/bin/python agent.py --connection studio profile
```

Paste the agent key only at the hidden prompt. Check for `"live": false`. To test the pipeline without a model, run:

```sh
python3 examples/week.py | .venv/bin/python agent.py --connection studio plan small-spaces
.venv/bin/python agent.py --connection studio list --plan small-spaces
```

The example targets next Monday to Friday at 14:00 UTC. In Review first, open **Agent plans → small-spaces**, read the posts and approve the proposed times together. In Autopilot, they already appear in the queue. An unchanged retry for the same dates reuses the plan. Use another slug for a different week.

**For real delivery**, [connect your own Meta app](connect.md), check the live handle, issue a separate key on that profile and link it under a different name. The model never needs the Meta token. Start with one approved test on a dedicated account. Keep the machine awake and the scheduler running. Live profiles must reconnect after restart. Revoking a key prevents new requests. Remove unwanted scheduled items separately.

### Claude Desktop, Claude Code and Codex

Use absolute paths to the virtual environment and agent.py. The optional [planner skill](../skills/threads-planner/SKILL.md) includes editorial, scheduling and follow-up instructions. For Claude Desktop merge this server into your MCP config and restart the client.

```json
{
  "mcpServers": {
    "threads": {
      "command": "/absolute/path/threads-scheduler/.venv/bin/python",
      "args": ["/absolute/path/threads-scheduler/agent.py", "--connection", "studio", "mcp"]
    }
  }
}
```

From the project directory, pick the command for your client:

```sh
claude mcp add --transport stdio threads -- "$PWD/.venv/bin/python" "$PWD/agent.py" --connection studio mcp
codex mcp add threads -- "$PWD/.venv/bin/python" "$PWD/agent.py" --connection studio mcp
```

Try this in simulation:

> Check get_profile. Stop if live is true or mode is not auto. Plan three posts about building a desk, using plan ID desk-test. Schedule the first for now and the others 5 and 10 minutes later. Check list_posts. Move the third back one hour and show the final schedule.

Close the chat. The first entry should appear as **Simulated** in History after about 15 seconds. The scheduler does not generate more content by itself. Use a recurring job in your agent or workflow runner for new batches.

### ChatGPT with a local worker

If your workspace supports [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels), connect only the stdio agent command. Keep the dashboard and HTTP API private. An authorized tunnel user can exercise the key's permissions. Restrict access to yourself, use a dedicated review connection and test in simulation first.

Follow OpenAI's guide to create a tunnel associated with your ChatGPT workspace, install tunnel-client and set its control plane credential securely. Set TUNNEL_ID to that tunnel's ID. Use a project path without spaces and run under the same OS user who linked the key.

```sh
tunnel-client init --sample sample_mcp_stdio_local --profile threads-local \
  --tunnel-id "$TUNNEL_ID" \
  --mcp-command "$PWD/.venv/bin/python $PWD/agent.py --connection studio mcp"
tunnel-client doctor --profile threads-local --explain
tunnel-client run --profile threads-local
```

Choose that tunnel when adding a custom MCP server. Verify the tools and account before granting write access. Availability and permissions vary. The tunnel setup needs separate verification in your workspace.

### Keys and permissions

- One agent key per profile, valid up to seven days. Replacing it, disconnecting, revoking or restarting invalidates it. A new key inherits access to that profile's agent plans. A person editing an item in the dashboard makes it private. Approval locks it against agent changes.
- `link` explicitly saves the agent key and origin in a plaintext, owner-only file at `~/.config/itreds-scheduler/studio.json`. Use encrypted storage. Run `python3 agent.py unlink studio` to remove the file and revoke the key in the dashboard. Relink after rotating and restart your MCP client.
- For Windows or ephemeral use, omit `--connection studio` and supply `ITREDS_AGENT_KEY` through your client's secret manager. The default origin is `http://127.0.0.1:8765`. For another port pass `--origin` before the command when linking or using environment keys. Saved connections always use their saved origin.
- Read [security guidance](../SECURITY.md). For write-only imports without reading or scheduling, use [draft keys](automation.md).

## Tool and API reference

| MCP tool | CLI command / HTTP action | What happens |
| --- | --- | --- |
| get_profile | profile | Returns target, live flag, mode, UTC time and expiry. |
| plan_posts | plan | Atomically create 1–30 posts under one stable plan ID. |
| list_posts | list | Read agent items and publication IDs. Pass plan or after, following next_after. |
| update_post | update | Full replacement by ID and revision. Preserve at, replies and media if wanted. |
| cancel_post | cancel | Cancel an editable scheduled item or draft. Published content is untouched. |
| get_insights | insights | Read available views, likes, replies, reposts and quotes for a published opener. Requires explicit opt-in and a manual token with threads_manage_insights. |

For local scripts and n8n on the same host, POST JSON to `http://127.0.0.1:8765/v1/agent` with `Content-Type: application/json` and a credential-managed `Authorization: Bearer <agent key>` header. The API rejects browser Origin headers. A container's loopback is separate. Never expose the dashboard to reach it.

```json
{"action":"plan","plan":"demo-001","posts":[{"text":"First idea","replies":["A concrete example."]}]}
```

Omit at for a draft. Use an ISO 8601 timestamp with UTC offset for a future slot within a year, at least one minute from other reservations. In auto mode only, `"at":"now"` queues delivery after 15 seconds. Optional media accepts kind IMAGE or VIDEO, public HTTPS url and alt. Limit each part to 500 characters, nine replies per opener and each request to 128 KiB.

A weekly automation can read approved notes, use the agent to generate posts, call plan once with a stable project and week ID, and check list before retrying. Update needs id, revision and post. Cancel needs id and revision. Insights needs id. Only published_ids confirm actual delivery. Investigate review items manually to avoid duplicate posts.
