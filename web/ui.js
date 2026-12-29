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
  cancelled: "Cancelled",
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
    if (!post.due && !post.proposed) continue;
    const k = dayKey(new Date((post.due || post.proposed) * 1000));
    if (!byDay.has(k)) byDay.set(k, []);
    byDay.get(k).push({ ...post, due: post.due || post.proposed });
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
      row.due || row.proposed
        ? timeText(new Date((row.due || row.proposed) * 1000))
        : "Unscheduled",
      "time",
    ),
    make(
      "span",
      row.proposed ? "Proposed" : label[row.state],
      "pill " + row.state,
    ),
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
        $("due").value =
          row.due || row.proposed
            ? inputDate(new Date((row.due || row.proposed) * 1000))
            : "";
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
  $("accounts").hidden = !state.profiles || state.live;
  agentView();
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
  document.querySelector(".library").hidden = ["compose", "agent"].includes(
    tab,
  );
  document.querySelector(".controls").hidden = $("days").hidden =
    tab !== "queue";
  $("import").hidden = tab !== "draft";
  document.querySelector(".summary").hidden = tab !== "queue";
  $("all").hidden = !selected;
  $("listing").textContent = selected || "Upcoming posts";
  if (tab === "queue") calendar();
  else
    $("month").textContent =
      tab === "plan" ? planName : tab === "draft" ? "Drafts" : "History";
  const group = (p) =>
    p.state === "draft"
      ? "draft"
      : ["published", "simulated", "cancelled"].includes(p.state)
        ? "history"
        : "queue";
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.classList.toggle("active", tab === b.dataset.tab);
    b.setAttribute("aria-pressed", String(tab === b.dataset.tab));
  }
  const visible = state.items.filter((p) =>
    tab === "plan"
      ? p.plan === planName
      : selected
        ? (p.due || p.proposed) &&
          dayKey(new Date((p.due || p.proposed) * 1000)) === selected
        : group(p) === tab,
  );
  if (tab === "plan")
    visible.sort(
      (a, b) =>
        (a.due || a.proposed || Infinity) - (b.due || b.proposed || Infinity),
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
  $("picker").hidden = true;
  $("editor").textContent = preview
    ? "What should your agent post?"
    : "What are we writing today?";
  count();
}
function save(schedule) {
  if (!state || busy || playing) return;
  const text = $("body").value.trim(),
    due =
      schedule === "now"
        ? now() + 15
        : schedule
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
    openTab(b.dataset.tab);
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
let planName = null,
  client = preview ? "gpt" : "local",
  playing = false;
function openTab(next, plan = null) {
  if (playing) return;
  tab = next;
  selected = null;
  planName = plan;
  $("picker").hidden = true;
  document.body.classList.remove("opened");
  render();
  window.scrollTo(0, 0);
}
function connect(which) {
  client = which;
  openTab("agent");
}
for (const id of ["gpt", "claude", "local"]) $(id).onclick = () => connect(id);
for (const el of document.querySelectorAll("[data-client]"))
  el.onclick = () => connect(el.dataset.client);
async function copyText(id, text) {
  try {
    await navigator.clipboard.writeText(text);
    message("Copied.");
    setTimeout(() => {
      if ($("status").textContent === "Copied.") message("");
    }, 1800);
  } catch {
    message("Allow clipboard access to copy this " + id + ".");
  }
}
$("copy-url").onclick = () => copyText("URL", $("endpoint").textContent);
$("copy-example").onclick = () => copyText("prompt", $("example").textContent);
$("copy").onclick = () =>
  copyText(
    "post",
    [
      $("body").value,
      ...Array.from($("parts").querySelectorAll("textarea"), (e) => e.value),
    ].join("\n\n"),
  );
$("choose").onclick = () => ($("picker").hidden = !$("picker").hidden);
document.addEventListener("click", (e) => {
  if (!e.target.closest(".picker")) $("picker").hidden = true;
});
$("publish").onclick = () => save("now");
$("menu").onclick = () => {
  document.body.classList.remove("compact");
  document.body.classList.add("opened");
};
$("collapse").onclick = () => {
  document.body.classList.remove("opened");
  document.body.classList.add("compact");
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    document.body.classList.remove("opened");
    $("picker").hidden = true;
  }
});
$("identity").onclick = () =>
  state?.profiles ? $("accounts").click() : connect("gpt");
function agentView() {
  if (preview && !edit)
    $("editor").textContent = "What should your agent post?";

  $("agent").hidden = tab !== "agent";
  $("top").hidden = tab !== "compose";
  $("handle").textContent = "@" + state.account;
  $("face").textContent = document.querySelector(".avatar").textContent;
  $("light").classList.toggle("ready", !!state.agent);
  for (const el of document.querySelectorAll("[data-client]"))
    el.classList.toggle("chosen", el.dataset.client === client);
  $("self").hidden = client !== "local";
  $("host").hidden = client === "local";
  const gpt = client === "gpt";
  $("client-title").textContent = gpt
    ? "ChatGPT via itreds"
    : "Claude via itreds";
  $("steps").textContent =
    (gpt
      ? "Add a custom MCP server in ChatGPT."
      : "In Claude, choose Add custom connector.") +
    " Paste the URL, sign in with OAuth and grant only the access you need. Enable scheduling for autoposting.";
  $("open-client").href = gpt
    ? "https://chatgpt.com/#apps"
    : "https://claude.ai/settings/connectors";
  $("open-client").textContent = gpt ? "Open ChatGPT ↗" : "Open Claude ↗";
  $("install").hidden = !!state.profiles;
  if (!preview && state.profiles) accessView();
  const plans = [...new Set(state.items.map((p) => p.plan).filter(Boolean))];
  const buttons = plans.map((name) =>
    button(
      name,
      () => openTab("plan", name),
      name === planName && tab === "plan" ? "active" : "",
    ),
  );
  $("recent").replaceChildren(
    ...(plans.length
      ? buttons
      : [
          button(preview ? "▷  Run agent demo" : "＋  Connect an agent", () =>
            preview ? demo() : connect("local"),
          ),
        ]),
  );
  if (!preview) {
    $("go").textContent = state.agent ? "Manage" : "Connect";
    $("brief").textContent = state.agent
      ? "Manage agent access"
      : "Schedule with ChatGPT, Claude or MCP";
  }
  const panel = $("review");
  panel.replaceChildren();
  const pending = state.items.filter(
    (r) => r.plan === planName && r.proposed && r.state === "draft",
  );
  panel.hidden = true;
  if (tab === "plan" && pending.length) {
    panel.hidden = false;
    const refs = pending.map(({ id, revision }) => ({ id, revision }));
    const handle = state.account;
    panel.append(
      make("span", "Proposed times · " + $("zone").textContent),
      button(
        "Approve & schedule " + pending.length,
        () => {
          const summary = pending
            .map(
              (p) =>
                timeText(new Date(p.proposed * 1000)) +
                " · " +
                [p.text, ...p.replies, p.media?.url, p.media?.alt]
                  .filter(Boolean)
                  .join("\n"),
            )
            .join("\n\n");
          if (
            confirm("Schedule these posts for @" + handle + "?\n\n" + summary)
          )
            sync({ action: "approve", confirm: handle, refs });
        },
        "blue",
      ),
    );
  }
  if (
    preview &&
    tab === "queue" &&
    state.items.some((p) => p.plan === "small-spaces")
  ) {
    panel.hidden = false;
    panel.append(
      make("span", "Agent demo · Autopilot queue for next week"),
      button(
        "Simulate delivery",
        () => {
          for (const r of scratch)
            if (r.plan === "small-spaces" && r.state === "scheduled")
              r.state = "simulated";
          openTab("history");
        },
        "blue",
      ),
    );
    if (
      !state.items.some(
        (p) => p.plan === "small-spaces" && p.state === "scheduled",
      )
    )
      panel.hidden = true;
  }
}
async function demo() {
  if (playing || !state) return;
  if (scratch.some((p) => p.plan === "small-spaces"))
    return openTab("plan", "small-spaces");
  if (modified() && !confirm("Clear the editor to run the example?")) return;
  clear();
  openTab("compose");
  playing = true;
  document.querySelector("main").inert = true;
  const texts = [
    "My home office takes up two square metres. At six, it folds back into the wall.",
    "Before you buy a desk, tape its outline to the floor. Can you open the door with someone sitting there?",
    "A shelf above the doorway holds every suitcase we own.",
    "Our dining table folds away after dinner. The chairs took longer to figure out.",
    "What’s the smallest change that made your home feel bigger?",
  ];
  const delay = (ms) =>
    new Promise((r) =>
      setTimeout(
        r,
        matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : ms,
      ),
    );
  const field = $("body");
  field.readOnly = true;
  $("go").textContent = "Planning…";
  $("brief").textContent = "Agent demo · Preparing five posts";
  for (let i = 0; i < texts[0].length; i += 3) {
    field.value = texts[0].slice(0, i + 3);
    count();
    await delay(31);
  }
  $("go").textContent = "Scheduling…";
  $("brief").textContent = "Mon – Fri  ·  9:00 AM  ·  @anya.space";
  await delay(800);
  const base = new Date(),
    date = new Date();
  date.setDate(base.getDate() + 7 - ((base.getDay() + 6) % 7));
  date.setHours(9, 0, 0, 0);
  offset =
    12 * (date.getFullYear() - base.getFullYear()) +
    date.getMonth() -
    base.getMonth();
  for (const [i, text] of texts.entries()) {
    scratch.unshift({
      id: ++previewId,
      text,
      revision: 1,
      plan: "small-spaces",
      due: Math.floor(+date / 1000),
      state: "scheduled",
      replies: i
        ? []
        : [
            "The hard part was leaving enough space for the charger when the desk closes.",
          ],
    });
    date.setDate(date.getDate() + 1);
  }
  field.readOnly = false;
  clear();
  playing = false;
  document.querySelector("main").inert = false;
  $("brief").textContent = "Five posts planned by the demo agent";
  $("go").textContent = "View plan";
  openTab("queue");
}
$("run").onclick = () => (preview ? demo() : connect("local"));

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
function accessView() {
  $("access").hidden = false;
  $("target").textContent =
    (state.live ? "Live · @" : "Simulation · @") +
    state.account +
    " · " +
    location.origin;
  $("permission").textContent = state.agent
    ? (state.agent.mode === "auto" ? "Autopilot" : "Review first") +
      (state.agent.insights ? " + insights" : "") +
      " · expires " +
      timeText(new Date(1000 * state.agent.expires))
    : "Review first keeps submissions as drafts until you approve their times.";
  $("generate").textContent = state.agent ? "Replace key" : "Create agent key";
  $("remove-key").hidden = !state.agent;
  if (
    $("issued").dataset.profile !== state.profile ||
    tab !== "agent" ||
    !state.agent ||
    client !== "local"
  ) {
    $("private").value = "";
    $("issued").hidden = true;
  }
}
async function accessChange(revoke) {
  const profile = state.profile,
    auto = $("auto").checked,
    live = state.live;
  let note = revoke
    ? "Revoke this key? Queued posts stay scheduled."
    : (state.agent ? "Replace the existing key? " : "") +
      (auto
        ? live
          ? "Allow this agent to publish PUBLIC posts without review?"
          : "Allow automatic scheduling in simulation?"
        : "Create review-only access?");
  if (!confirm("@" + state.account + " · " + note)) return;
  try {
    const result = await request({
      action: revoke ? "revoke-agent" : "issue-agent",
      confirm: state.account,
      allow_publish: auto && live,
      mode: auto ? "auto" : "review",
      insights: $("metrics").checked,
    });
    if (state.profile !== profile) return;
    $("private").value = result.key || "";
    $("issued").dataset.profile = profile;
    $("issued").hidden = !result.key;
    $("auto").checked = $("metrics").checked = false;
    await sync();
  } catch (e) {
    message(e.message);
  }
}
$("generate").onclick = () => accessChange(false);
$("remove-key").onclick = () => accessChange(true);
$("copy-agent").onclick = () => copyText("key", $("private").value);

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
    $("auto").checked = $("metrics").checked = false;
    document.body.classList.remove("opened");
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
