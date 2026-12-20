// Projects: one card per project, in cmux workspace order, with up to six chats inside (the ones that need you first).
const MAX = 6;
const cards = computed(() => projectList().map((p) => ({ ...p, more: Math.max(0, p.n - MAX), chats: p.chats.slice(0, MAX) })));

function chatLine(c) {
  return HStack({ spacing: 7 }, [
    Circle({ size: 7 }).fill(() => stateColor(c().state)),
    Text(() => c().title).font(12).weight(() => (c().state === "waiting" || c().state === "unread" ? "semibold" : "regular"))
      .color(() => (c().state === "idle" || c().state === "shell" ? "secondary" : "primary")).lineLimit(1).truncation("tail"),
    Spacer(),
    Text(() => (c().state === "idle" || c().state === "shell" ? "" : ago(c().since))).font(10).monospaced().color(() => stateColor(c().state)).fixedSize().layoutPriority(2),
  ])
    .paddingHorizontal(6).paddingVertical(3).cornerRadius(6)
    .background(() => (c().focused ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer")
    .onTap(() => jump(c()));
}

function card(p) {
  return VStack({ spacing: 2 }, [
    HStack({ spacing: 7 }, [
      RoundedRectangle({ width: 4, height: 16, cornerRadius: 2 }).fill(() => p().color),
      Text(() => p().title).font(13).weight("bold").color("primary").lineLimit(1).truncation("tail"),
      Spacer(),
      Text(() => (p().wait ? String(p().wait) : "")).font(10).weight("bold").color("#FFFFFF")
        .paddingHorizontal(() => (p().wait ? 6 : 0)).paddingVertical(1)
        .background(() => (p().wait ? C.waiting : null)).cornerRadius(8),
      Text(() => String(p().n)).font(11).monospaced().color("tertiary"),
    ]).cursor("pointer").onTap(() => cmux("workspace.select", { workspace_id: p().firstWs })),
    ForEach({ items: () => p().chats, key: (c) => c.key }, chatLine),
    Text(() => (p().more ? "+" + p().more + " more" : "")).font(10).color("tertiary").paddingLeading(20),
  ])
    .padding(8).cornerRadius(10)
    .background(() => (p().selected ? "#7f7f7f1c" : null))
    .borderColor(() => (p().selected ? "#7f7f7f40" : "#7f7f7f1a")).borderWidth(1);
}

sidebar(() =>
  VStack({ spacing: 8 }, [
    switcher("chats-projects"),
    ForEach({ items: cards, key: (p) => p.id }, card),
    Spacer(),
  ]).padding(8)
)
