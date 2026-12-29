"""One queue per profile. Threads publishing. All clock values are UTC epoch seconds."""

import http.client
import ipaddress
import json
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from urllib.parse import urlencode, urlsplit


class Invalid(ValueError):
    pass


class ProviderError(Exception):
    pass


def number(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,40}", value):
        raise ProviderError("Unexpected response from Meta.")
    return value


def graph(method, path, token=None, **params):
    conn = http.client.HTTPSConnection("graph.threads.com", timeout=15)
    try:
        headers = {"Authorization": "Bearer " + token} if token else {}
        body = None
        if method == "POST":
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(params).encode("ascii")
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status in (401, 403):
            raise ProviderError("Check your token and permissions.")
        if response.status != 200:
            raise ProviderError("Meta returned HTTP %d." % response.status)
        data = json.loads(response.read(65536))
        if not isinstance(data, dict) or "error" in data:
            raise ProviderError("Unexpected response from Meta.")
        return data
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        raise ProviderError("Could not verify the Meta response.") from None
    finally:
        conn.close()


class Threads:
    def __init__(self, token):
        if (
            not isinstance(token, str)
            or not token
            or len(token) > 4096
            or not token.isascii()
            or not token.isprintable()
        ):
            raise ProviderError("Provide a valid Threads user access token.")
        self._token = token

    def request(self, method, path, **params):
        return graph(method, "/v1.0/" + path, self._token, **params)

    def refresh(self):
        return graph("GET", "/refresh_access_token?grant_type=th_refresh_token", self._token)

    def identity(self):
        profile = self.request("GET", "me?fields=id,username")
        name = profile.get("username")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._]{1,64}", name):
            raise ProviderError("Could not verify the Threads username.")
        return number(profile.get("id")), name

    def publish(self, text, *, media=None, reply_to=None):
        params = dict(media_type="TEXT", text=text)
        if media:
            kind = media["kind"]
            params.update(media_type=kind, **{kind.lower() + "_url": media["url"]})
            if media["alt"]:
                params["alt_text"] = media["alt"]
        if reply_to:
            params["reply_to_id"] = number(reply_to)
        container = number(self.request("POST", "me/threads", **params).get("id"))
        for delay in (2, 3, 5, 10, 10, 15):
            time.sleep(delay)
            status = self.request("GET", container + "?fields=status").get("status")
            if status == "FINISHED":
                result = self.request("POST", "me/threads_publish", creation_id=container)
                return number(result.get("id"))
            if status != "IN_PROGRESS":
                break
        raise ProviderError("Container not ready. Check Threads before trying again.")


def validate(text, due, now):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 500 or len(text) > 2000:
        raise Invalid("Enter 1–500 characters.")
    if any(0xD800 <= ord(c) <= 0xDFFF or ord(c) < 32 and c not in "\r\n\t" for c in text):
        raise Invalid("Unsupported character.")
    if due is not None and (type(due) is not int or not now < due <= now + 366 * 86400):
        raise Invalid("Choose a future time within one year.")
    return text.strip()


def attachments(data):
    replies = data.get("replies", [])
    if not isinstance(replies, list) or len(replies) > 9:
        raise Invalid("A thread can have up to 9 replies.")
    replies = [validate(text, None, 0) for text in replies]
    media = data.get("media")
    if media is None:
        return None, replies
    if not isinstance(media, dict) or media.get("kind") not in ("IMAGE", "VIDEO"):
        raise Invalid("Choose image or video.")
    link = media.get("url")
    alt = media.get("alt", "")
    if not isinstance(alt, str) or len(alt) > 500:
        raise Invalid("Use up to 500 characters of alt text.")
    if alt:
        alt = validate(alt, None, 0)
    problem = Invalid("Use a public HTTPS media link without credentials or a fragment.")
    if (
        not isinstance(link, str)
        or len(link) > 2048
        or not re.fullmatch(r"[!-~]+", link)
        or "\\" in link
    ):
        raise problem
    try:
        url = urlsplit(link)
        host = url.hostname
        port = url.port
    except ValueError:
        raise problem from None
    if (
        url.scheme != "https"
        or not host
        or "." not in host
        or url.username is not None
        or port not in (443, None)
        or url.fragment
        or not re.fullmatch(r"[a-z0-9.-]+", host)
        or host.rstrip(".").endswith((".internal", ".localhost", ".local"))
    ):
        raise problem
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        if not re.search(r"\.[a-z]{2,}$", host):
            raise problem
    else:
        if not addr.is_global:
            raise problem
    # The scheduler never fetches user URLs. Meta retrieves the media.
    return {"url": link, "kind": media["kind"], "alt": alt}, replies


class Queue:
    def __init__(self, path):
        self.path = path
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, due INTEGER,
                state TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
                started INTEGER, remote TEXT, note TEXT)""")

            db.execute("BEGIN IMMEDIATE")
            cols = {r["name"] for r in db.execute("PRAGMA table_info(posts)")}
            for name in ("media", "replies", "delivered"):
                if name not in cols:
                    db.execute(f"ALTER TABLE posts ADD COLUMN {name} TEXT")
            for name, kind in [
                ("plan", "TEXT"),
                ("proposed", "INTEGER"),
                ("locked", "INTEGER DEFAULT 0"),
            ]:
                if name not in cols:
                    db.execute(f"ALTER TABLE posts ADD COLUMN {name} {kind}")
            db.execute(
                "CREATE TABLE IF NOT EXISTS agent_plans(name TEXT PRIMARY KEY,digest TEXT NOT NULL)"
            )
            db.execute("PRAGMA user_version=3")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def items(self):
        with self.db() as db:
            items = [dict(row) for row in db.execute("SELECT * FROM posts ORDER BY id DESC")]
        for item in items:
            item["media"] = json.loads(item["media"] or "null")
            for key in ("replies", "delivered"):
                item[key] = json.loads(item[key] or "[]")
        return items

    def change(self, data, now):
        action = data.get("action")
        with self.db() as db:
            if action == "import":
                rows = data.get("texts")
                if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
                    raise Invalid("Import 1–50 plain text drafts.")
                for row in rows:
                    db.execute(
                        "INSERT INTO posts(text,state) VALUES(?,'draft')",
                        (validate(row, None, now),),
                    )
                return
            key, rev = data.get("id"), data.get("revision")
            if key is not None and any(type(x) is not int or not 0 < x < 2**63 for x in (key, rev)):
                raise Invalid("Invalid post revision.")
            if action == "save":
                due = data.get("due")
                text = validate(data.get("text"), due, now)
                state = "draft" if due is None else "scheduled"
                media, replies = attachments(data)
                details = (json.dumps(media), json.dumps(replies))
                if key is None:
                    db.execute(
                        "INSERT INTO posts(text,due,state,media,replies) VALUES(?,?,?,?,?)",
                        (text, due, state, *details),
                    )
                    return
                result = db.execute(
                    """UPDATE posts SET text=?, due=?, state=?, media=?, replies=?, proposed=NULL, locked=2, revision=revision+1
                    WHERE id=? AND revision=? AND state IN ('draft','scheduled')""",
                    (text, due, state, *details, key, rev),
                )
            elif action == "delete":
                result = db.execute(
                    "DELETE FROM posts WHERE id=? AND revision=? AND state!='sending'", (key, rev)
                )
            elif action == "recover":
                result = db.execute(
                    """UPDATE posts SET state='draft', due=NULL, started=NULL,
                    note=NULL, locked=2, revision=revision+1 WHERE id=? AND revision=? AND state='review' AND remote IS NULL""",
                    (key, rev),
                )
            else:
                raise Invalid("Unknown action.")
            if not result.rowcount:
                raise Invalid("The queue changed. Refresh before editing.")

    def tick(self, client, now, stop=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """UPDATE posts SET state='review', revision=revision+1,
                note='Check your profile before retrying. Delivery could not be confirmed.'
                WHERE state='sending' AND started<?""",
                (now - 900,),
            )
            db.execute(
                """UPDATE posts SET state='review', revision=revision+1,
                note='Missed by over 10 minutes. Choose a new time.'
                WHERE state='scheduled' AND due<?""",
                (now - 600,),
            )
            row = db.execute(
                """SELECT * FROM posts WHERE state='scheduled' AND due<=?
                               ORDER BY due,id LIMIT 1""",
                (now,),
            ).fetchone()
            if row is None:
                return
            db.execute(
                "UPDATE posts SET state='sending', started=?, revision=revision+1 WHERE id=?",
                (now, row["id"]),
            )
        # Commit the claim before any network call. Never replay a publish automatically.
        remote, note = None, None
        try:
            if client is None:
                state = "simulated"
            else:
                media = json.loads(row["media"] or "null")
                replies = json.loads(row["replies"] or "[]")
                delivered = []
                for i, text in enumerate([row["text"], *replies]):
                    if stop is not None and stop.is_set():
                        raise ProviderError("Delivery paused. Check your profile before retrying.")
                    options = (
                        {"reply_to": delivered[-1]} if i else ({"media": media} if media else {})
                    )
                    post_id = number(client.publish(text, **options))
                    delivered.append(post_id)
                    remote = delivered[0]
                    # Commit each confirmed part. Never replay a known published root.
                    with self.db() as db:
                        result = db.execute(
                            """UPDATE posts SET remote=?,delivered=?,started=?
                            WHERE id=? AND state='sending' AND revision=?""",
                            (
                                remote,
                                json.dumps(delivered),
                                int(time.time()),
                                row["id"],
                                row["revision"] + 1,
                            ),
                        )
                        if result.rowcount != 1:
                            return
                state = "published"
        except ProviderError as exc:
            state, note = "review", str(exc)
        except Exception:
            state, note = "review", "Unexpected error. Check Threads before retrying."
        if remote and state == "review":
            note = f"{len(delivered)} confirmed. Check the thread on Threads before posting remaining replies."
        with self.db() as db:
            db.execute(
                """UPDATE posts SET state=?,remote=?,note=?,revision=revision+1
                WHERE id=? AND state='sending' AND revision=?""",
                (state, remote, note, row["id"], row["revision"] + 1),
            )
