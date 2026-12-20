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
  idle: "#868E96",
  chipBg: "#7f7f7f1f",
  rowHover: "#7f7f7f24",
  selectedBg: "#1C7ED62e",
};

// One chat = one terminal tab. Its state comes from the agent hosted in it.
// Child agent runs started from a chat, e.g. Codex or Grok runs, register on the same tab and often never
// report stopping. Use the newest live Claude agent when there is one to determine the tab's state.
function hostAgent(w, t) {
  const mine = (w.agents ?? []).filter((a) => a.panelId === t.id || (a.surfaceId && a.surfaceId === t.surfaceId))
    .sort((a, b) => (b.lastActivityAt || 0) - (a.lastActivityAt || 0));
  const live = mine.filter((a) => a.status !== "ended");
  const liveClaude = live.find((a) => a.kind === "claude");
  if (liveClaude) return liveClaude;
  // Once the tab's Claude has exited, its leftover child runs don't count either. An agent that was
  // active after that Claude (say, Codex started by hand in the same tab) still does.
  const endedClaude = mine.find((a) => a.kind === "claude");
  if (endedClaude && (!live[0] || (endedClaude.lastActivityAt || 0) >= (live[0].lastActivityAt || 0))) return endedClaude;
  return live[0] || mine[0];
}

function chatState(w, t) {
  const ag = hostAgent(w, t);
  let state = "idle";
  if (ag && ag.status === "needs_input") state = "waiting";
  else if (ag && ag.status === "working") state = "working";
  else if (t.hasUnread) state = "unread";
  else if (!ag || ag.status === "ended") state = "shell";
  const since = (ag && ag.sinceEpoch) || t.latestAt || (ag && ag.lastActivityAt) || 0;
  return { state, since };
}

function allChats() {
  const out = [];
  for (const w of data.workspaces() ?? []) {
    for (const t of w.tabs ?? []) {
      const s = chatState(w, t);
      out.push({
        key: w.id + ":" + t.id,
        wsId: w.id, project: folderName(w.directory) || w.title, folder: w.directory || w.id, projectColor: w.color || null, wsSelected: w.selected,
        surfaceId: t.surfaceId, title: t.title || "untitled", focused: t.focused && w.selected,
        state: s.state, since: s.since, prompt: t.latestPrompt || "",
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

const RANK = { waiting: 0, unread: 1, working: 2, idle: 3, shell: 4 };
const needsYou = (c) => c.state === "waiting" || c.state === "unread";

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
    return { ...p, chats: cs, n: cs.length, wait: cs.filter(needsYou).length, run: cs.filter((c) => c.state === "working").length,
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

function jump(c) {
  cmux("workspace.select", { workspace_id: c.wsId });
  if (c.surfaceId) cmux("surface.focus", { surface_id: c.surfaceId, workspace_id: c.wsId });
}

const stateColor = (s) => ({ waiting: C.waiting, unread: C.unread, working: C.working }[s] || C.idle);
const stateWord = (s) => ({ waiting: "needs you", unread: "finished", working: "working", idle: "idle", shell: "shell" }[s] || s);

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
