# Contributing

Start with the offline demo. Use synthetic posts, sample handles and simulated responses. Before opening a pull request, run the tests described in the README and check that your change still works without a token.

Keep the local planner independent of hosted accounts. Imports must remain drafts. Document any change to outbound traffic, storage, permissions or publication semantics. Include a test for failure and recovery when changing delivery. Please do not submit real account exports, private logs, session URLs, generated databases or tokens. See [SECURITY.md](SECURITY.md) for private reporting.
