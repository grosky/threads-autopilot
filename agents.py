"""Profile-scoped agent access. No agent operation can authorize itself."""

import hashlib
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from scheduler import Invalid, attachments, number, validate


@dataclass
class Access:
    mode: str
    insights: bool
    key: str = field(default_factory=lambda: "agent_" + secrets.token_urlsafe(32), repr=False)
    expires: int = field(default_factory=lambda: int(time.time()) + 7 * 86400)

    def summary(self):
        return dict(mode=self.mode, insights=self.insights, expires=self.expires)


def issue(hub, p, data):
    with hub.lock:
        if p.key not in hub.profiles:
            raise Invalid("Reconnect this profile.")
        if data.get("action") == "revoke-agent":
            hub.agents.pop(p.key, None)
            return {"revoked": True}
        mode = data.get("mode")
        if mode not in ("review", "auto") or data.get("confirm") != p.handle:
            raise Invalid("Confirm the target account and agent mode.")
        if mode == "auto" and p.client and data.get("allow_publish") is not True:
            raise Invalid("Explicitly allow live scheduling first.")
        access = Access(mode, data.get("insights") is True)
        hub.agents[p.key] = access
        return dict(key=access.key, **access.summary())


def describe(hub, profile):
    with hub.lock:
        a = hub.agents.get(profile.key)
        return a.summary() if a and a.expires > time.time() else None


def iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp else None


def parse_time(value, now, auto):
    if value is None:
        return None
    if value == "now" and auto:
        return now + 15
    if not isinstance(value, str):
        raise Invalid("Use ISO 8601 with a time zone.")
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            raise ValueError
        stamp = int(dt.timestamp())
    except (ValueError, OverflowError, OSError):
        raise Invalid(
            "Use a timestamp with UTC offset. Immediate posting needs Autopilot."
        ) from None
    if not now < stamp <= now + 366 * 86400:
        raise Invalid("Choose a future time within one year.")
    return stamp


def serialize(row, auto):
    return dict(
        id=row["id"],
        revision=row["revision"],
        plan=row["plan"],
        state=row["state"],
        text=row["text"],
        media=json.loads(row["media"] or "null"),
        replies=json.loads(row["replies"] or "[]"),
        proposed_at=iso(row["proposed"]),
        scheduled_at=iso(row["due"]),
        editable=not row["locked"]
        and (row["state"] == "draft" or (auto and row["state"] == "scheduled")),
        published_ids=json.loads(row["delivered"] or "[]"),
        note=row["note"],
    )


def one(db, post_id):
    if type(post_id) is not int or not 0 < post_id < 2**63:
        raise Invalid("Use a valid local post ID.")
    row = db.execute(
        "SELECT * FROM posts WHERE id=? AND plan IS NOT NULL AND locked!=2", (post_id,)
    ).fetchone()
    if not row:
        raise Invalid("This post is not available to the agent.")
    return row


def prepared(item, now, auto):
    if not isinstance(item, dict) or set(item) - {"text", "media", "replies", "at"}:
        raise Invalid("Use text and optional at, replies and media.")
    text = validate(item.get("text"), None, now)
    media, replies = attachments(item)
    stamp = parse_time(item.get("at"), now, auto)
    due = stamp if auto else None
    return (
        text,
        json.dumps(media),
        json.dumps(replies),
        due,
        None if auto else stamp,
        "scheduled" if due else "draft",
    )


def free_slot(db, stamp, exclude=-1):
    if (
        stamp
        and db.execute(
            """SELECT 1 FROM posts WHERE id!=? AND
            ((state IN ('scheduled','sending') AND abs(due-?)<60) OR
             (state='draft' AND abs(proposed-?)<60))""",
            (exclude, stamp, stamp),
        ).fetchone()
    ):
        raise Invalid("Another entry is within one minute of that time. Choose a different slot.")


def plan(db, data, now, auto):
    label = data.get("plan")
    posts = data.get("posts")
    if not isinstance(label, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}", label):
        raise Invalid("Supply a stable plan ID using letters, digits, dots, underscores or dashes.")
    if not isinstance(posts, list) or not 1 <= len(posts) <= 30:
        raise Invalid("Submit between 1 and 30 posts.")
    digest = hashlib.sha256(json.dumps(posts, sort_keys=True).encode()).hexdigest()
    prior = db.execute("SELECT digest FROM agent_plans WHERE name=?", (label,)).fetchone()
    if prior and prior[0] != digest:
        raise Invalid("This plan ID already exists with different content. List or edit it.")
    if not prior:
        db.execute("INSERT INTO agent_plans VALUES(?,?)", (label, digest))
        for item in posts:
            fields = prepared(item, now, auto)
            free_slot(db, fields[3] or fields[4])
            db.execute(
                """INSERT INTO posts(text,media,replies,due,proposed,state,plan)
                          VALUES(?,?,?,?,?,?,?)""",
                (*fields, label),
            )
    rows = db.execute("SELECT * FROM posts WHERE plan=? AND locked!=2 ORDER BY id", (label,))
    return dict(reused=bool(prior), posts=[serialize(row, auto) for row in rows])


def operate(p, access, data, now):
    action = data.get("action")
    auto = access.mode == "auto"
    if action == "profile":
        return dict(
            handle=p.handle,
            live=p.client is not None,
            now=iso(now),
            key_expiry=iso(access.expires),
            mode=access.mode,
            insights=access.insights,
            warning=p.warning,
        )
    with p.queue.db() as db:
        if action == "list":
            label = data.get("plan")
            cursor = data.get("after", 0)
            if type(cursor) is not int or not 0 <= cursor < 2**63:
                raise Invalid("Invalid cursor.")
            rows = list(
                db.execute(
                    """SELECT * FROM posts WHERE plan IS NOT NULL AND locked!=2 AND
                        (? IS NULL OR plan=?) AND id>? ORDER BY id LIMIT 31""",
                    (label, label, cursor),
                )
            )
            return dict(
                posts=[serialize(r, auto) for r in rows[:30]],
                next_after=rows[29]["id"] if len(rows) > 30 else None,
            )
        db.execute("BEGIN IMMEDIATE")
        if action == "plan":
            return plan(db, data, now, auto)
        row = one(db, data.get("id"))
        if action == "insights":
            if not access.insights or not row["remote"] or not p.client:
                raise Invalid(
                    "Requires a live published opener, insights access and Meta permission."
                )
            return {"remote": number(row["remote"])}
        if action not in ("update", "cancel"):
            raise Invalid("Unknown agent command.")
        if (
            row["locked"]
            or row["state"] not in ("draft", "scheduled")
            or (row["state"] == "scheduled" and not auto)
        ):
            raise Invalid("This post is locked. Only the operator can change it.")
        if type(data.get("revision")) is not int or row["revision"] != data["revision"]:
            raise Invalid("Stale revision. List the plan again.")
        if action == "cancel":
            db.execute(
                """UPDATE posts SET state='cancelled',due=NULL,proposed=NULL,revision=revision+1
                       WHERE id=?""",
                (row["id"],),
            )
        else:
            fields = prepared(data.get("post"), now, auto)
            free_slot(db, fields[3] or fields[4], row["id"])
            db.execute(
                """UPDATE posts SET text=?,media=?,replies=?,due=?,proposed=?,state=?,revision=revision+1
                        WHERE id=?""",
                (*fields, row["id"]),
            )
        return serialize(one(db, row["id"]), auto)


def run(hub, auth, data):
    if not isinstance(data, dict):
        raise Invalid("Expected an object.")
    with hub.lock:
        now = int(time.time())
        for slot, access in hub.agents.items():
            if (
                secrets.compare_digest(auth.encode(), ("Bearer " + access.key).encode())
                and access.expires > now
            ):
                profile = hub.profiles[slot]
                result = operate(profile, access, data, now)
                break
        else:
            return None
    if data["action"] != "insights":
        return result
    metrics = ("views", "likes", "replies", "reposts", "quotes")
    raw = profile.client.request("GET", result["remote"] + "/insights?metric=" + ",".join(metrics))
    totals = {}
    for entry in raw.get("data", []):
        values = entry.get("values") or [{}]
        value = values[0].get("value")
        if entry.get("name") in metrics and type(value) in (int, float):
            totals[entry["name"]] = value
    return dict(post_id=data["id"], metrics=totals, as_of=iso(int(time.time())))


def approve(db, refs, now):
    if not isinstance(refs, list) or not 1 <= len(refs) <= 30:
        raise Invalid("Select up to 30 proposals.")
    db.execute("BEGIN IMMEDIATE")
    for ref in refs:
        if not isinstance(ref, dict):
            raise Invalid("Invalid approval.")
        row = one(db, ref.get("id"))
        stamp = row["proposed"]
        if (
            row["state"] != "draft"
            or row["revision"] != ref.get("revision")
            or not stamp
            or stamp <= now
        ):
            raise Invalid("A post changed or its time passed. Review the plan again.")
        free_slot(db, stamp, row["id"])
        db.execute(
            """UPDATE posts SET due=proposed,proposed=NULL,state='scheduled',locked=1,
                      revision=revision+1 WHERE id=?""",
            (row["id"],),
        )
