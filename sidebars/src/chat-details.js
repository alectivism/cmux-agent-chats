// Chat details: everything about the chat you're in. Built twice: chat-details
// (right panel) and chats-details (left sidebar, with the layout switcher).
// The left sidebar is for finding a chat; this panel is for the one in front of you.
// The focused chat and its workspace, agent and neighbours.
const cur = computed(() => {
  const ws = (data.workspaces() ?? []).find((w) => w.selected);
  if (!ws) return null;
  const tab = (ws.tabs ?? []).find((t) => t.focused) || (ws.tabs ?? [])[0];
  if (!tab) return null;
  const ag = hostAgent(ws, tab) || null;
  const s = chatState(ws, tab);
  const isLatest = !!(ag && ws.agents && ws.agents[0] && ws.agents[0].id === ag.id);
  const proj = projectList().find((p) => p.wsIds.includes(ws.id));
  return {
    title: tab.title || "untitled", project: folderName(ws.directory) || ws.title, dir: ws.directory || "",
    branch: ws.branch ? ws.branch + (ws.dirty ? " · uncommitted changes" : "") : "",
    state: s.state, since: s.since, kind: ag ? ag.kind : "", prompt: tab.latestPrompt || "",
    reply: isLatest ? ws.latestMessage || "" : "",
    subagents: ag && ag.children ? ag.children.map((k) => ({ id: k.id, label: k.label || "subagent", running: k.running, started: k.startedEpoch })) : [],
    prs: (ws.prs ?? (ws.pr ? [ws.pr] : [])).map((p) => ({ key: String(p.number), label: "#" + p.number + " " + (p.label || ""), url: p.url, status: p.status })),
    ports: (tab.ports ?? ws.ports ?? []).map((n) => ({ key: String(n), n })),
    others: proj ? proj.chats.filter((c) => c.surfaceId !== tab.surfaceId).slice(0, 8) : [],
  };
});

const has = (fn) => () => (fn() ? 1 : 0);

function label(text) {
  return Text(text).font(10).weight("bold").color("tertiary").paddingTop(6);
}

function block(text, opts) {
  return Text(text).font(12).color((opts && opts.color) || "primary").lineLimit((opts && opts.lines) || 4).truncation("tail")
    .padding(8).frame({ maxWidth: "infinity" }).background("#7f7f7f12").cornerRadius(8);
}

function otherRow(c) {
  return HStack({ spacing: 7 }, [
    Circle({ size: 7 }).fill(() => stateColor(c().state)),
    Text(() => c().title).font(12).color(() => (c().state === "idle" || c().state === "shell" ? "secondary" : "primary")).lineLimit(1).truncation("tail"),
    Spacer(),
    Text(() => (c().state === "idle" || c().state === "shell" ? "" : ago(c().since))).font(10).monospaced()
      .color(() => stateColor(c().state)).fixedSize().layoutPriority(2),
  ]).paddingHorizontal(6).paddingVertical(3).cornerRadius(6).hoverBackground(C.rowHover).cursor("pointer").onTap(() => jump(c()));
}

const show = (cond) => (v) => v.opacity(() => (cond() ? 1 : 0)).frame(() => ({ maxHeight: cond() ? 100000 : 0 }));

sidebar(() =>
  VStack({ spacing: 6 }, [
    ...(typeof IN_LEFT !== "undefined" ? [switcher("chats-details")] : []),
    // This chat, when not searching.
    show(() => cur())(VStack({ spacing: 4 }, [
      Text(() => (cur() || {}).title || "").font(16).weight("bold").color("primary").lineLimit(3),
      HStack({ spacing: 6 }, [
        Circle({ size: 8 }).fill(() => stateColor((cur() || {}).state)),
        Text(() => { const c = cur() || {}; return stateWord(c.state) + (c.since && c.state !== "shell" ? " " + ago(c.since) : "") + (c.kind ? " · " + c.kind : ""); })
          .font(12).weight("semibold").color(() => stateColor((cur() || {}).state)),
        Spacer(),
      ]),
      HStack({ spacing: 6 }, [
        Image("folder").font(11).color("secondary"),
        Text(() => (cur() || {}).project || "").font(12).weight("medium").color("secondary").lineLimit(1).fixedSize().layoutPriority(2),
        Text(() => (cur() || {}).branch || "").font(11).monospaced().color("tertiary").lineLimit(1).truncation("tail"),
        Spacer(),
      ]),

      show(() => (cur() || {}).prompt)(VStack({ spacing: 3 }, [label("YOU ASKED"), block(() => (cur() || {}).prompt || "", { lines: 5 })])),
      show(() => (cur() || {}).reply)(VStack({ spacing: 3 }, [label("LATEST REPLY"), block(() => (cur() || {}).reply || "", { lines: 8, color: "secondary" })])),

      show(() => ((cur() || {}).subagents || []).length)(VStack({ spacing: 2 }, [
        label("SUBAGENTS"),
        ForEach({ items: () => (cur() || {}).subagents || [], key: (k) => k.id }, (k) =>
          HStack({ spacing: 6 }, [
            Circle({ size: 6 }).fill(() => (k().running ? C.working : C.idle)),
            Text(() => k().label).font(11).lineLimit(1).truncation("tail"),
            Spacer(),
            Text(() => (k().running ? ago(k().started) : "done")).font(10).monospaced().color("tertiary").fixedSize().layoutPriority(2),
          ])),
      ])),

      show(() => ((cur() || {}).prs || []).length)(VStack({ spacing: 2 }, [
        label("PULL REQUESTS"),
        ForEach({ items: () => (cur() || {}).prs || [], key: (p) => p.key }, (p) =>
          Text(() => p().label + " (" + p().status + ")").font(12).color("accent").lineLimit(1).truncation("tail")
            .cursor("pointer").onTap(() => openURL(p().url))),
      ])),

      show(() => ((cur() || {}).ports || []).length)(VStack({ spacing: 2 }, [
        label("RUNNING SERVERS"),
        ForEach({ items: () => (cur() || {}).ports || [], key: (p) => p.key }, (p) =>
          Text(() => "localhost:" + p().n).font(12).monospaced().color("accent")
            .cursor("pointer").onTap(() => openURL("http://localhost:" + p().n))),
      ])),

      show(() => ((cur() || {}).others || []).length)(VStack({ spacing: 2 }, [
        label("OTHER CHATS IN THIS FOLDER"),
        ForEach({ items: () => (cur() || {}).others || [], key: (c) => c.key }, otherRow),
      ])),
    ])),
    Spacer(),
  ]).padding(8)
)
