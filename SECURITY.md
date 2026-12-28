# Security and privacy

This preview is for one trusted operator on a personal device. Use a current, patched Python release (3.12+) and browser. Do not run as an administrator or use a shared machine.

- The offline preview runs in browser memory. The Python server listens only on 127.0.0.1. It checks the Host, Origin and a fresh random session value on queue requests. The private URL grants control of the local queue. Keep it out of screenshots, recordings, issue reports and shared terminals.
- The live token enters via a hidden terminal prompt or an existing THREADS_ACCESS_TOKEN environment variable supplied by your own secret manager. Prefer the prompt. The publisher uses HTTPS to graph.threads.net and does not follow redirects. It does not store the token in SQLite, URLs or browser storage.
- Local drafts, times, status and published IDs are stored **unencrypted** in ~/.local/share/itreds-scheduler unless you select another private directory. Protect your OS account, disk and backups. Removing a post is not secure erasure. Stop the worker before deleting or moving its files.
- No analytics scripts, external fonts or automatic calls to itreds. Hosted links carry campaign names only. Standard website and network metadata apply if you visit them.
- Other software running as you, browser extensions, compromised devices and public exposure of the local server are outside the protection of this tool. No guaranteed exactly-once delivery. Never automatically resubmit uncertain posts.

If a token leaks, stop the worker and revoke access through Meta before generating a replacement. For a leaked local session URL, stop the worker and restart. For security reports, use GitHub private vulnerability reporting if available or email hello@itreds.com with a minimal description. Never include a real token, local session URL, database, private post or credentials.
