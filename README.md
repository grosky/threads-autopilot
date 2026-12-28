<h1 align="center">Threads Scheduler by itreds</h1>

<p align="center">Write posts for Threads, pick a time and see your whole month at a glance.<br>
Run it on your computer with Python. No extra packages or itreds account required.</p>

<p align="center">
  <a href="https://github.com/grosky/threads-scheduler/releases/download/v0.1.0-preview.1/Threads-Scheduler.html"><strong>Download offline demo</strong></a> &nbsp; · &nbsp;
  <a href="#run-the-scheduler">Run locally</a> &nbsp; · &nbsp;
  <a href="https://itreds.com/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=threads_scheduler_header"><strong>Try hosted itreds ↗</strong></a>
</p>

![A post moves from the editor into Thursday’s slot on the monthly calendar in a staged demo](docs/demo.gif)

**Want to schedule while your laptop is closed?** [Hosted itreds](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_hosted) runs the queue for you. The hosted interface is primarily in Russian.

## Try it in 30 seconds

Open the [single-file demo](https://github.com/grosky/threads-scheduler/releases/download/v0.1.0-preview.1/Threads-Scheduler.html) in your browser. Type a post, choose **Tomorrow 9 AM** and click **Schedule**. Select the highlighted date to edit the post or move it back to drafts. The demo uses sample data, resets on reload and never publishes.

## Run the scheduler

1. [Download the project ZIP](https://github.com/grosky/threads-scheduler/archive/refs/heads/main.zip) and extract it. You can also open `web/index.html` directly for the offline demo.
2. Open a terminal in the extracted folder. With Python 3.12 or newer, start a persistent local simulation.

```sh
python3 app.py
```

On Windows use `py -3 app.py`. The app opens a local browser tab. Leave the terminal running. Press Ctrl+C to stop it. Simulated posts never go to Meta.

**[Ready to publish? Connect your own Meta app →](docs/connect.md)** Live mode requires an explicit command, your own Threads user token and account confirmation. The live queue is separate from the demo. This is a preview release. Live delivery has been tested with simulated API responses only.

## Pick the setup that suits you

| | Local scheduler | [Hosted itreds ↗](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_compare) |
| --- | --- | --- |
| Getting started | Download and open the demo | Sign in and connect Threads |
| Live publishing | Supply your own Meta app and token | Connect through itreds |
| When your laptop sleeps | Delivery pauses | Hosted scheduling runs independently |
| Content planning | Calendar, drafts, scheduled text posts | Managed publishing, content radar, AI and analytics |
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

The worker checks the queue every three seconds, one post at a time. When a post is due it marks it as sending, creates a text container with the official Threads API, checks readiness, and requests publication. A missed window of more than ten minutes or an uncertain result sends the post to **Check delivery**. Check your actual profile before rescheduling. The app deliberately avoids automatic repeat publishing.

The first version handles single text posts up to 500 characters. It does not publish images, videos or connected replies. Token refresh is manual. Exact timing depends on the computer, network and Meta.

## For contributors

Run `python3 -m unittest discover -s tests -v` from the project folder. Tests use temporary databases and simulated Meta responses. No API credentials are required.

Read [Security](SECURITY.md) before using live mode and [Contributing](CONTRIBUTING.md) before opening a change. Independent project by [itreds](https://itreds.com/?utm_source=github&utm_medium=readme&utm_campaign=threads_scheduler_footer). No affiliation with or endorsement by Meta.

## License

The scheduler is available under the [GNU Affero General Public License, version 3](LICENSE) (AGPL-3.0-only). Copyright © itreds contributors. Distributed without warranty.

The itreds name and logo identify this project. A fork should make clear who maintains it. The bundled fonts are [Inter](web/fonts/inter.txt) and [Manrope](web/fonts/manrope.txt), each distributed under the SIL Open Font License.
