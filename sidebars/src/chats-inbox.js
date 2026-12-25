// Inbox: chats that need you, then running ones, then every project, then the chats you can close.
const lists = computed(() => buckets(allChats()));
const waiting = () => lists().you;
const projects = computed(() => projectList());

function chatRow(c) {
  return HStack({ spacing: 8 }, [
    RoundedRectangle({ width: 4, height: 30, cornerRadius: 2 }).fill(() => stateColor(c().state)),
    VStack({ spacing: 1 }, [
      Text(() => c().title).font(13).weight("semibold").color("primary").lineLimit(1).truncation("tail"),
      HStack({ spacing: 4 }, [
        Text(() => c().project).font(11).color("secondary").lineLimit(1),
        Text(() => "· " + stateWord(c().state) + (c().since ? " " + ago(c().since) : "")).font(11).color(() => stateColor(c().state)).lineLimit(1).fixedSize().layoutPriority(2),
        Spacer({ minLength: 0 }),
        closeButton(c),
      ]),
    ]).frame({ maxWidth: "infinity" }),
  ])
    .paddingHorizontal(6).paddingVertical(5).cornerRadius(8)
    .background(() => (c().focused ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer")
    .onTap(() => jump(c()));
}

// One line, for the lists you don't have to act on.
function smallRow(c) {
  return HStack({ spacing: 7 }, [
    Text(() => c().title).font(12).weight(() => (c().unread ? "semibold" : "regular")).color("primary").lineLimit(1).truncation("tail")
      .frame({ maxWidth: "infinity" }),
    Text(() => stops(c())).font(10).color(C.unread).lineLimit(1).fixedSize().layoutPriority(2),
    ageAndClose(c, ageLabel(c)),
  ]).paddingHorizontal(6).paddingVertical(3).cornerRadius(6)
    .background(() => (c().focused ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer").onTap(() => jump(c()));
}

function smallList(name, color, key) {
  return show(() => lists()[key].length)(VStack({ spacing: 1 }, [
    sectionHeader(name, color, () => lists()[key].length),
    ForEach({ items: () => lists()[key], key: (c) => c.key }, smallRow),
  ]));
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
    show(() => !waiting().length)(Text("Nothing waiting.").font(11).color("tertiary").paddingHorizontal(8)),
    ...(FEED ? [smallList("RUNNING", C.working, "running")] : [
      sectionHeader("WORKING", C.working, () => lists().running.length),
      ForEach({ items: () => lists().running, key: (c) => c.key }, chatRow),
    ]),
    sectionHeader("PROJECTS", C.idle, () => projects().length),
    ForEach({ items: projects, key: (p) => p.id }, projectRow),
    ...(FEED ? [smallList("SAFE TO CLOSE", C.done, "done"), smallList("NO STATUS", C.idle, "none")] : []),
    Spacer(),
  ]).padding(8)
)
