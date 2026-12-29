<h1 align="center">Threads Autopilot</h1>

<p align="center"><strong>Give your agent a brief. Schedule a week of Threads posts in one chat.</strong><br>
Claude, ChatGPT, Codex and other agents can schedule content and check delivery.<br>
The publishing queue keeps running after you close the chat.</p>

<p align="center">
  <a href="https://grosky.github.io/threads-autopilot/"><strong>Run the agent demo</strong></a> &nbsp; · &nbsp;
  <a href="docs/agents.md#local-setup">Self-host for free</a> &nbsp; · &nbsp;
  <a href="https://itreds.com/app/settings?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=threads_scheduler_header#mcp"><strong>Connect via itreds ↗</strong></a>
</p>

![Interactive demo of an agent preparing five posts, scheduling them on Threads, then simulating delivery](docs/demo.gif)

> “Turn this week's changelog into five short posts. Schedule one every weekday at 9 AM in New York. Move Friday’s post to noon and show me the final calendar.”

**[Try the simulation](https://grosky.github.io/threads-autopilot/)** → Run demo → Simulate delivery. This is a scripted example with sample content. No account, external model or public posting. [Download the offline demo](https://github.com/grosky/threads-autopilot/releases/download/v0.3.0-preview.2/Threads-Autopilot.html).

## Connect your agent

| I want to… | Start here |
| --- | --- |
| Use ChatGPT or Claude without running a server | [Hosted itreds MCP](docs/agents.md#chatgpt-and-claude-with-hosted-itreds) · paid plan, OAuth, managed queue |
| Run my own queue with Claude Desktop, Claude Code or Codex | [Local MCP setup](docs/agents.md#local-setup) · Python or Docker, your Meta app for live posting |
| Connect ChatGPT to my own worker | [Secure MCP Tunnel](docs/agents.md#chatgpt-with-a-local-worker) · requires eligible workspace access |
| Run a recurring workflow from scripts or n8n | [CLI and HTTP API](docs/agents.md#tool-and-api-reference) · [five-post example](examples/week.py) |

## From a brief to a publishing queue

1. **Plan.** Give your agent source notes, a time zone and a posting cadence. Use the [Threads planner skill](skills/threads-planner/SKILL.md) for a repeatable workflow. The local MCP server accepts up to 30 posts in one call. A stable plan ID prevents duplicate batches on retry.
2. **Choose control.** Start in **Review first** and approve a plan in the dashboard. Enable **Autopilot** for a trusted agent to schedule directly, including immediate delivery. Each key is scoped to one Threads profile.
3. **Publish.** The worker sends scheduled text, an image or video, and up to nine replies per thread. Keep the worker online. Closing the chat or the browser is fine.
4. **Follow up.** Ask the agent to read delivery IDs, move a scheduled post or cancel it. Optionally grant access to post metrics and use the results in your next brief.

The agent runs in your chosen client. The scheduler handles delivery. For a fresh plan every week, run the brief as a recurring task in your agent or workflow runner.

## Run Threads Autopilot

[Download the project ZIP](https://github.com/grosky/threads-autopilot/archive/refs/heads/main.zip), extract it and open a terminal in the project folder. Use one of the following options.

### Docker Compose

Upgrading an existing Docker installation? Keep your original folder name or pass the previous Compose project name with `docker compose -p <previous-project> up --build` to reuse your queue volume.

With Docker Engine 28+ or current Docker Desktop, run this command.

```sh
docker compose up --build
```

Open the **private local link** printed in your terminal. Keep it secret. The dashboard starts in simulation mode at 127.0.0.1 on port 8765. The queue lives in the Compose volume. Keep the terminal open. Ctrl+C stops the process.

### Python 3.12+

```sh
python3 app.py --connect --port 8765
```

On Windows use `py -3 app.py --connect`. No extra packages are needed for the dashboard. For a simulation without live connection controls use `python3 app.py`.

**[Connect your own Meta app →](docs/connect.md)** Select **Connect Threads** to verify a Threads user token. Optional OAuth requires local HTTPS and your own Meta app credentials. Review the account and pending queue before activating. The live queue is separate from the simulation. Reconnect after restarting.

> **Preview release.** The automated suite uses simulated Meta responses. Live publishing and OAuth still need a real-account check. Test on a dedicated profile before relying on scheduled delivery.

## Pick the setup that suits you

| | Local scheduler | [Hosted itreds ↗](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_compare) |
| --- | --- | --- |
| Getting started | Run the worker and link an agent | Sign in and connect Threads |
| Live publishing | Supply your own Meta app and token | Connect through itreds |
| When your laptop sleeps | Delivery pauses | Hosted scheduling runs independently |
| Content planning | MCP batch plans, approvals, media, reply chains | Managed publishing, content radar, AI and analytics |
| Cost | No software fee. You run it | Subscription options on the site |
| Interface | English | Primarily Russian |

The local app never copies your drafts or tokens to itreds. Hosted links are optional and include campaign labels. There is no automatic cloud sync.

## Optional draft imports

- [Notes → draft queue](docs/workflows.md#1--plan-a-week-from-notes)
- [Google Sheets or Excel → CSV → drafts](docs/workflows.md#2--google-sheets-or-excel)
- [ChatGPT or Claude → five editable posts](docs/workflows.md#3--chatgpt-or-claude)
- [n8n → a file you can review](docs/workflows.md#4--n8n)
- [Release notes → three updates](docs/workflows.md#5--turn-a-release-note-into-three-posts)

These are file-based recipes. Imports only create drafts. Try [examples/drafts.json](examples/drafts.json). Review each post and select a time before it can publish.

## What happens at publish time?

The worker checks the queue every three seconds, one post at a time. When a post is due it marks it as sending, creates a media container with the official Threads API, checks readiness, and requests publication. A missed window of more than ten minutes or an uncertain result sends the post to **Check delivery**. Check your actual profile before rescheduling. The app deliberately avoids automatic repeat publishing.

For a thread, the worker stores each confirmed post ID before attempting the next reply. A failed chain may already have public posts. Check the last confirmed part before writing any remaining replies. Exact timing depends on the computer, network and Meta. Media must remain accessible to Meta when the post goes out.

## For contributors

Run `python3 -m unittest discover -s tests -v` from the project folder. Tests use temporary databases and simulated Meta responses. No API credentials are required. Build the standalone demo with `python3 build_demo.py preview.html` using a fresh output filename.

Read [Security](SECURITY.md) before using live mode and [Contributing](CONTRIBUTING.md) before opening a change. Independent project by [itreds](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_footer). No affiliation with or endorsement by Meta.

## License

The scheduler is available under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0-only). Copyright © itreds contributors. Distributed without warranty.

The itreds name and logo identify this project. A fork should make clear who maintains it. The bundled fonts are [Inter](web/fonts/inter.txt) and [Manrope](web/fonts/manrope.txt), each distributed under the SIL Open Font License.
