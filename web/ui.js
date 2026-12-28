"use strict";
const $ = (id) => document.getElementById(id);
const preview = location.protocol === "file:";
let key = "";
if (!preview) {
  key = location.hash.slice(1) || sessionStorage.getItem("desk") || "";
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
  tab = "queue",
  offset = 0,
  selected = null,
  busy = false,
  seq = 0,
  last = "";
let previewId = 0;
const scratch = [
  "I stopped planning posts in 12 different tabs. Here’s the small change that made writing fun again.",
  "What would you build if you had one uninterrupted afternoon?",
  "A first draft only needs to exist. Editing comes later.",
].map((text, i) => ({
  id: ++previewId,
  revision: 1,
  text,
  due: i === 2 ? null : now() + 3600 + i * 86400,
  state: i === 2 ? "draft" : "scheduled",
}));

function local(data) {
  const idx = scratch.findIndex((p) => p.id === data.id);
  if (data.action === "delete") scratch.splice(idx, 1);
  if (data.action === "save" || data.action === "import") {
    for (const text of data.texts || [data.text]) {
      const row = {
        text,
        due: data.due,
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
    account: "studio.notes",
    items: scratch,
    healthy: true,
  };
}

async function request(data) {
  if (preview) return local(data);
  const response = await fetch("/queue", {
    method: "POST",
    headers: { "X-Session": key, "Content-Type": "application/json" },
    body: JSON.stringify(data),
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
  const change = data.action !== "list";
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
function week() {
  const start = new Date();
  start.setHours(12, 0, 0, 0);
  start.setDate(start.getDate() + offset * 7 - ((start.getDay() + 6) % 7));
  const dates = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start);
    d.setDate(d.getDate() + i);
    return d;
  });
  $("month").textContent =
    format(start, { month: "short", day: "numeric" }) +
    " – " +
    format(dates[6], { month: "short", day: "numeric" });
  $("days").replaceChildren(
    ...dates.map((d) => {
      const k = dayKey(d),
        today = k === dayKey(new Date());
      const count = state.items.filter(
        (p) =>
          p.due &&
          dayKey(new Date(p.due * 1000)) === k &&
          ["scheduled", "sending", "review"].includes(p.state),
      ).length;
      const node = button(
        format(d, { weekday: "short" }),
        () => {
          selected = selected === k ? null : k;
          tab = "queue";
          render();
        },
        [
          today ? "today" : "",
          count ? "filled" : "",
          selected === k ? "selected" : "",
        ].join(" "),
      );
      node.title = k + " · " + count + " in queue";
      node.setAttribute("aria-pressed", String(k === selected));
      node.append(make("b", d.getDate()), make("i", ""));
      return node;
    }),
  );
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
  if (row.note) card.append(make("div", row.note, "note"));
  if (row.remote) card.append(make("small", "Threads post ID · " + row.remote));
  const ref = { id: row.id, revision: row.revision };
  if (["draft", "scheduled"].includes(row.state))
    actions.append(
      button("Edit", () => {
        if ($("body").value && !confirm("Replace the current editor text?"))
          return;
        edit = ref;
        $("editor").textContent = "Edit post";
        $("body").value = row.text;
        count();
        $("due").value = row.due ? inputDate(new Date(row.due * 1000)) : "";
        $("body").focus();
      }),
    );
  if (row.state === "review")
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
  $("account").textContent = "THREADS  /  @" + state.account;
  $("by").textContent = "@" + state.account;
  $("mode").className = state.live ? "live" : "";
  $("mode").textContent = state.live
    ? "● Live publishing"
    : preview
      ? "Interactive demo"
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
  if (!state.healthy)
    message("Worker stopped processing. Check your local database.");
  week();
  const group = (p) =>
    p.state === "draft"
      ? "draft"
      : ["published", "simulated"].includes(p.state)
        ? "history"
        : "queue";
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.classList.toggle("active", tab === b.dataset.tab);
    b.textContent =
      { queue: "Queue", draft: "Drafts", history: "History" }[b.dataset.tab] +
      " " +
      state.items.filter((p) => group(p) === b.dataset.tab).length;
  }
  const visible = state.items.filter(
    (p) =>
      group(p) === tab &&
      (!selected || dayKey(new Date(p.due * 1000)) === selected),
  );
  if (tab === "queue") visible.sort((a, b) => a.due - b.due);
  $("items").replaceChildren(...visible.map(post));
  if (!visible.length)
    $("items").append(
      make(
        "p",
        selected
          ? "Nothing queued for this day. Click Queue for all dates."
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
  edit = null;
  $("body").value = "";
  $("due").value = "";
  $("editor").textContent = "New post";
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
        text,
    )
  )
    return;
  sync(
    {
      ...edit,
      action: "save",
      text,
      due,
      confirm: schedule ? state.account : null,
    },
    () => {
      tab = schedule ? "queue" : "draft";
      selected = null;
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
sync();
setInterval(() => sync(), 4000);
