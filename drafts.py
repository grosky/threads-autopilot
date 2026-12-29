"""Local draft-only client. Use --mcp for a stdio server with the optional MCP SDK."""

import argparse
import getpass
import http.client
import json
import os
import re
import sys
from urllib.parse import urlsplit


def submit(origin, key, texts):
    url = urlsplit(origin)
    if (
        url.scheme not in ("http", "https")
        or url.username is not None
        or not url.hostname
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or (url.scheme == "http" and url.hostname != "127.0.0.1")
    ):
        raise ValueError("Use the local origin without any path or private session fragment.")
    if not re.fullmatch(r"draft_[A-Za-z0-9_-]{43}", key):
        raise ValueError("Generate a draft key from Accounts.")
    transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    conn = transport(url.hostname, url.port, timeout=10)
    try:
        conn.request(
            "POST",
            "/v1/drafts",
            json.dumps({"texts": texts}).encode(),
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 201:
            raise ValueError(
                f"Draft import failed (HTTP {response.status}). Check the key and text limits."
            )
        return int(json.loads(response.read(256))["created"])
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, help="Example http://127.0.0.1:8765")
    parser.add_argument("--mcp", action="store_true")
    args = parser.parse_args()
    key = os.environ.pop("ITREDS_DRAFT_KEY", "")
    if args.mcp:
        if not key:
            parser.error("Provide ITREDS_DRAFT_KEY using your client's secret manager.")
        from mcp.server.fastmcp import FastMCP

        server = FastMCP("Threads drafts")

        @server.tool()
        def save_drafts(texts: list[str]) -> str:
            """Save 1–50 text drafts of 1–500 characters each. A person reviews all drafts before scheduling."""
            count = submit(args.origin, key, texts)
            return f"Saved {count} drafts. Nothing scheduled."

        server.run(transport="stdio")
    else:
        if not key and sys.stdin.isatty():
            key = getpass.getpass("Draft key: ")
        if not key:
            parser.error("Provide ITREDS_DRAFT_KEY.")
        try:
            count = submit(args.origin, key, json.load(sys.stdin))
        except (ValueError, OSError, http.client.HTTPException):
            parser.error("Import failed. Check your local origin, draft key and JSON array.")
        print(f"Saved {count} drafts. Nothing scheduled.")


if __name__ == "__main__":
    main()
