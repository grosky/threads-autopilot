# Connect one Threads account

Only use an account and content you control. The local scheduler does not use itreds credentials or inherit its Meta permissions.

1. Open [Meta for Developers](https://developers.facebook.com/apps/) and create or select your own app with the Threads use case. Follow [Meta’s official collection](https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api) for current setup instructions.
2. If you are testing in development mode, add your own eligible account to the app and accept the invitation where required. For other users follow [Meta App Review](https://developers.facebook.com/docs/resp-plat-initiatives/app-review/introduction). This tool is intended for a single operator and their own account.
3. Generate a **Threads user access token** for that account. The scheduler needs `threads_basic` and `threads_content_publish`. Never enter your password, app secret or a token for another service. Use a long-lived token if available. Track its expiry and renew it with Meta before restarting the app.
4. In a private terminal, change into the extracted folder and replace `your_handle` below with the actual Threads handle without @.

```sh
python3 app.py --live your_handle
```

5. Paste the token at the hidden terminal prompt. The computer must be online. The app checks the username via Meta before asking you to type it again. **Confirming resumes existing due posts for that account.** An existing queue is stored by account ID, even after a username change. To start with an empty queue, add `--data ~/fresh-local-queue` and choose a new private directory outside the repository.
6. Verify the orange **Live publishing** indicator and the account name. Schedule one harmless test post several minutes ahead. Confirm the account, text, date, and local time. Verify it on Threads. This is a real public action subject to your profile settings. Removing local history does not remove a post on Threads.

## Operating the queue

- Leave the process running and the computer awake. Closing the browser alone does not stop the worker. Use Ctrl+C in the terminal. An in-flight request may still complete.
- The selected time uses the browser time zone and is stored as a UTC instant. Double-check dates around clock changes. The worker does not promise exact delivery.
- A post up to ten minutes late may publish immediately when the worker restarts. Older posts are held. If the process crashes mid-send, wait up to 15 minutes after the attempt for the review state. Check your profile before returning a post to drafts.
- If the account check fails, verify the token type, permissions, username and expiry. Restart with a fresh token if required. Do not send a token to a maintainer.
- Use `--no-browser` to open the private local link yourself. Never expose the port through a proxy, tunnel or public server.

API references for [creating text](https://www.postman.com/meta/threads/request/34203612-1087ee19-4109-400d-8089-db9ed0a3d8f1), [checking readiness](https://www.postman.com/meta/threads/request/34203612-72c20362-5b0c-4f14-b9cd-4315ff91cd85) and [publishing](https://www.postman.com/meta/threads/request/34203612-c940a17f-e719-4b5b-9d28-7390bc658fb7).

Prefer a managed setup? [Explore itreds](https://itreds.com/?utm_source=github&utm_medium=docs&utm_campaign=threads_scheduler_setup). Never share your local token with the hosted service.
