"""Generate a self-contained, no-network demo. Only explicit assets are embedded."""

import base64
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"


def build():
    source = (WEB / "index.html").read_text(encoding="utf-8")
    js = (WEB / "ui.js").read_text(encoding="utf-8")
    css = (WEB / "style.css").read_text(encoding="utf-8")
    # Omit local session code, connection controls and the network transport.
    source = source[: source.index("<dialog")] + "\n</body></html>"
    js = js[: js.index("let key =")] + js[js.index("const now =") :]
    js = (
        js[: js.index("async function request(")]
        + "async function request(data){return local(data)}\n"
        + js[js.index("function message(") :]
    )
    js = (
        js[: js.index("function accessView(")]
        .replace("start();", "sync();")
        .replace('location.protocol === "file:"', "true")
    )
    if any(
        t in js
        for t in ("fetch(", "sessionStorage", "userToken", "/queue", "location.assign", "</script>")
    ):
        raise ValueError("Check standalone demo isolation.")
    licenses = [
        "AGPL-3.0-only · itreds contributors",
        (ROOT / "LICENSE").read_text(encoding="utf-8"),
    ]
    for font in ["manrope", "inter"]:
        path = "fonts/" + font + ".woff2"
        css = css.replace(
            path, "data:font/woff2;base64," + base64.b64encode((WEB / path).read_bytes()).decode()
        )
        licenses.append((WEB / "fonts" / (font + ".txt")).read_text(encoding="utf-8"))
    source = source.replace(
        '<link rel="stylesheet" href="style.css" />',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; font-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; connect-src 'none'">
    <meta name="referrer" content="no-referrer"><style>"""
        + css
        + """footer a{color:var(--blue)}.demo-link{display:inline-flex;align-items:center;padding:9px 16px;border:1px solid #489aff88;background:#1367fa20;border-radius:22px;font-size:14px;text-decoration:none;font-weight:600}</style>""",
    )
    source = source.replace('<script defer src="ui.js"></script>', "")
    source = (
        source[: source.index("<!-- local-only -->")] + source[source.index("<!-- end-local -->") :]
    )
    source = source.replace(
        '<span id="hint"></span>',
        '<span id="hint" hidden></span><a target="_blank" rel="noopener noreferrer" href="https://github.com/grosky/threads-autopilot">Get the MCP server ↗</a>',
    )
    source = source.replace(
        "Meta fetches this file at publish time. Use a public URL without\n              secrets.",
        "Example link only. This demo never fetches the file or publishes.",
    )
    js = js.replace(
        "Preview only · Changes disappear on reload", "Demo only · Nothing is saved or published"
    )
    source = re.sub(
        r"Meta fetches this file at publish time.*?secrets\.",
        "Example link only. No file is fetched.",
        source,
        flags=re.S,
    )
    return source.replace(
        "</body>",
        "<script>"
        + js
        + "</script><template>"
        + html.escape("\n".join(licenses))
        + "</template></body>",
    )


if __name__ == "__main__":
    with Path(sys.argv[1]).open("x", encoding="utf-8") as file:
        file.write(build())
