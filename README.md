<h1 align="center">Threads Scheduler by itreds</h1>

<p align="center">Write posts for Threads, pick a time and see your whole month at a glance.<br>
Schedule images, videos and reply chains from your computer with Docker or Python.</p>

<p align="center">
  <a href="https://grosky.github.io/threads-scheduler/"><strong>Try live demo</strong></a> &nbsp; · &nbsp;
  <a href="#run-the-scheduler">Run locally</a> &nbsp; · &nbsp;
  <a href="https://itreds.com/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=threads_scheduler_header"><strong>Try hosted itreds ↗</strong></a>
</p>

![A post moves from the editor into Thursday’s slot on the monthly calendar in a staged demo](docs/demo.gif)

**Want to schedule while your laptop is closed?** [Hosted itreds](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_hosted) runs the queue for you. The hosted interface is primarily in Russian.

## Try it in 30 seconds

Open the [interactive calendar](https://grosky.github.io/threads-scheduler/) or [download the offline demo](https://github.com/grosky/threads-scheduler/releases/download/v0.2.0-preview.1/Threads-Scheduler.html). Write a short post, select **Add reply**, then choose **Tomorrow 9 AM → Schedule**. Click the highlighted date to edit your thread. The demo uses sample data, resets on reload and never publishes.

## What you can do

- Plan a thread with an opening post and up to nine replies. Each part can contain up to 500 characters.
- Attach one image or video to the opening post using a public HTTPS link. Add alternative text.
- Switch between your own Threads profiles. Each profile has an independent calendar, drafts and delivery history.
- Send drafts from a [local MCP client, CLI or n8n](docs/automation.md). Review every draft before scheduling.

## Run the scheduler

[Download the project ZIP](https://github.com/grosky/threads-scheduler/archive/refs/heads/main.zip), extract it and open a terminal in the project folder. Use one of the following options.

### Docker Compose

With Docker Engine 28+ or current Docker Desktop, run this command.

```sh
docker compose up --build
```

Open the **private local link** printed in your terminal. Keep it secret. The dashboard starts in simulation mode at 127.0.0.1 on port 8765. The queue lives in the Compose volume. Keep the terminal open. Ctrl+C stops the process.

### Python 3.12+

```sh
python3 app.py --connect
```

On Windows use `py -3 app.py --connect`. No extra packages are needed for the dashboard. For a simulation without live connection controls use `python3 app.py`.

**[Connect your own Meta app →](docs/connect.md)** Select **Connect Threads** to verify a Threads user token. Optional OAuth requires local HTTPS and your own Meta app credentials. Review the account and pending queue before activating. The live queue is separate from the simulation. Reconnect after restarting.

> **Preview release.** The automated suite uses simulated Meta responses. Live publishing and OAuth still need a real-account check. Test on a dedicated profile before relying on scheduled delivery.

## Pick the setup that suits you

| | Local scheduler | [Hosted itreds ↗](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_compare) |
| --- | --- | --- |
| Getting started | Download and open the demo | Sign in and connect Threads |
| Live publishing | Supply your own Meta app and token | Connect through itreds |
| When your laptop sleeps | Delivery pauses | Hosted scheduling runs independently |
| Content planning | Calendar, drafts, media, reply chains | Managed publishing, content radar, AI and analytics |
| Cost | No software fee. You run it | Subscription options on the site |
| Interface | English | Primarily Russian |

The local app never copies your drafts or tokens to itreds. Hosted links are optional and include campaign labels. There is no automatic cloud sync.

## Bring your own ideas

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
