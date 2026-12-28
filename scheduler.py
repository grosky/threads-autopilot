"""Single-account text scheduler. All clock values are UTC epoch seconds."""
import http.client
import json
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from urllib.parse import urlencode


class Invalid(ValueError):
    pass


class ProviderError(Exception):
    pass


def number(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,40}", value):
        raise ProviderError("Unexpected response from Meta.")
    return value


class Threads:
    def __init__(self, token):
        if not token or not token.isascii() or not token.isprintable():
            raise ProviderError("Provide a valid Threads user access token.")
        self._token = token

    def request(self, method, path, **params):
        conn = http.client.HTTPSConnection("graph.threads.net", timeout=15)
        try:
            headers = {"Authorization": "Bearer " + self._token}
            body = None
            if method == "POST":
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                body = urlencode(params).encode("ascii")
            conn.request(method, "/v1.0/" + path, body=body, headers=headers)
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

    def identity(self):
        profile = self.request("GET", "me?fields=id,username")
        name = profile.get("username")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._]{1,64}", name):
            raise ProviderError("Could not verify the Threads username.")
        return number(profile.get("id")), name

    def publish(self, text):
        container = number(self.request("POST", "me/threads", media_type="TEXT", text=text).get("id"))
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


class Queue:
    def __init__(self, path):
        self.path = path
        with self.db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, due INTEGER,
                state TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
                started INTEGER, remote TEXT, note TEXT)""")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def items(self):
        with self.db() as db:
            return [dict(row) for row in db.execute("SELECT * FROM posts ORDER BY id DESC")]

    def change(self, data, now):
        action = data.get("action")
        with self.db() as db:
            if action == "import":
                rows = data.get("texts")
                if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
                    raise Invalid("Import 1–50 plain text drafts.")
                for row in rows:
                    db.execute("INSERT INTO posts(text,state) VALUES(?,'draft')",
                               (validate(row, None, now),))
                return
            key, rev = data.get("id"), data.get("revision")
            if key is not None and any(type(x) is not int or not 0 < x < 2**63 for x in (key, rev)):
                raise Invalid("Invalid post revision.")
            if action == "save":
                due = data.get("due")
                text = validate(data.get("text"), due, now)
                state = "draft" if due is None else "scheduled"
                if key is None:
                    db.execute("INSERT INTO posts(text,due,state) VALUES(?,?,?)", (text, due, state))
                    return
                result = db.execute("""UPDATE posts SET text=?, due=?, state=?, revision=revision+1
                    WHERE id=? AND revision=? AND state IN ('draft','scheduled')""",
                    (text, due, state, key, rev))
            elif action == "delete":
                result = db.execute("DELETE FROM posts WHERE id=? AND revision=? AND state!='sending'",
                                    (key, rev))
            elif action == "recover":
                result = db.execute("""UPDATE posts SET state='draft', due=NULL, started=NULL,
                    note=NULL, revision=revision+1 WHERE id=? AND revision=? AND state='review'""",
                    (key, rev))
            else:
                raise Invalid("Unknown action.")
            if not result.rowcount:
                raise Invalid("The queue changed. Refresh before editing.")

    def tick(self, client, now):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""UPDATE posts SET state='review', revision=revision+1,
                note='Check your profile before retrying. Delivery could not be confirmed.'
                WHERE state='sending' AND started<?""", (now - 900,))
            db.execute("""UPDATE posts SET state='review', revision=revision+1,
                note='Missed by over 10 minutes. Choose a new time.'
                WHERE state='scheduled' AND due<?""", (now - 600,))
            row = db.execute("""SELECT * FROM posts WHERE state='scheduled' AND due<=?
                               ORDER BY due,id LIMIT 1""", (now,)).fetchone()
            if row is None:
                return
            db.execute("UPDATE posts SET state='sending', started=?, revision=revision+1 WHERE id=?",
                       (now, row["id"]))
        # Commit the claim before any network call. Never replay a publish automatically.
        remote, note = None, None
        try:
            if client is None:
                state = "simulated"
            else:
                remote = client.publish(row["text"])
                state = "published"
        except ProviderError as exc:
            state, note = "review", str(exc)
        except Exception:
            state, note = "review", "Unexpected error. Check Threads before retrying."
        with self.db() as db:
            db.execute("""UPDATE posts SET state=?,remote=?,note=?,revision=revision+1
                WHERE id=? AND state='sending' AND revision=?""",
                (state, remote, note, row["id"], row["revision"] + 1))
