#!/usr/bin/python3
"""A stand-in for the cmux CLI with made-up chats, used only to take the README screenshots.
Point the workflow at it with the `cmux_path` workflow variable, and set Projects Folder to ~/Projects (made-up folders: acme-web, payments-api, ios-app, docs-site, infra)."""
import json, os, sys, time
ROOT = os.environ.get("DEMO_ROOT", os.path.expanduser("~"))
P = os.path.join(ROOT, "Projects")
now = time.time()
iso = lambda m: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - m * 60))
OPEN = [("claude", "0b5e7a21-6c1d-4f4e-9a51-2f6de1c0a001", "Fix flaky checkout test", "acme-web", "working", 1),
        ("codex", "019a7c3e-2b44-7d10-8e2a-6c0f4a9b0002", "Add idempotency keys to refunds", "payments-api", "needs_input", 4),
        ("claude", "6f1c2d3e-4a5b-4c6d-8e7f-90a1b2c30003", "Dark mode for settings screen", "ios-app", "idle", 22)]
CLOSED = [("antigravity", "8d2e4f60-1a2b-4c3d-9e8f-a1b2c3d40004", "Plan the v2 docs navigation", "docs-site", 180),
          ("grok", "019a7a11-0c9d-7e21-b3f4-55aa66bb0005", "Why is the staging deploy slow", "infra", 26 * 60),
          ("claude", "c3d4e5f6-0718-4293-a4b5-c6d7e8f90006", "Upgrade to React 20", "acme-web", 3 * 24 * 60)]
args = sys.argv[1:]
if args[:1] == ["ping"]:
    print("PONG")
elif args[:1] == ["current"]:
    print(json.dumps({"items": [{"kind": "terminal", "label": t, "cwd": os.path.join(P, f),
                                 "projections": [{"panel_id": f"DEMO-{i}", "workspace_id": f"DEMO-WS-{i}"}],
                                 "agents": [{"kind": k, "session_id": s, "state": st, "last_activity_at": iso(m)}]}
                                for i, (k, s, t, f, st, m) in enumerate(OPEN)]}))
elif args[:2] == ["vault", "sessions"]:
    print(json.dumps({"sessions": [{"agent": k, "session_id": s, "title": t, "cwd": os.path.join(P, f), "modified": iso(m)}
                                   for k, s, t, f, m in CLOSED]}))
else:
    sys.exit("demo cmux: only ping, current and vault sessions")
