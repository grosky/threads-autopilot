# Send drafts from a local tool

Open the Python dashboard with `python3 app.py --connect --port 8765` or use Docker Compose. Start in simulation. Click the account control at the bottom of the sidebar, then **Draft imports · MCP & CLI → Create key**. Copy the key once. Keep it private. The origin displayed here is the base URL without your private session fragment.

Each key is scoped to the current profile, can create up to 100 text drafts and expires in one hour. Replacing or revoking a key, disconnecting, or stopping the app invalidates it. Keys cannot read the queue, publish, schedule, edit or delete posts. A repeat import creates a second copy.

## CLI

Set `ITREDS_DRAFT_KEY` in the local process using your secret manager. From the project folder run this command.

```sh
python3 drafts.py --origin http://127.0.0.1:8765 < examples/drafts.json
```

Open Drafts, review each message, then edit or schedule it. The CLI uses the standard library. Match the displayed origin if you chose a different port or enabled HTTPS.

## Local HTTP API and n8n

Use an HTTP Request node in a trusted **local** workflow on the same host. Set the method to POST, the URL to `http://127.0.0.1:8765/v1/drafts`, the content type to `application/json` and bearer authentication to your draft key using a credential store. Send only this JSON shape.

```json
{"texts":["How much daylight does a home office need?","What changed after I moved my desk."]}
```

The endpoint accepts 1–50 nonempty texts per request, up to 500 characters each, within 128 KiB total. A successful response is HTTP 201 with a created count. Browser-origin requests are rejected. A separate container has its own loopback address. For remote n8n use the [file workflow](workflows.md#4--n8n) instead of exposing your port.

## MCP over stdio

The optional adapter uses the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk). Install it in a dedicated environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-mcp.txt
```

Configure a local stdio client that can supply `ITREDS_DRAFT_KEY` privately to the subprocess. Use your own absolute paths. On Windows the interpreter is under `.venv/Scripts/python.exe`.

```json
{
  "mcpServers": {
    "threads-drafts": {
      "command": "/absolute/path/threads-autopilot/.venv/bin/python",
      "args": ["/absolute/path/threads-autopilot/drafts.py", "--origin", "http://127.0.0.1:8765", "--mcp"]
    }
  }
}
```

Ask the client to call `save_drafts` with two short ideas. That is the only tool this adapter offers. Inspect the result in Drafts. Your AI client may process draft text under its own privacy policy. Do not provide a Meta token, app secret or private scheduler link to the client.
