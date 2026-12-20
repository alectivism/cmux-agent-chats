// Compact: one line per project with live counts. Hover a row for its chat list.
const rows = computed(() => projectList().map((p) => ({ ...p, first: p.oldestWaiting })));
const totalWait = computed(() => rows().reduce((n, r) => n + r.wait, 0));

function row(r) {
  return VStack({ spacing: 1 }, [
    HStack({ spacing: 8 }, [
      Circle({ size: 8 }).fill(() => (r().wait ? C.waiting : r().run ? C.working : "#868E9666")),
      Text(() => r().title).font(13).weight(() => (r().selected || r().wait ? "bold" : "regular"))
        .color(() => (r().wait || r().run || r().selected ? "primary" : "secondary")).lineLimit(1).truncation("tail"),
      Spacer(),
      Text(() => (r().wait ? r().wait + " waiting" : r().run ? r().run + " running" : r().n + " chats")).font(10)
        .color(() => (r().wait ? C.waiting : r().run ? C.working : "tertiary")).lineLimit(1).fixedSize().layoutPriority(2),
    ]),
    Text(() => (r().first ? "↳ " + r().first.title : "")).font(11).color("secondary").lineLimit(1).truncation("tail").paddingLeading(16)
      .frame(() => ({ height: r().first ? 16 : 0 })).opacity(() => (r().first ? 1 : 0)),
  ])
    .paddingHorizontal(8).paddingVertical(6).cornerRadius(8)
    .background(() => (r().selected ? C.selectedBg : null))
    .hoverBackground(C.rowHover).cursor("pointer")
    .onTap(() => (r().first ? jump(r().first) : cmux("workspace.select", { workspace_id: r().firstWs })));
}

sidebar(() =>
  VStack({ spacing: 4 }, [
    switcher("chats-compact"),
    Text(() => (totalWait() ? totalWait() + " chats need you" : "Nothing needs you")).font(11).weight("semibold")
      .color(() => (totalWait() ? C.waiting : "tertiary")).paddingHorizontal(8).paddingVertical(4),
    ForEach({ items: rows, key: (r) => r.id }, row),
    Spacer(),
  ]).padding(8)
)
