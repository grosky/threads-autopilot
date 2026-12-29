# Connect your own Threads app

The GitHub edition is for one trusted operator. It uses **your own** Meta developer app and Threads profiles. It has no access to the hosted itreds app or its permissions. Prefer a managed connection? [Explore hosted itreds](https://itreds.com/?utm_source=github&utm_medium=docs&utm_campaign=threads_scheduler_setup).

**Preview status** — API responses in the automated tests are simulated. Verify delivery on a dedicated test profile before relying on this release. Never paste credentials into the public demo, a chat or a GitHub issue.

## Set up Meta

1. Open [Meta for Developers](https://developers.facebook.com/apps/) and create or select your own app with the Threads API use case.
2. Follow [Meta’s Threads instructions](https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api) to add your test profile and accept the invitation if required. The scheduler requests `threads_basic` and `threads_content_publish`. Check current requirements for your app, intended users and reply permissions. Meta can require app review.
3. Choose one connection method below. Use only profiles you control. The local scheduler does not provision apps or grant permissions.

## Option A · Connect with a user token

Get a Threads **user** token for your profile from your Meta developer dashboard. Use a long-lived token if available. Start the dashboard with `docker compose up --build` or `python3 app.py --connect`. Open the private link printed in your terminal, using a trusted local browser on the same machine.

Select **Connect Threads**, paste your token into the password field and select **Verify**. The local server asks Meta for the account identity. Check the returned username and queue count. **Connect & resume** activates real publishing and outstanding due posts may go out immediately. You can close the dialog before activating. Token expiry is managed manually for this method.

Use the account button at the bottom of the sidebar to add another profile, switch views, or disconnect. Switching views does not pause other accounts. Each profile has its own queue. Simulation data does not move to a live profile.

Prefer a terminal prompt for a single account? Run `python3 app.py --live your_handle`. Paste the user token at the hidden prompt and confirm your handle. This mode also accepts `THREADS_ACCESS_TOKEN` from your process environment. Never pass the token as a command argument. The account manager, agent API and draft API require the separate `--connect` mode.

## Option B · Sign in through Threads with OAuth

Use Python directly. Follow [Meta’s local HTTPS example](https://github.com/fbsamples/threads_api) to map a private development hostname to loopback and create a trusted local certificate for it. No public tunnel is needed. The default Docker configuration is for option A.

1. For example, map `threads-sample.meta` to `127.0.0.1` on your computer. Register the exact redirect `https://threads-sample.meta:8765/callback` in your app’s Threads settings.
2. Set `THREADS_APP_ID` and `THREADS_APP_SECRET` from your own app in the launching process with a secret manager. Set `THREADS_TLS_CERT` and `THREADS_TLS_KEY` to the certificate and key file paths outside this repository. Do not disable certificate validation.
3. Run `python3 app.py --connect --oauth-host threads-sample.meta --port 8765`. Open the private HTTPS link. Use **Connect Threads → Continue with Threads** in the same tab. Sign in, review permissions and return to the dashboard. Verify the profile before activating.
4. The dashboard exchanges the code on the server and requests a long-lived token. It attempts renewal during the final seven days, once a day while running. An expired connection pauses. Reconnect after a restart or if renewal fails. This preview keeps credentials in process memory.

## Verify the first post

- Use a separate data directory for your first test, for example `python3 app.py --connect --data ~/threads-test`. Stop older scheduler versions first. Back up your private data directory before upgrading. Do not open a new queue with an older release.
- Check **Live publishing**, the handle and the clock. Schedule a harmless text for several minutes ahead, review the final confirmation, then check the actual Threads profile and the ID under History. This can publish publicly. Removing a local entry does not delete the post from Threads.
- Test one image and one video separately. Each opener accepts one **public HTTPS URL** that Meta can still fetch at publication. The local app does not fetch files, validate their format or host uploads. Avoid signed links and secrets. Keep content accessible throughout processing.
- Test a short chain. The scheduler publishes each reply only after receiving the previous ID. If delivery becomes uncertain, check the last visible post before composing the remaining replies. Confirmed parts are recorded and the app blocks sending the entire partially published thread again.

## Operating the queue

Keep the computer awake, online and the process running. Closing the browser alone does not stop it. Disconnecting pauses a queue. Ctrl+C stops the process. A request already in progress may still finish. Reconnect live profiles after restarting. The selected local time is stored as a UTC instant. Double-check dates around clock changes.

A post up to ten minutes late can publish on resume. Older posts are held. If interrupted mid-send, wait up to 15 minutes after the last recorded progress for review. Avoid multiple workers for the same queue. Never expose the dashboard publicly.
