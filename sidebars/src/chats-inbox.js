// Inbox: chats that need you first, then running ones, then every project.
const chats = computed(() => allChats());
const waiting = computed(() => chats().filter((c) => c.state === "waiting" || c.state === "unread").sort((a, b) => a.since - b.since));
const working = computed(() => chats().filter((c) => c.state === "working").sort((a, b) => b.since - a.since));
const projects = computed(() => projectList());

function chatRow(c) {
  return HStack({ spacing: 8 }, [
    RoundedRectangle({ width: 4, height: 30, cornerRadius: 2 }).fill(() => stateColor(c().state)),
    VStack({ spacing: 1 }, [
      Text(() => c().title).font(13).weight("semibold").color("primary").lineLimit(1).truncation("tail"),
      HStack({ spacing: 4 }, [
        Text(() => c().project).font(11).color("secondary").lineLimit(1),
        Text(() => "· " + stateWord(c().state) + (c().since ? " " + ago(c().since) : "")).font(11).color(() => stateColor(c().state)).lineLimit(1),
        Spacer(),
      ]),
    ]).frame({ maxWidth: "infinity" }),
  ])
    .paddingHorizontal(6).paddingVertical(5).cornerRadius(8)
    .background(() => (c().focused ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer")
    .onTap(() => jump(c()));
}

function projectRow(p) {
  return HStack({ spacing: 8 }, [
    Image("folder.fill").color(() => p().color || "#868E96").font(12),
    Text(() => p().title).font(13).weight(() => (p().selected ? "bold" : "medium")).color("primary").lineLimit(1).truncation("tail"),
    Spacer(),
    Text(() => (p().wait ? p().wait + " ●" : "")).font(11).weight("bold").color(C.waiting).lineLimit(1).fixedSize().layoutPriority(2),
    Text(() => (p().run ? p().run + " ◐" : "")).font(11).color(C.working).lineLimit(1).fixedSize().layoutPriority(2),
    Text(() => String(p().n)).font(11).monospaced().color("tertiary").lineLimit(1).fixedSize().layoutPriority(2),
  ])
    .paddingHorizontal(8).paddingVertical(6).cornerRadius(8)
    .background(() => (p().selected ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer")
    .onTap(() => cmux("workspace.select", { workspace_id: p().firstWs }));
}

sidebar(() =>
  VStack({ spacing: 6 }, [
    switcher("chats-inbox"),
    sectionHeader("NEEDS YOU", C.waiting, () => waiting().length),
    ForEach({ items: waiting, key: (c) => c.key }, chatRow),
    Text(() => (waiting().length ? "" : "Nothing waiting.")).font(11).color("tertiary").paddingHorizontal(8),
    sectionHeader("WORKING", C.working, () => working().length),
    ForEach({ items: working, key: (c) => c.key }, chatRow),
    sectionHeader("PROJECTS", C.idle, () => projects().length),
    ForEach({ items: projects, key: (p) => p.id }, projectRow),
    Spacer(),
  ]).padding(8)
)
