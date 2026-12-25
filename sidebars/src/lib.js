// Shared helpers for cmux chat sidebars. build.sh prepends this to each view file.
// Data: https://raw.githubusercontent.com/manaflow-ai/cmux/main/docs/custom-sidebars.md

const LAYOUTS = [
  { name: "chats-inbox", label: "Inbox" },
  { name: "chats-projects", label: "Projects" },
  { name: "chats-compact", label: "Compact" },
  { name: "chats-details", label: "This chat" },
];

const C = {
  waiting: "#E8590C",   // orange: needs you
  unread: "#D97000",
  working: "#1C7ED6",   // blue: running
  background: "#74C0FC", // light blue: the chat is idle, its background work isn't
  done: "#2F9E44",      // green: safe to close
  idle: "#868E96",
  close: "#E03131",     // red: click again to close
  chipBg: "#7f7f7f1f",
  rowHover: "#7f7f7f24",
  selectedBg: "#1C7ED62e",
};

// What each chat's last line says, when a job on your Mac fills in this one line (README, "Closing lines").
// { read: epoch, chats: { TAB_UUID: { id: session id, name: the chat's own name, kind, why, at: epoch of the reply } } }
// Kinds: prompt, asks, asked (a question, while its background agents still run), stopped, stalled, running, done, working,
// unknown. Null: the lists go by cmux's own states.
const FEED = null;

const feedEntry = (t) => (FEED && (FEED.chats[t.id] || FEED.chats[t.surfaceId])) || null;

// A Codex run started from a chat renames the tab to its whole prompt. The chat's own name is better.
const tabTitle = (t) => ((t.title || "").length > 60 && (feedEntry(t) || {}).name) || t.title || "untitled";

// One chat = one terminal tab. Its state comes from the agent hosted in it.
// Child agent runs started from a chat, e.g. Codex or Grok runs, register on the same tab and often never
// report stopping. Use the newest live Claude agent when there is one to determine the tab's state.
function hostAgent(w, t) {
  const mine = (w.agents ?? []).filter((a) => a.panelId === t.id || (a.surfaceId && a.surfaceId === t.surfaceId))
    .sort((a, b) => (b.lastActivityAt || 0) - (a.lastActivityAt || 0));
  const live = mine.filter((a) => a.status !== "ended");
  const liveClaude = live.find((a) => a.kind === "claude");
  // The feed looked at the process in the tab, so its session wins, unless another Claude has been active since.
  const v = feedEntry(t);
  const named = v && live.find((a) => a.id === v.id);
  if (named && !(liveClaude && liveClaude !== named && liveClaude.lastActivityAt >= FEED.read)) return named;
  if (liveClaude) return liveClaude;
  // Once the tab's Claude has exited, its leftover child runs don't count either. An agent that was
  // active after that Claude (say, Codex started by hand in the same tab) still does.
  const endedClaude = mine.find((a) => a.kind === "claude");
  if (endedClaude && (!live[0] || (endedClaude.lastActivityAt || 0) >= (live[0].lastActivityAt || 0))) return endedClaude;
  return live[0] || mine[0];
}

// The reading in FEED is up to a few minutes old, so check it against what cmux says now. A new reading reloads this file
// and empties these.
const moved = new Set(); // sessions that worked after the reading: their last line is a new one
const met = new Set();
const minute = computed(() => Math.floor(((data.clock() ?? {}).epoch || 0) / 60));
const HOLD = 300; // cmux also touches idle chats (1, 3 and 55 minutes after a reply), so newer activity alone keeps the line this long

function verdict(t, ag) {
  const v = feedEntry(t);
  if (ag && FEED) {
    const newer = ag.lastActivityAt >= FEED.read;
    if (ag.status === "working" || (newer && !met.has(ag.id))) moved.add(ag.id);
    met.add(ag.id);
  }
  if (!v) return null;
  if ((t.latestAt || 0) >= FEED.read) return null; // a prompt was sent since
  if (!ag) return v;
  const newer = ag.lastActivityAt >= FEED.read;
  if (ag.status === "ended") return newer ? null : v;
  if (v.id !== ag.id) return null;
  if (v.kind === "prompt") return newer ? null : v;
  if (v.kind === "asked") return v; // its agents keep cmux's "working" and the activity going; your answer is a newer prompt
  if (moved.has(ag.id) || (newer && minute() * 60 - ag.lastActivityAt > HOLD)) return null;
  return v;
}

const FROM_LINE = { prompt: "waiting", asks: "waiting", asked: "waiting", stopped: "waiting", stalled: "waiting", running: "background", done: "done",
  working: "working", unknown: "idle" };

function chatState(w, t) {
  const ag = hostAgent(w, t);
  const v = verdict(t, ag);
  const status = ag ? ag.status : "";
  let state = "idle", line = v;
  if (v && (v.kind === "prompt" || v.kind === "asked")) state = "waiting";
  else if (status === "needs_input") { state = "waiting"; line = null; }
  else if (status === "working") { state = "working"; line = null; }
  else if (v && FROM_LINE[v.kind] !== "idle") state = FROM_LINE[v.kind];
  else if (t.hasUnread) state = "unread";
  else if (!v && (status === "ended" || (!ag && !feedEntry(t)))) state = "shell"; // cmux lists 24 agents per workspace, so a chat can lack one
  const since = (line && line.at) || (ag && ag.sinceEpoch) || t.latestAt || (ag && ag.lastActivityAt) || 0;
  return { state, since, why: (line && line.why) || "" };
}

function allChats() {
  const out = [];
  for (const w of data.workspaces() ?? []) {
    for (const t of w.tabs ?? []) {
      const key = w.id + ":" + t.id;
      if (hidden().includes(key)) continue;
      const s = chatState(w, t);
      out.push({
        key,
        wsId: w.id, project: folderName(w.directory) || w.title, folder: w.directory || w.id, projectColor: w.color || null, wsSelected: w.selected,
        surfaceId: t.surfaceId, title: tabTitle(t), focused: t.focused && w.selected,
        state: s.state, since: s.since, why: s.why, unread: !!t.hasUnread, ports: t.ports ?? [], prompt: t.latestPrompt || "",
      });
    }
  }
  return out;
}

// A project is a folder: every workspace whose folder matches is one project,
// named after the folder (the last path segment), not the workspace title.
function folderName(dir) {
  if (!dir) return "";
  const parts = String(dir).replace(/\/+$/, "").split("/");
  const last = parts[parts.length - 1];
  return parts.length === 3 && parts[1] === "Users" ? "~" : last;
}

const RANK = { waiting: 0, unread: 1, working: 2, background: 3, idle: 4, done: 5, shell: 6 };
// Without the feed, an unread chat may be asking something, so it counts. With it, unread alone doesn't mean "needs you".
const needsYou = (c) => c.state === "waiting" || (!FEED && c.state === "unread");
const isRunning = (c) => c.state === "working" || c.state === "background";

// The lists in chats-inbox and chat-details. Longest waiting first; newest first elsewhere, unread on top.
function buckets(chats) {
  const newest = (a, b) => b.unread - a.unread || b.since - a.since;
  return {
    you: chats.filter(needsYou).sort((a, b) => a.since - b.since),
    running: chats.filter(isRunning).sort((a, b) => b.since - a.since),
    done: chats.filter((c) => c.state === "done").sort(newest),
    none: chats.filter((c) => (c.state === "idle" || c.state === "unread") && !needsYou(c)).sort(newest),
  };
}

// The age, with a dot while the chat is unread.
const ageLabel = (c) => Text(() => (c().unread ? "● " : "") + ago(c().since)).font(10).monospaced()
  .color(() => (c().unread ? stateColor(c().state) : "tertiary")).lineLimit(1).fixedSize().layoutPriority(2);

// Closing a tab stops its servers.
const stops = (c) => (c.ports.length ? "stops localhost:" + c.ports.join(", ") : "");

function projectList() {
  const chats = allChats();
  const byFolder = new Map();
  for (const w of data.workspaces() ?? []) {
    const key = w.directory || w.id;
    if (!byFolder.has(key)) byFolder.set(key, { id: key, title: folderName(w.directory) || w.title,
      wsIds: [], firstWs: w.id, selected: false, color: w.color || "#868E96" });
    const p = byFolder.get(key);
    p.wsIds.push(w.id);
    if (w.selected) { p.selected = true; p.firstWs = w.id; }
  }
  return [...byFolder.values()].map((p) => {
    const cs = chats.filter((c) => p.wsIds.includes(c.wsId)).sort((a, b) => RANK[a.state] - RANK[b.state] || b.since - a.since);
    return { ...p, chats: cs, n: cs.length, wait: cs.filter(needsYou).length, run: cs.filter(isRunning).length,
      oldestWaiting: cs.filter(needsYou).sort((a, b) => a.since - b.since)[0] || null };
  });
}

function ago(epoch) {
  if (!epoch) return "";
  const now = (data.clock() ?? {}).epoch || Date.now() / 1000;
  const s = Math.max(0, now - epoch);
  if (s < 60) return "now";
  if (s < 3600) return Math.floor(s / 60) + "m";
  if (s < 86400) return Math.floor(s / 3600) + "h";
  return Math.floor(s / 86400) + "d";
}

// Closing a chat's tab. One that is safe to close goes at the first click. Any other asks first: its X turns into "Close?" for 5 seconds.
const epoch = () => (data.clock() ?? {}).epoch || 0;
const [asking, setAsking] = signal({ key: "", at: 0 });
const [closed, setClosed] = signal({}); // key: when. Hidden at once; back in the list if cmux still has the tab 10 seconds later.
const askingKey = computed(() => (epoch() - asking().at < 5 ? asking().key : ""));
const hidden = computed(() => Object.keys(closed()).filter((k) => epoch() - closed()[k] < 10).join(" "));
const closesAtOnce = (c) => c.state === "done" && !c.ports.length;
let lastClick = 0;

function closeChat(c) {
  const at = Date.now() / 1000;
  const twice = at - lastClick < 0.5; // a double-click must not answer "Close?", or close the chat that moved up under the pointer
  lastClick = at;
  if (twice) return;
  if (!closesAtOnce(c) && askingKey() !== c.key) return setAsking({ key: c.key, at });
  const w = (data.workspaces() ?? []).find((x) => x.id === c.wsId);
  const left = ((w && w.tabs) || []).filter((t) => !hidden().includes(c.wsId + ":" + t.id)).length;
  setAsking({ key: "", at: 0 });
  setClosed({ ...closed(), [c.key]: at });
  // force: cmux refuses to close a tab with a program in it otherwise. It also refuses to close a workspace's last tab.
  if (left > 1) cmux("surface.close", { surface_id: c.surfaceId, workspace_id: c.wsId, force: true });
  else cmux("workspace.close", { workspace_id: c.wsId, force: true });
}

// The X at the end of a row: always there on a chat that is safe to close, on any other while the pointer is on the row.
const asksToClose = (c) => askingKey() === c.key;
function closeButton(c) {
  const asks = () => asksToClose(c());
  return Text(() => (asks() ? "Close?" : "✕")).font(10).weight("bold").lineLimit(1).fixedSize().layoutPriority(2)
    .color(() => (asks() ? "#FFFFFF" : "secondary")).paddingHorizontal(5).paddingVertical(1).cornerRadius(6)
    .background(() => (asks() ? C.close : null)).hoverBackground(() => (asks() ? C.close : "#7f7f7f4a"))
    .showOnHover(() => !asks() && !closesAtOnce(c())).cursor("pointer").onTap(() => closeChat(c()));
}

// The age with the X beside it, or in its place where the X only comes with the pointer.
const ageAndClose = (c, age) => ZStack({ alignment: "trailing" }, [
  age.paddingTrailing(() => (closesAtOnce(c()) ? 20 : 0)).opacity(() => (asksToClose(c()) ? 0 : 1)).hideOnHover(() => !closesAtOnce(c())),
  closeButton(c),
]).layoutPriority(2);

function jump(c) {
  cmux("workspace.select", { workspace_id: c.wsId });
  if (c.surfaceId) cmux("surface.focus", { surface_id: c.surfaceId, workspace_id: c.wsId });
}

const stateColor = (s) => ({ waiting: C.waiting, unread: C.unread, working: C.working, background: C.background, done: C.done }[s] || C.idle);
const stateWord = (s) => ({ waiting: "needs you", unread: "finished", working: "working", background: "background",
  done: "safe to close", idle: FEED ? "no status" : "idle", shell: "shell" }[s] || s);

// There is no conditional view in the runtime: hide by height.
const show = (cond) => (v) => v.opacity(() => (cond() ? 1 : 0)).frame(() => ({ maxHeight: cond() ? 100000 : 0 }));

// Layout switcher shown at the top of every left sidebar.
function switcher(current) {
  return HStack({ spacing: 2 }, [
    ...LAYOUTS.map((l) =>
      Text(l.label)
        .font(11).weight(l.name === current ? "semibold" : "regular")
        .color(l.name === current ? "primary" : "secondary")
        .lineLimit(1).fixedSize()
        .paddingHorizontal(4).paddingVertical(4)
        .frame({ maxWidth: "infinity" })
        .background(l.name === current ? "#7f7f7f33" : null)
        .cornerRadius(6)
        .hoverBackground("#7f7f7f26")
        .cursor("pointer")
        .onTap(() => cmux("sidebar.custom.select", { name: l.name }))
    ),
  ]).padding(2).background(C.chipBg).cornerRadius(8);
}

function sectionHeader(label, color, count) {
  return HStack({ spacing: 6 }, [
    Circle({ size: 7 }).fill(color),
    Text(label).font(11).weight("bold").color("secondary"),
    Text(() => String(count())).font(11).monospaced().color("tertiary"),
    Spacer(),
  ]).paddingHorizontal(6).paddingVertical(4);
}
