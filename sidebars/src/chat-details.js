// Chat details. Built twice: chat-details (right panel) and chats-details (left sidebar, with the layout switcher).
// Top: the chat you're in. Then every chat, sorted by what its last line says. Then the rest about the chat you're in.
const chats = computed(() => allChats());
const lists = computed(() => buckets(chats()));
const shells = computed(() => chats().filter((c) => c.state === "shell").length);

// Claude Code reports a finished background task as a prompt: not something you asked.
const words = (s) => (/^\s*<task-notification>/.test(s || "") ? "" : s || "");

// The focused chat, its workspace and its agent.
const cur = computed(() => {
  const ws = (data.workspaces() ?? []).find((w) => w.selected);
  if (!ws) return null;
  const tab = (ws.tabs ?? []).find((t) => t.focused) || (ws.tabs ?? [])[0];
  if (!tab) return null;
  const ag = hostAgent(ws, tab) || null;
  const s = chatState(ws, tab);
  const isLatest = !!(ag && ws.agents && ws.agents[0] && ws.agents[0].id === ag.id);
  return {
    title: tabTitle(tab), project: folderName(ws.directory) || ws.title, dir: ws.directory || "",
    branch: ws.branch ? ws.branch + (ws.dirty ? " · uncommitted changes" : "") : "",
    state: s.state, since: s.since, why: s.why, kind: ag ? ag.kind : "", prompt: words(tab.latestPrompt),
    reply: isLatest ? words(ws.latestMessage) : "",
    subagents: ag && ag.children ? ag.children.map((k) => ({ id: k.id, label: k.label || "subagent", running: k.running, started: k.startedEpoch })) : [],
    prs: (ws.prs ?? (ws.pr ? [ws.pr] : [])).map((p) => ({ key: String(p.number), label: "#" + p.number + " " + (p.label || ""), url: p.url, status: p.status })),
    ports: (tab.ports ?? []).map((n) => ({ key: String(n), n })),
  };
});

function label(text) {
  return Text(text).font(10).weight("bold").color("tertiary").paddingTop(6);
}

function block(text, opts) {
  return Text(text).font(12).color((opts && opts.color) || "primary").lineLimit((opts && opts.lines) || 4).truncation("tail")
    .padding(8).frame({ maxWidth: "infinity" }).background("#7f7f7f12").cornerRadius(8);
}

// One chat: title and age, then its last line.
function listRow(lines) {
  return (c) => {
    const under = () => [c().why, stops(c())].filter(Boolean).join(" · ");
    return VStack({ spacing: 1 }, [
      HStack({ spacing: 6 }, [
        Text(() => c().title).font(12).weight(() => (c().unread ? "bold" : "medium")).color("primary").lineLimit(1).truncation("tail")
          .frame({ maxWidth: "infinity" }),
        ageAndClose(c, ageLabel(c)),
      ]),
      show(under)(Text(under).font(11).color("secondary").lineLimit(lines).truncation("tail")),
    ]).paddingHorizontal(6).paddingVertical(3).cornerRadius(6)
      .background(() => (c().focused ? C.selectedBg : null))
      .hoverBackground(C.rowHover).cursor("pointer").onTap(() => jump(c()));
  };
}

function list(name, color, key, lines) {
  return show(() => lists()[key].length)(VStack({ spacing: 1 }, [
    sectionHeader(name, color, () => lists()[key].length),
    ForEach({ items: () => lists()[key], key: (c) => c.key }, listRow(lines)),
  ]));
}

sidebar(() =>
  VStack({ spacing: 6 }, [
    ...(typeof IN_LEFT !== "undefined" ? [switcher("chats-details")] : []),
    show(() => cur())(VStack({ spacing: 4 }, [
      Text(() => (cur() || {}).title || "").font(16).weight("bold").color("primary").lineLimit(3),
      HStack({ spacing: 6 }, [
        Circle({ size: 8 }).fill(() => stateColor((cur() || {}).state)),
        Text(() => { const c = cur() || {}; return stateWord(c.state) + (c.since && c.state !== "shell" ? " " + ago(c.since) : "") + (c.kind ? " · " + c.kind : ""); })
          .font(12).weight("semibold").color(() => stateColor((cur() || {}).state)).lineLimit(1).fixedSize(),
        Spacer(),
      ]),
      HStack({ spacing: 6 }, [
        Image("folder").font(11).color("secondary"),
        Text(() => (cur() || {}).project || "").font(12).weight("medium").color("secondary").lineLimit(1).fixedSize().layoutPriority(2),
        Text(() => (cur() || {}).branch || "").font(11).monospaced().color("tertiary").lineLimit(1).truncation("tail"),
        Spacer(),
      ]),
      show(() => (cur() || {}).why)(Text(() => (cur() || {}).why || "").font(12).color("primary").lineLimit(4).truncation("tail")),
    ])),

    Divider(),
    list("NEEDS YOU", C.waiting, "you", 2),
    list("RUNNING", C.working, "running", 1),
    list("SAFE TO CLOSE", C.done, "done", 1),
    list(FEED ? "NO STATUS" : "IDLE", C.idle, "none", 1),
    show(shells)(Text(() => shells() + (shells() === 1 ? " plain shell" : " plain shells") + " not listed").font(10).color("tertiary").paddingHorizontal(6)),
    Divider(),

    show(() => cur())(VStack({ spacing: 4 }, [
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
    ])),
    Spacer(),
  ]).padding(8)
)
