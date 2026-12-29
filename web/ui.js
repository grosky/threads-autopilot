"use strict";
const $ = (id) => document.getElementById(id);
const preview = location.protocol === "file:";
document.body.classList.toggle("preview", preview);
let key = "";
const callback = location.hash.slice(1);
if (!preview) {
  key =
    (/^[a-zA-Z0-9_-]{43}$/.test(callback)
      ? callback
      : sessionStorage.getItem("desk")) || "";
  sessionStorage.setItem("desk", key);
  history.replaceState(null, "", "/");
}
const now = () => Math.floor(Date.now() / 1000);
const format = (date, opts) => date.toLocaleString("en-US", opts);
const dayKey = (date) => date.toDateString();
const timeText = (date) =>
  format(date, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const label = {
  draft: "Draft",
  scheduled: "Scheduled",
  sending: "Sending",
  published: "Published",
  simulated: "Simulated",
  review: "Check delivery",
};
let state,
  edit = null,
  tab = "compose",
  offset = 0,
  selected = null,
  busy = false,
  seq = 0,
  last = "";
let previewId = 0;
const scratch = [];
if (preview) {
  const ideas = [
    "Before the renovation, the kitchen had one outlet.",
    "Floor plan for a 32 m² apartment.",
    "",
    "A window seat with room for six blankets.",
    "Warm white or cool white? Here’s the same wall in both.",
    "",
    "The budget for our first renovation.",
    "Entryway storage in just 45 cm.",
    "Two desks and one window.",
    "",
    "",
    "The sofa doubles as a guest bed.",
    "A tiny balcony in winter.",
    "",
    "Bedroom curtains made from tablecloths.",
    "Our dining table folds away after dinner.",
    "A shelf above the doorway.",
    "",
    "Kitchen lighting at three different heights.",
    "Plants that survived a north-facing window.",
    "",
    "A bathroom with no cabinets.",
    "",
    "Before and after the wall came down.",
    "The biggest mistake in our first apartment.",
    "",
    "A weekend of repainting.",
    "One month in our new place.",
  ];
  const base = new Date();
  for (const [i, text] of ideas.entries()) {
    if (!text) continue;
    const d = new Date(
      base.getFullYear(),
      base.getMonth(),
      i + 1,
      [12, 17, 9, 18, 12, 11, 10][i % 7],
      i % 7 === 2 || i % 7 === 4 ? 30 : 0,
    );
    scratch.push({
      id: ++previewId,
      revision: 1,
      text,
      due: +d / 1000,
      state: "scheduled",
    });
  }
  scratch.push({
    id: ++previewId,
    revision: 1,
    text: "What would you change about your home if you had one weekend?",
    due: null,
    state: "draft",
  });
}
function local(data) {
  const idx = scratch.findIndex((p) => p.id === data.id);
  if (data.action === "delete") scratch.splice(idx, 1);
  if (data.action === "save" || data.action === "import") {
    for (const text of data.texts || [data.text]) {
      const row = {
        text,
        due: data.due,
        replies: data.replies,
        media: data.media,
        revision: 1,
        id: ++previewId,
        state: data.due ? "scheduled" : "draft",
      };
      if (idx < 0) scratch.unshift(row);
      else scratch[idx] = row;
    }
  }
  for (const row of scratch)
    if (row.state === "scheduled" && row.due <= now()) row.state = "simulated";
  return {
    live: false,
    account: "anya.space",
    items: scratch,
    healthy: true,
  };
}

async function request(data) {
  if (preview) return local(data);
  const response = await fetch("/queue", {
    method: "POST",
    headers: { "X-Session": key, "Content-Type": "application/json" },
    body: JSON.stringify({ profile: state?.profile, ...data }),
  });
  const payload = await response.json();
  if (!response.ok) throw Error(payload.error || "Queue unavailable.");
  return payload;
}
function message(text) {
  $("status").textContent = text;
}
async function sync(data = { action: "list" }, after) {
  if (busy) return;
  const change = data.action !== "list" || Object.hasOwn(data, "profile");
  const requestId = ++seq;
  busy = change;
  try {
    const next = await request(data);
    if (requestId !== seq) return;
    state = next;
    if (change || $("status").dataset.offline) message("");
    delete $("status").dataset.offline;
    if (after) after();
    const snapshot = JSON.stringify(next);
    if (change || snapshot !== last) render();
    last = snapshot;
  } catch (e) {
    if (requestId !== seq) return;
    if (!change) $("status").dataset.offline = "yes";
    if ($("profiles")?.open) $("info").textContent = e.message;
    message(
      e instanceof TypeError
        ? "Connection lost. Check the scheduler and reload before retrying."
        : e.message,
    );
  } finally {
    if (change) busy = false;
  }
}
function make(tag, text, cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
}
function button(title, fn, cls) {
  const node = make("button", title, cls);
  node.onclick = fn;
  return node;
}
function calendar() {
  const base = new Date();
  const first = new Date(base.getFullYear(), base.getMonth() + offset, 1, 12);
  const lead = (first.getDay() + 6) % 7;
  const size = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  const days = $("days");
  $("month").textContent = format(first, { month: "long", year: "numeric" });
  days.replaceChildren(
    ...["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((t) =>
      make("div", t, "weekday"),
    ),
  );
  const byDay = new Map();
  for (const post of state.items) {
    if (!post.due) continue;
    const k = dayKey(new Date(post.due * 1000));
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push(post);
  }
  for (let i = 1 - lead; i <= Math.ceil((lead + size) / 7) * 7 - lead; i++) {
    const d = new Date(first);
    d.setDate(i);
    if (i < 1 || i > size) {
      days.append(make("span", "", "outside"));
      continue;
    }
    const k = dayKey(d);
    const rows = (byDay.get(k) || []).sort((a, b) => a.due - b.due);
    const node = button(
      "",
      () => {
        selected = selected === k ? null : k;
        render();
      },
      "day" +
        (k === dayKey(base) ? " today" : "") +
        (selected === k ? " selected" : ""),
    );
    node.setAttribute("aria-label", k + " · " + rows.length + " posts");
    node.setAttribute("aria-pressed", String(k === selected));
    node.append(make("b", i));
    if (rows.length) {
      const entry = rows[0];
      const block = make("span", "", "event " + entry.state);
      const time = format(new Date(entry.due * 1000), {
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
      });
      block.append(
        make(
          "span",
          time + (rows.length > 1 ? "  +" + (rows.length - 1) : ""),
          "when",
        ),
        make("strong", entry.text),
      );
      node.append(block);
    }
    days.append(node);
  }
}
function post(row) {
  const card = make("article", "", "card post"),
    top = make("div", "", "row"),
    actions = make("div", "", "card-actions");
  top.append(
    make(
      "span",
      row.due ? timeText(new Date(row.due * 1000)) : "Unscheduled",
      "time",
    ),
    make("span", label[row.state], "pill " + row.state),
  );
  card.append(top, make("p", row.text));
  if (row.media)
    card.append(
      make("small", row.media.kind + " · " + row.media.url, "linktext"),
    );
  for (const [i, text] of (row.replies || []).entries())
    card.append(make("p", i + 2 + " · " + text, "continuation"));
  if (row.delivered?.length > 1)
    card.append(make("small", row.delivered.length + " posts confirmed · "));
  if (row.note) card.append(make("div", row.note, "note"));
  if (row.remote) card.append(make("small", "Threads post ID · " + row.remote));
  const ref = { id: row.id, revision: row.revision };
  if (["draft", "scheduled"].includes(row.state))
    actions.append(
      button("Edit", () => {
        if (modified() && !confirm("Replace the current editor text?")) return;
        clear();
        edit = ref;
        if (row.media) setMedia(row.media);
        for (const text of row.replies || []) addReply(text);
        $("editor").textContent = "Edit post";
        $("body").value = row.text;
        count();
        highlightQuick(null);
        $("due").value = row.due ? inputDate(new Date(row.due * 1000)) : "";
        tab = "compose";
        selected = null;
        render();
        $("body").focus();
      }),
    );
  if (row.state === "review" && !row.remote)
    actions.append(
      button("Return to drafts", () => {
        if (
          confirm(
            "Check your Threads profile first. A previous attempt may already be public. Return to drafts?",
          )
        )
          sync({ ...ref, action: "recover" }, () => {
            tab = "draft";
            selected = null;
          });
      }),
    );
  if (row.state !== "sending")
    actions.append(
      button("Remove", () => {
        if (
          confirm(
            "Remove from this device? This won’t delete any published post on Threads.",
          )
        )
          sync({ ...ref, action: "delete" }, () => {
            if (edit?.id === row.id) clear();
          });
      }),
    );
  card.append(actions);
  return card;
}
function render() {
  if (!state) return;
  document.querySelector(".avatar").textContent =
    Array.from(state.account)[0]?.toUpperCase() || "@";
  $("by").textContent = "@" + state.account;
  $("accounts").hidden = !state.profiles;
  $("accounts").textContent = state.live
    ? "@" + state.account
    : "Connect Threads";
  $("mode").className = state.live ? "live" : "";
  $("mode").textContent = state.live
    ? "Live publishing"
    : preview
      ? "Demo"
      : "Local simulation";
  $("storage").textContent = preview
    ? "Preview only · Changes disappear on reload"
    : "Saved on this computer · " +
      (state.live ? "Live account" : "Nothing is sent to Meta");
  $("hint").textContent = preview
    ? "Try scheduling a post. No sign-in or publishing."
    : state.live
      ? "Keep this computer awake and the scheduler running."
      : "Demo only. Scheduled posts are simulated.";
  if (state.warning) $("hint").textContent = state.warning;
  const review = state.items.filter((p) => p.state === "review").length;
  const calendarTab = document.querySelector('[data-tab="queue"]');
  calendarTab.lastChild.textContent = review
    ? "Calendar (" + review + ")"
    : "Calendar";
  if (review)
    $("hint").textContent =
      "Check delivery in Calendar · " + review + " pending review";
  if (state.warning) message(state.warning);
  if (!state.healthy)
    message("Worker stopped processing. Check your local database.");
  document.querySelector(".composer").hidden = tab !== "compose";
  document.querySelector(".library").hidden = tab === "compose";
  document.querySelector(".controls").hidden = $("days").hidden =
    tab !== "queue";
  $("import").hidden = tab !== "draft";
  document.querySelector(".summary").hidden = tab !== "queue";
  $("all").hidden = !selected;
  $("listing").textContent = selected || "Upcoming posts";
  if (tab === "queue") calendar();
  else $("month").textContent = tab === "draft" ? "Drafts" : "History";
  const group = (p) =>
    p.state === "draft"
      ? "draft"
      : ["published", "simulated"].includes(p.state)
        ? "history"
        : "queue";
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.classList.toggle("active", tab === b.dataset.tab);
    b.setAttribute("aria-pressed", String(tab === b.dataset.tab));
  }
  const visible = state.items.filter((p) =>
    selected
      ? p.due && dayKey(new Date(p.due * 1000)) === selected
      : group(p) === tab,
  );
  if (tab === "queue")
    visible.sort(
      (a, b) =>
        Number(b.state === "review") - Number(a.state === "review") ||
        a.due - b.due,
    );
  $("items").replaceChildren(...visible.map(post));
  if (!visible.length)
    $("items").append(
      make(
        "p",
        selected
          ? "No posts for this day."
          : {
              queue: "Your queue is clear. Schedule a post to fill it.",
              draft: "Save an idea without setting a date.",
              history: "Completed posts will appear here.",
            }[tab],
        "empty",
      ),
    );
}
function inputDate(d) {
  return new Date(+d - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
function count() {
  $("count").textContent = Array.from($("body").value.trim()).length + " / 500";
}
function clear() {
  setMedia(null);
  $("parts").replaceChildren();
  $("append").hidden = false;
  highlightQuick(null);
  edit = null;
  $("body").value = "";
  $("due").value = "";
  $("editor").textContent = "What are we writing today?";
  count();
}
function save(schedule) {
  if (!state || busy) return;
  const text = $("body").value.trim(),
    due = schedule
      ? Math.floor(new Date($("due").value).getTime() / 1000)
      : null;
  if (!text || Array.from(text).length > 500)
    return message("Enter 1–500 characters.");
  const replies = Array.from($("parts").querySelectorAll("textarea"), (el) =>
    el.value.trim(),
  );
  if (replies.some((v) => !v || Array.from(v).length > 500))
    return message("Each reply needs 1–500 characters.");
  const media = $("attachment").hidden
    ? null
    : {
        kind: $("kind").value,
        url: $("url").value.trim(),
        alt: $("alt").value.trim(),
      };
  if (media) {
    try {
      const u = new URL(media.url);
      if (
        u.protocol !== "https:" ||
        !u.hostname.includes(".") ||
        u.username ||
        u.password ||
        u.hash ||
        u.port
      )
        throw Error();
    } catch {
      return message("Enter a public HTTPS image or video URL.");
    }
  }
  if (schedule && (!due || due <= now() || due > now() + 366 * 86400))
    return message("Choose a future time within one year.");
  if (
    schedule &&
    state.live &&
    !confirm(
      "Publish to @" +
        state.account +
        " on " +
        timeText(new Date(due * 1000)) +
        "?\n\n" +
        [text, media?.url, ...replies].filter(Boolean).join("\n\n"),
    )
  )
    return;
  sync(
    {
      ...edit,
      action: "save",
      media,
      replies,
      text,
      due,
      confirm: schedule ? state.account : null,
    },
    () => {
      tab = schedule ? "queue" : "draft";
      const d = new Date(due * 1000),
        base = new Date();
      offset = schedule
        ? (d.getFullYear() - base.getFullYear()) * 12 +
          d.getMonth() -
          base.getMonth()
        : 0;
      selected = schedule ? dayKey(d) : null;
      clear();
    },
  );
}
$("file").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file || file.size > 120000)
    return message("Choose a JSON file under 120 KB.");
  try {
    const texts = JSON.parse(await file.text());
    if (
      !Array.isArray(texts) ||
      !texts.length ||
      texts.length > 50 ||
      texts.some(
        (t) => typeof t !== "string" || !t.trim() || Array.from(t).length > 500,
      )
    )
      throw Error();
    if (
      confirm("Import " + texts.length + " drafts? Nothing will be scheduled.")
    )
      sync({ action: "import", texts }, () => {
        tab = "draft";
        selected = null;
      });
  } catch {
    message("Use a JSON array of 1–50 strings, each up to 500 characters.");
  }
};
$("all").onclick = () => {
  selected = null;
  render();
};
$("zone").textContent = Intl.DateTimeFormat().resolvedOptions().timeZone;
$("body").oninput = count;
$("clear").onclick = clear;
$("draft").onclick = () => save(false);
$("add").onclick = () => save(true);
$("import").onclick = () => $("file").click();
for (const b of document.querySelectorAll("[data-hour]"))
  b.onclick = () => {
    const d = new Date();
    if (b.dataset.hour === "1") d.setTime(+d + 3600000);
    else {
      d.setDate(d.getDate() + 1);
      d.setHours(9, 0, 0, 0);
    }
    $("due").value = inputDate(d);
    highlightQuick(b.dataset.hour);
    message("");
  };
for (const b of document.querySelectorAll("[data-tab]"))
  b.onclick = () => {
    tab = b.dataset.tab;
    selected = null;
    render();
  };
for (const [id, delta] of [
  ["prev", -1],
  ["next", 1],
  ["today", 0],
])
  $(id).onclick = () => {
    offset = delta ? offset + delta : 0;
    selected = null;
    render();
  };
start();
setInterval(() => sync(), 4000);
function highlightQuick(value) {
  for (const b of document.querySelectorAll("[data-hour]"))
    b.classList.toggle("chosen", b.dataset.hour === value);
}
$("due").oninput = () => highlightQuick(null);
function setMedia(media) {
  $("attachment").hidden = !media;
  $("attach").hidden = !!media;
  $("kind").value = media?.kind || "IMAGE";
  $("url").value = media?.url || "";
  $("alt").value = media?.alt || "";
}
function modified() {
  return (
    $("body").value ||
    $("parts").childElementCount ||
    !$("attachment").hidden ||
    edit
  );
}
function addReply(value = "") {
  const parts = $("parts");
  if (parts.childElementCount >= 9) return;
  const box = make("div", "", "reply"),
    field = make("textarea", ""),
    num = make("small", ""),
    top = make("div", "", "row");
  field.value = value;
  field.setAttribute("aria-label", "Reply");
  field.placeholder = "Continue the thread…";
  field.rows = 2;
  field.oninput = () => {
    num.textContent = Array.from(field.value.trim()).length + " / 500";
  };
  field.oninput();
  const remove = button("×", () => {
    box.remove();
    $("append").hidden = false;
  });
  remove.setAttribute("aria-label", "Remove reply");
  top.append(make("b", "@" + state.account), num, remove);
  box.append(top, field);
  parts.append(box);
  $("append").hidden = parts.childElementCount >= 9;
  if (!value) field.focus();
}
$("append").onclick = () => addReply();
$("attach").onclick = () => {
  setMedia({});
  $("url").focus();
};
$("omit").onclick = () => setMedia(null);
function selectAccount(data) {
  if (
    busy ||
    (modified() && !confirm("Discard unsaved edits and switch accounts?"))
  )
    return;
  sync(data, () => {
    clear();
    selected = null;
    offset = 0;
    tab = "compose";
    $("profiles").close();
  });
}
function showAccounts() {
  $("source").textContent =
    (state.live ? "@" + state.account : "Simulation") + " · " + location.origin;
  $("info").textContent = "";
  $("decision").hidden = true;
  $("setup").hidden = false;
  $("oauth").hidden = !state.oauth;
  const list = $("choices");
  list.replaceChildren();
  for (const p of state.profiles) {
    const row = make("div", "", "row"),
      active = state.profile === p.key;
    const change = button(p.live ? "@" + p.account : "Simulation", () =>
      selectAccount({ action: "list", profile: p.key }),
    );
    change.disabled = active;
    row.append(change);
    if (p.live && active)
      row.append(
        button("Disconnect", () => {
          if (
            confirm(
              "Pause this queue and disconnect @" +
                p.account +
                "? A post already sending may still finish.",
            )
          )
            selectAccount({ action: "disconnect", confirm: p.account });
        }),
      );
    list.append(row);
  }
  if (state.live)
    list.append(
      make(
        "small",
        state.expires
          ? "Token renewal enabled · expires " +
              timeText(new Date(state.expires * 1000))
          : "Manual token · reconnect before expiry",
      ),
    );
  $("profiles").showModal();
}
async function inspect(data) {
  $("info").textContent = "Checking with Meta…";
  $("verify").disabled = true;
  try {
    const verified = await request(data);
    if (!$("profiles").open) return;
    $("info").textContent = "";
    $("setup").hidden = true;
    $("decision").hidden = false;
    $("verified").textContent = "Connect @" + verified.handle + "?";
    $("resume").textContent =
      "This enables real publishing. " +
      verified.scheduled +
      " scheduled posts in this account’s queue will resume. Due posts may publish immediately.";
    $("activate").onclick = () =>
      selectAccount({
        action: "activate",
        ticket: verified.ticket,
        confirm: verified.handle,
      });
  } catch (e) {
    $("info").textContent = e.message;
  } finally {
    $("verify").disabled = false;
  }
}
$("accounts").onclick = showAccounts;
$("profiles").onclose = () => {
  $("userToken").value = "";
  $("automation").open = false;
  showKey("");
};
$("dismiss").onclick = () => $("profiles").close();
$("verify").onclick = () => {
  const token = $("userToken").value.trim();
  $("userToken").value = "";
  if (token) inspect({ action: "verify", token });
};
$("oauth").onclick = async () => {
  if (modified() && !confirm("Leave the editor and discard unsaved changes?"))
    return;
  try {
    const { url } = await request({ action: "authorize" });
    if (new URL(url).origin === "https://www.threads.com") location.assign(url);
  } catch (e) {
    $("info").textContent = e.message;
  }
};
async function start() {
  await sync();
  if (!state?.profiles) return;
  if (callback === "cancelled")
    message("Sign-in was cancelled or failed. Check your Meta app settings.");
  if (callback.startsWith("pending=")) {
    showAccounts();
    await inspect({ action: "pending", ticket: callback.slice(8) });
  }
}

function showKey(key) {
  $("draft-key").value = key;
  $("copy-key").hidden = $("draft-key").hidden = !key;
}
for (const id of ["issue", "revoke"]) {
  $(id).onclick = async () => {
    try {
      const { key } = await request({ action: id + "-key" });
      if ($("profiles").open) {
        showKey(key);
        $("info").textContent = key
          ? "Copy this private key now."
          : "Draft key revoked.";
      }
    } catch (e) {
      $("info").textContent = e.message;
    }
  };
}
$("copy-key").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("draft-key").value);
    $("info").textContent = "Copied. Keep the key private.";
  } catch {
    $("info").textContent = "Allow clipboard access to copy this key.";
  }
};
