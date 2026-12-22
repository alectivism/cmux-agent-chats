#!/usr/bin/env python3
"""Agent Chats for cmux: start, find and message coding-agent chats in cmux from Alfred.

Alfred runs this file with /usr/bin/python3 (Python 3.9, standard library only).

Modes (argv[1]):
  new <query>     Script Filter for the new-chat keyword: one row per project folder for the note
  chats <query>   Script Filter for the chat keyword: open and recent chats; "@<id> <message>" sends
  both <query>    Script Filter for the cmux keyword: chats and folders together
  act             runs the row Alfred picked; the row's variables say what to do
  refresh         rebuilds the cached list of recent chats (started in the background by `chats`)

Everything goes through the cmux command-line tool: `cmux current` (chats open in tabs), `cmux vault
sessions` (recent chats), `cmux tree` (which terminal a tab is), `cmux send` / `cmux paste` (messages)
and `cmux new-surface` / `cmux new-workspace` (new tabs). Nothing is sent over the network.
"""
import calendar
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HOME = os.path.expanduser("~")
ENV = os.environ
CACHE = ENV.get("alfred_workflow_cache") or os.path.join(HOME, "Library", "Caches", "agent-chats-for-cmux")
VAULT_CACHE = os.path.join(CACHE, "recent-chats.json")
SEEN_CACHE = os.path.join(CACHE, "seen-chats.json")  # chats seen open, so one closed a moment ago is still listed
SEEN_DAYS = 30
VAULT_MAX_AGE = 60  # seconds before the recent-chat list is rebuilt in the background
VAULT_LIMIT = 100
CMUX_BUNDLE = "com.cmuxterm.app"
CMUX_URL = "https://cmux.com"
CMUX_CANDIDATES = ("/Applications/cmux.app/Contents/Resources/bin/cmux",
                   os.path.join(HOME, "Applications", "cmux.app", "Contents", "Resources", "bin", "cmux"),
                   "/opt/homebrew/bin/cmux", "/usr/local/bin/cmux")
TIMEOUT = 20
TEMP_DIRS = ("/private/tmp/", "/tmp/", "/private/var/folders/", "/var/folders/")
SESSION_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{7,79}")

# How each agent starts a chat, resumes one, and takes an opening message. "kinds" are the names cmux uses.
AGENTS = {
    "claude": {"label": "Claude Code", "bin": "claude", "kinds": ("claude",), "args_var": "claude_args",
               "install": "https://code.claude.com/docs/en/overview",
               "prompt": lambda msg: ["--", msg], "resume": lambda sid: ["--resume", sid]},
    "codex": {"label": "Codex", "bin": "codex", "kinds": ("codex",), "args_var": "codex_args",
              "install": "https://github.com/openai/codex",
              "prompt": lambda msg: ["--", msg], "resume": lambda sid: ["resume", sid]},
    "agy": {"label": "Antigravity", "bin": "agy", "kinds": ("antigravity", "agy"), "args_var": "agy_args",
            "install": "https://antigravity.google",
            "prompt": lambda msg: ["-i", msg], "resume": lambda sid: ["--conversation", sid]},
    "grok": {"label": "Grok", "bin": "grok", "kinds": ("grok",), "args_var": "grok_args",
             "install": "https://grok.com/product/build",
             "prompt": lambda msg: ["--", msg], "resume": lambda sid: ["-r", sid]},
}
# Models a note can name. Claude Code takes the name itself as an alias for the latest version; Codex names are looked up
# in the model list Codex keeps (codex_models). The efforts are the ones each Claude model offers.
CLAUDE_MODELS = {"opus": ("low", "medium", "high", "xhigh", "max"), "fable": ("low", "medium", "high", "xhigh", "max"),
                 "sonnet": ("low", "medium", "high", "xhigh"), "haiku": ("low", "medium", "high")}
CODEX_FAMILIES = ("astra", "sol", "terra", "luna")
EFFORT_SCALE = ("low", "medium", "high", "xhigh", "max", "ultra")  # least to most thinking
# Efforts offered when the note names no model. Antigravity isn't here: its efforts are part of its model names.
AGENT_EFFORTS = {"claude": EFFORT_SCALE[:5], "codex": EFFORT_SCALE[:4], "grok": EFFORT_SCALE[:4]}
KIND_TO_AGENT = {k: a for a, spec in AGENTS.items() for k in spec["kinds"]}
# The modifier keys of a new-chat row, each starting one agent.
MODS = (("cmd", "claude"), ("alt", "codex"), ("ctrl", "agy"), ("shift", "grok"))
STATE_WORDS = {"working": "working", "running": "working", "busy": "working", "needs_input": "needs you",
               "waiting": "needs you", "permission": "needs you", "idle": "idle"}


class CmuxError(Exception):
    """cmux is missing, closed, or refuses Alfred. `kind` is missing, closed, denied or other."""

    def __init__(self, kind, detail=""):
        super().__init__(detail or kind)
        self.kind = kind


# ---------- small helpers

def short(text, n=60):
    text = " ".join(re.sub(r"</?[A-Za-z_][\w-]*(?: [^>]*)?>|[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]", " ", text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def tilde(path):
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path


def slug(path):
    return re.sub(r"\s+", "-", os.path.basename(path.rstrip("/")) or path).lower()


def ago(ts):
    d = time.time() - ts
    if d < 90:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)}m ago"
    if d < 86400:
        return f"{int(d // 3600)}h ago"
    if d < 7 * 86400:
        return f"{int(d // 86400)}d ago"
    return time.strftime("%d %b", time.localtime(ts))


def iso_ts(text):
    """Seconds since 1970 for cmux's UTC times ("2026-12-17T22:24:08Z")."""
    try:
        return calendar.timegm(time.strptime((text or "")[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def clean_message(text):
    """One line of text to type into a chat: no control characters."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]", " ", text or "").strip()


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def setting(name, default=""):
    value = ENV.get(name, "")
    return value.strip() if value and value.strip() else default


# ---------- cmux

def cmux_path():
    """The cmux CLI. A `cmux_path` workflow variable overrides the usual places, for cmux installed elsewhere."""
    custom = os.path.expanduser(setting("cmux_path"))
    if custom:
        return custom if os.access(custom, os.X_OK) else ""
    for p in CMUX_CANDIDATES:
        if os.access(p, os.X_OK):
            return p
    return shutil.which("cmux") or ""


def cmux(*args, timeout=TIMEOUT, check=True):
    """Run the cmux CLI. With `check`, a failure raises CmuxError naming why."""
    exe = cmux_path()
    if not exe:
        raise CmuxError("missing")
    env = {k: v for k, v in ENV.items() if not k.startswith("CMUX_")}
    try:
        res = subprocess.run([exe, *args], capture_output=True, text=True, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise CmuxError("other", "cmux did not answer in time")
    if check and res.returncode:
        raise CmuxError(*classify((res.stderr or res.stdout).strip()))
    return res


def classify(err):
    low = err.lower()
    if "access denied" in low:
        return "denied", err
    if "socket not found" in low or "failed to connect" in low or "not running" in low:
        return "closed", err
    if "unknown command" in low:
        return "old", err
    return "other", err or "cmux failed"


def cmux_json(*args, timeout=TIMEOUT):
    try:
        return json.loads(cmux(*args, timeout=timeout).stdout or "{}")
    except ValueError:
        raise CmuxError("other", "cmux answered with something that is not JSON")


def start_cmux(wait=20):
    """Open cmux if it isn't running and wait until it answers."""
    try:
        cmux("ping", timeout=5)
        return
    except CmuxError as e:
        if e.kind != "closed":
            raise
    subprocess.run(["open", "-b", CMUX_BUNDLE], capture_output=True)
    end = time.time() + wait
    while time.time() < end:
        time.sleep(0.5)
        try:
            cmux("ping", timeout=5)
            return
        except CmuxError as e:
            if e.kind != "closed":
                raise
    raise CmuxError("closed", "cmux did not start within 20 seconds")


def error_item(e):
    if e.kind == "missing":
        return {"title": "cmux is not installed", "subtitle": f"↩ Open {CMUX_URL} to download it", "arg": "url",
                "variables": {"action": "url", "url": CMUX_URL}, "valid": True}
    if e.kind == "denied":
        return {"title": "cmux does not let Alfred control it yet",
                "subtitle": "In cmux: Settings → Automation → Socket Control Mode → Automation  ·  ↩ open cmux",
                "arg": "open", "variables": {"action": "open_cmux"}, "valid": True}
    if e.kind == "closed":
        return {"title": "cmux is not running", "subtitle": "↩ Open cmux, then try again", "arg": "open",
                "variables": {"action": "open_cmux"}, "valid": True}
    if e.kind == "old":
        return {"title": "This cmux is too old for Agent Chats", "subtitle": "Update cmux to 0.65 or newer, then try again",
                "valid": False}
    return {"title": "cmux gave an error", "subtitle": short(str(e), 120), "valid": False}


# ---------- agents

def agent_args(agent):
    """The extra arguments set for an agent in the Workflow Configuration. Raises ValueError on bad quoting."""
    return shlex.split(setting(AGENTS[agent]["args_var"]))


def enabled_agents():
    """The agents turned on in the Workflow Configuration (all four unless some are unchecked)."""
    return [a for a in AGENTS if setting(f"use_{a}", "1").lower() not in ("0", "false", "no")]


def default_agent():
    """The agent ↩ starts: the configured default if it is turned on, else the first agent that is."""
    on = enabled_agents()
    a = setting("default_agent", "claude")
    return a if a in on else (on[0] if on else "")


# ---------- a model and effort named in the note

FAMILY = r"(?P<model>" + "|".join((*CLAUDE_MODELS, *CODEX_FAMILIES)) + r")(?![\w-]|\.\w)"
LEVEL = r"(?P<effort>extra\s+high|x-high|maximum|" + "|".join(EFFORT_SCALE) + r")(?![\w-]|\.\w)"
NAMED = FAMILY + rf"(?:\s+(?:(?:at|with|on)\s+)?{LEVEL}(?:\s+effort\b)?)?"
LEADING = re.compile(rf"\s*{NAMED}", re.I)
# Names that start a note as a plain word ("sonnet fix the login bug"). Sol, Terra and Luna are too common for that:
# they need a colon, an effort or "use".
BARE = ("opus", "sonnet", "haiku", "fable", "astra")
# What follows a leading name when the note is about that model instead ("sonnet keeps crashing", "Opus 5.6 pricing").
SUBJECT = re.compile(
    r"\s*(?:$|[^\w\s,]|,?\s*(?:\d|(?:" + "|".join((*CLAUDE_MODELS, *CODEX_FAMILIES)) + r"|and|or|vs|versus|about|magnum|for|in|on|at|as|to|from|of|with|"
    r"are|had|did|can't|won't|isn't|doesn't|will|would|should|just|still|never|model|usage|quota|limit|api|version|effort)\b|"
    r"(?!(?:this|process|discuss|address|assess|focus)\b)\w+s\b|\w{3,}(?:ing|ed)\b))", re.I)
TARGET = r"(?:\s+(?:for|on)\s+this(?:\s+(?:one|chat|task))?)?(?:\s+please)?\s*"
START = r"\s*(?:(?:and|then|but|please)\s+)*"
USE = r"(?:use|switch\s+to|run\s+(?:it|this|this\s+one|this\s+chat)\s+(?:on|with))\s+"
OPENING = re.compile(rf"\s*(?:please\s+)?{USE}{NAMED}\s+(?:and|to)\s", re.I)  # "use sonnet to fix the login bug"
USE_MODEL = re.compile(START + USE + NAMED + TARGET, re.I)
USE_EFFORT = re.compile(START + rf"(?:(?:use|at|with|run\s+(?:it|this)\s+(?:at|with))\s+{LEVEL}\s+effort{TARGET}|"
                        + LEVEL.replace("<effort>", "<plain>") + r"\s+effort\s+(?:is\s+(?:fine|enough|ok|okay)|please|for\s+this)\s*)", re.I)


def read_choice(note):
    """(model name, effort) the note asks for, "" for each it doesn't. Only a name at the very start or a clause that is
    an instruction by itself counts, so a note that merely mentions a model keeps the normal launch."""
    level = lambda text: {"x-high": "xhigh", "extra high": "xhigh", "maximum": "max"}.get(" ".join((text or "").lower().split()), (text or "").lower())
    m = LEADING.match(note)
    if m and (note[m.end():].lstrip().startswith(":")
              or not SUBJECT.match(note, m.end()) and (m["effort"] or m["model"].lower() in BARE)):
        return m["model"].lower(), level(m["effort"])
    model = effort = ""
    m = OPENING.match(note)
    if m:
        model, effort = m["model"].lower(), level(m["effort"])
    for clause in re.finditer(r"([^.!?;,()\n]+)([.!?;,()\n]|$)", note):
        if clause[2] == "?":
            continue
        m = USE_MODEL.fullmatch(clause[1])
        if m and not model:
            model, effort = m["model"].lower(), effort or level(m["effort"])
        m = USE_EFFORT.fullmatch(clause[1])
        if m and not effort:
            effort = level(m["effort"] or m["plain"])
    return model, effort


def codex_models():
    """{name: (newest model id, efforts)} from the model list Codex keeps in ~/.codex. Empty when there is none."""
    found = {}
    data = load_json(os.path.join(ENV.get("CODEX_HOME") or os.path.join(HOME, ".codex"), "models_cache.json"), {})
    for m in (data.get("models") if isinstance(data, dict) else None) or []:
        hit = re.fullmatch(r"gpt-(\d+(?:\.\d+)*)-(" + "|".join(CODEX_FAMILIES) + ")", str(m.get("slug")))
        if not hit or m.get("visibility") != "list":
            continue
        version = tuple(int(x) for x in hit[1].split("."))
        if hit[2] not in found or version > found[hit[2]][0]:
            found[hit[2]] = (version, m["slug"], [e.get("effort") for e in m.get("supported_reasoning_levels") or []])
    return {name: (slug, efforts) for name, (_, slug, efforts) in found.items()}


def fit(effort, offered):
    """The effort if the model offers it, else the nearest one below, else its lowest. "" when it offers none."""
    known = [e for e in EFFORT_SCALE if e in offered]
    if not effort or not known:
        return ""
    below = [e for e in known if EFFORT_SCALE.index(e) <= EFFORT_SCALE.index(effort)]
    return below[-1] if below else known[0]


def launch_choice(note, picked=""):
    """(agent, model, effort) for a new chat. A named model brings its agent along, unless a modifier key `picked` another one
    or its agent is off: then the model is ignored. The effort is fitted to what will run."""
    name, effort = read_choice(note)
    agent, model = picked or default_agent(), ""
    offered = AGENT_EFFORTS.get(agent, ())
    if name:
        runs_on = "claude" if name in CLAUDE_MODELS else "codex"
        found, efforts = (name, CLAUDE_MODELS[name]) if runs_on == "claude" else codex_models().get(name, ("", ()))
        if found and runs_on in enabled_agents() and picked in ("", runs_on):
            agent, model, offered = runs_on, found, efforts
    return agent, model, fit(effort, offered)


def without(args, flags, key):
    """`args` without these flags and their values, or a `-c key=...` (Codex config) of the same setting."""
    out, i = [], 0
    is_key = lambda text: text.split("=", 1)[0].strip() == key
    while i < len(args):
        a, following = args[i], args[i + 1] if i + 1 < len(args) else ""
        if a in flags or a in ("-c", "--config") and is_key(following):
            i += 2
            continue
        joined = a.startswith(tuple(f + "=" for f in flags if f.startswith("--"))) or a.startswith("--config=") and is_key(a[9:])
        if not joined:
            out.append(a)
        i += 1
    return out


_found = {}


def find_agent(name):
    if name not in _found:
        _found[name] = _find_agent(name)
    return _found[name]


def _find_agent(name):
    """Where an agent's program is, looking past cmux's own wrappers. "" when not found (Alfred's PATH is short)."""
    dirs = [d for d in ENV.get("PATH", "").split(":") if d]
    dirs += [os.path.join(HOME, d) for d in (".local/bin", ".npm-global/bin", ".bun/bin", ".volta/bin", ".claude/local", ".grok/bin", ".cargo/bin")]
    dirs += ["/opt/homebrew/bin", "/usr/local/bin"]
    nvm = os.path.join(HOME, ".nvm", "versions", "node")
    if os.path.isdir(nvm):
        dirs += [os.path.join(nvm, v, "bin") for v in sorted(os.listdir(nvm), reverse=True)]
    for d in dirs:
        if "cmux.app/" in d or "/.cmuxterm/" in d:
            continue
        p = os.path.join(d, name)
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return ""


LAUNCHER = """#!/bin/sh
# Written by Agent Chats for cmux to start one chat, then deleted.
rm -f -- "$0"
set -f
real=""
old_ifs=$IFS; IFS=:
for d in $PATH; do
  case "$d" in */cmux.app/*|*/.cmuxterm/*) continue ;; esac
  if [ -x "$d/{bin}" ]; then real="$d/{bin}"; break; fi
done
IFS=$old_ifs
if [ -z "$real" ]; then
  printf '%s\\n' "Agent Chats: {label} ({bin}) is not installed or not on your PATH." "Install it from {install} and try again."
  exit 127
fi
# Run it by name, not by the path found above: inside cmux the name goes through cmux's own wrapper, which
# reports the chat's state to the sidebar. The loop above only proves the real program exists.
exec {command}
"""


def launcher(agent, argv):
    """Write a one-use shell script that checks the agent is installed, then runs it. Returns the command for the tab.
    The note and arguments are inside the script, each quoted, so no shell ever reads them as code."""
    spec = AGENTS[agent]
    folder = os.path.join(CACHE, "launch")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for old in os.listdir(folder):  # scripts whose tab never ran still hold a note: keep them an hour at most
        p = os.path.join(folder, old)
        try:
            if old.startswith("chat-") and time.time() - os.path.getmtime(p) > 3600:
                os.remove(p)
        except OSError:
            pass
    fd, path = tempfile.mkstemp(dir=folder, prefix="chat-", suffix=".sh")
    body = LAUNCHER.replace("{bin}", spec["bin"]).replace("{label}", spec["label"]).replace("{install}", spec["install"])
    body = body.replace("{command}", " ".join(shlex.quote(a) for a in [spec["bin"], *argv]))
    with os.fdopen(fd, "w") as f:
        f.write(body)
    return "/bin/sh " + shlex.quote(path)


def new_chat_argv(agent, note, title="", model="", effort=""):
    argv = agent_args(agent)
    # What the note asks for replaces the same setting in the configured arguments; codex refuses --model twice.
    if model:
        argv = without(argv, ("--model", "-m"), "model")
    if effort:
        argv = without(argv, ("--effort", "--reasoning-effort"), "model_reasoning_effort")
    if agent == "claude" and title:
        argv += ["--name", title]
    if model:
        argv += ["--model", model]
    if effort:
        argv += ["-c", f'model_reasoning_effort="{effort}"'] if agent == "codex" else ["--effort", effort]
    return argv + (AGENTS[agent]["prompt"](note) if note else [])


def resume_argv(agent, sid, msg=""):
    """Resume a chat, with a first message when one is given. Codex takes both as positionals after `--`."""
    argv = agent_args(agent)
    if agent == "codex":
        return argv + ["resume", "--", sid] + ([msg] if msg else [])
    argv += AGENTS[agent]["resume"](sid)
    if msg:
        argv += ["-i", msg] if agent == "agy" else ["--", msg]
    return argv


# ---------- folders

def project_folders():
    """The folders new chats can open in: the Projects folder's subfolders plus the extra folders, existing ones only."""
    out, seen = [], set()

    def add(path):
        path = os.path.realpath(os.path.expanduser(path.strip()))
        if path and path not in seen and os.path.isdir(path):
            seen.add(path)
            out.append(path)

    parent = os.path.expanduser(setting("projects_folder"))
    if parent and os.path.isdir(parent):
        try:
            for e in sorted(os.scandir(parent), key=lambda e: e.name.lower()):
                if e.is_dir() and not e.name.startswith("."):
                    add(e.path)
        except OSError:
            pass
    for line in setting("extra_folders").splitlines():
        if line.strip():
            add(line)
    return out


def ranked_folders(rows):
    """Folders, most recently used by a chat first."""
    last = {}
    for r in rows:
        last[r["cwd"]] = max(last.get(r["cwd"], 0), r["ts"])
    folders = project_folders()
    return sorted(folders, key=lambda d: (-last.get(d, 0), slug(d)))


def owner(cwd, folders):
    """The configured folder a path is in (the deepest one), else the path itself."""
    hits = [f for f in folders if cwd == f or cwd.startswith(f + "/")]
    return max(hits, key=len) if hits else cwd


# ---------- chats

def open_chats(items=None):
    """Chats open in a cmux tab now, by session id, from `cmux current`."""
    items = items if items is not None else cmux_json("current", "--json", "--limit", "200").get("items", [])
    out = {}
    for it in items:
        if it.get("kind") != "terminal" or not it.get("projections"):
            continue
        agents = [a for a in it.get("agents") or [] if a.get("state") != "ended" and a.get("kind") in KIND_TO_AGENT]
        if not agents:
            continue
        a = max(agents, key=lambda a: a.get("last_activity_at") or "")
        p = it["projections"][0]
        sid = a.get("session_id") or ""
        if not SESSION_ID.fullmatch(sid):
            continue
        out[sid] = {"key": f"{KIND_TO_AGENT[a['kind']]}:{sid}", "agent": KIND_TO_AGENT[a["kind"]], "id": sid,
                    "title": it.get("label") or "Untitled chat", "cwd": it.get("cwd") or "",
                    "ts": iso_ts(a.get("last_activity_at")), "state": a.get("state") or "",
                    "surface": p.get("panel_id") or "", "workspace": p.get("workspace_id") or ""}
    return out


def vault_rows(data, folders=()):
    """Recent chats from `cmux vault sessions`. Chats in temporary folders (scripted, headless runs) are left out
    unless the folder is one of the configured project folders."""
    rows = []
    for s in data.get("sessions") or []:
        agent, sid, cwd = KIND_TO_AGENT.get(s.get("agent")), s.get("session_id") or "", s.get("cwd") or ""
        if not agent or not SESSION_ID.fullmatch(sid) or not cwd:
            continue
        real = os.path.realpath(cwd)
        if cwd.startswith(TEMP_DIRS) and not any(real == f or real.startswith(f + "/") for f in folders):
            continue
        title = short(s.get("title") or "", 80)
        rows.append({"key": f"{agent}:{sid}", "agent": agent, "id": sid, "cwd": cwd,
                     "title": title if title and not title.startswith("/") else "Untitled chat",
                     "ts": iso_ts(s.get("modified") or s.get("created"))})
    return rows


def refresh_vault():
    data = cmux_json("vault", "sessions", "--limit", str(VAULT_LIMIT), "--json", timeout=60)
    save_json(VAULT_CACHE, {"at": time.time(), "rows": vault_rows(data, project_folders())})


def recent_chats():
    """(rows from the cache, whether a refresh is running). Starts a background refresh when the cache is old."""
    cached = load_json(VAULT_CACHE, {})
    stale = time.time() - cached.get("at", 0) > VAULT_MAX_AGE
    lock = os.path.join(CACHE, "refresh.lock")
    running = os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 90
    if stale and not running:
        os.makedirs(CACHE, mode=0o700, exist_ok=True)
        open(lock, "w").close()
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "refresh"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        running = True
    return cached.get("rows", []), running and stale


def remember(live):
    """Keep the chats open now in a small list, so a chat closed before cmux's own index has it can still be resumed."""
    seen = load_json(SEEN_CACHE, {})
    cutoff = time.time() - SEEN_DAYS * 86400
    fresh = {lv["key"]: {k: lv[k] for k in ("key", "agent", "id", "title", "cwd", "ts")} for lv in live.values() if lv["cwd"]}
    merged = {k: v for k, v in seen.items() if v.get("ts", 0) > cutoff}
    merged.update(fresh)
    if fresh and merged != seen:
        save_json(SEEN_CACHE, merged)
    return list(merged.values())


def all_chats():
    """(chats newest first, open ones marked with their tab, still loading)."""
    live = open_chats()
    rows, loading = recent_chats()
    by_key = {}
    for r in remember(live) + rows:
        if r["key"] not in by_key or r.get("ts", 0) > by_key[r["key"]].get("ts", 0):
            by_key[r["key"]] = dict(r)
    for sid, lv in live.items():
        r = by_key.setdefault(lv["key"], dict(lv))
        r["live"] = lv
        r["ts"] = max(r.get("ts", 0), lv["ts"])
        r["title"] = lv["title"] if lv["title"] != "Untitled chat" else r["title"]
        r["cwd"] = r.get("cwd") or lv["cwd"]
    return sorted(by_key.values(), key=lambda r: -r["ts"]), loading


def find_chat(handle, rows):
    """The one chat whose session ID starts with `handle` (8 characters at least), else None."""
    handle = handle.split(":", 1)[-1]
    hits = [r for r in rows if r["id"].startswith(handle)] if len(handle) >= 8 else []
    return hits[0] if len(hits) == 1 else None


# ---------- Alfred rows

def label(agent):
    return AGENTS[agent]["label"]


def new_row(title, sub, folder, note):
    """A row that starts a chat in `folder`. ↩ uses the default agent, or the one whose model the note names; the modifiers
    pick an agent. The subtitles show the model and effort that will be used when the note names them."""
    on = enabled_agents()

    def start(picked=""):
        agent, model, effort = launch_choice(note, picked)
        extra = ", ".join(x for x in (model, effort and f"{effort} effort") if x)
        return agent, label(agent) + (f" ({extra})" if extra else ""), \
            {"action": "new", "agent": agent, "folder": folder, "note": note, "model": model, "effort": effort}

    def mod(a):
        if a not in on:
            return {"subtitle": f"{label(a)} is turned off in the Workflow Configuration", "valid": False}
        _, name, variables = start(a)
        found = "" if find_agent(AGENTS[a]["bin"]) else f" ({AGENTS[a]['bin']} not found: the tab will say how to install it)"
        return {"subtitle": f"Start it in {name}{found}", "arg": "new", "variables": variables}

    d, name, variables = start()
    keys = "  ·  ".join([f"↩ {name}"] + [f"{sym} {label(a)}" for (_, a), sym in zip(MODS, "⌘⌥⌃⇧") if a != d and a in on])
    return {"uid": f"new:{folder}", "title": title, "subtitle": f"{sub}  ·  {keys}" if sub else keys, "arg": "new",
            "variables": variables, "autocomplete": f"{slug(folder)} " + (note if note else ""),
            "mods": {m: mod(a) for m, a in MODS}, "text": {"copy": folder, "largetype": note or folder}}


NO_AGENTS = {"title": "Turn on at least one agent",
             "subtitle": "Alfred Preferences, Workflows, Agent Chats for cmux, Configure Workflow, Agents", "valid": False}


def new_items(query, rows=()):
    if not enabled_agents():
        return [NO_AGENTS]
    folders = ranked_folders(rows)
    if not folders:
        return [{"title": "Choose your projects folder first",
                 "subtitle": "Alfred Preferences, Workflows, Agent Chats for cmux, Configure Workflow", "valid": False}]
    q = query.strip()
    first, _, rest = q.partition(" ")
    named = [f for f in folders if slug(f) == first.lower()]
    if named and (rest.strip() or query.endswith(" ")):
        f = named[0]
        note = rest.strip()
        if note:
            return [new_row(f"New chat in {slug(f)}: “{short(note, 70)}”", tilde(f), f, note)]
        return [new_row(f"New chat in {slug(f)}", f"{tilde(f)}  ·  keep typing to add an opening message", f, "")]
    if not q:
        return [new_row(f"New chat in {slug(f)}", tilde(f), f, "") for f in folders[:30]]
    prefix = [f for f in folders if slug(f).startswith(first.lower())]
    if " " not in q and prefix:
        rows_ = [new_row(f"New chat in {slug(f)}", f"{tilde(f)}  ·  ⇥ to pick it, then type your message", f, "") for f in prefix[:9]]
        return rows_ + [new_row(f"“{short(q, 60)}” in {slug(f)}", tilde(f), f, q) for f in folders if f not in prefix][:9]
    return [new_row(f"“{short(q, 60)}” in {slug(f)}", tilde(f), f, q) for f in folders[:12]]


def state_text(r):
    lv = r.get("live")
    if not lv:
        return ""
    return "● " + STATE_WORDS.get(lv["state"], "open") + " in cmux"


def chat_row(r, hint=""):
    sub = "  ·  ".join(x for x in (state_text(r), tilde(r["cwd"]), label(r["agent"]), ago(r["ts"]), hint) if x)
    var = lambda action: {"action": action, "chat": r["key"], "agent": r["agent"], "session": r["id"], "folder": r["cwd"]}
    return {"uid": r["key"], "title": r["title"], "subtitle": sub, "arg": r["key"], "variables": var("open"),
            "autocomplete": f"@{r['id'][:8]} ", "text": {"copy": r["id"], "largetype": r["title"]},
            "mods": {"cmd": {"subtitle": "Copy the session ID", "arg": r["key"], "variables": var("copy_id")},
                     "ctrl": {"subtitle": f"Reveal {tilde(r['cwd'])} in Finder", "arg": r["key"], "variables": var("reveal")},
                     "alt": {"subtitle": "⇥ then type to send this chat a message", "valid": False}}}


def send_row(r, msg):
    if r.get("live"):
        sub = f"to {short(r['title'], 40)}  ·  {tilde(r['cwd'])}  ·  {state_text(r)}  ·  ⌘↩ send and switch to it"
    else:
        sub = f"to {short(r['title'], 40)}  ·  not open: ↩ resumes it in a new cmux tab with this message"
    var = lambda action: {"action": action, "chat": r["key"], "agent": r["agent"], "session": r["id"], "folder": r["cwd"], "message": msg}
    return {"uid": "send:" + r["key"], "title": f"Send “{short(msg, 70)}”", "subtitle": sub,
            "arg": r["key"], "variables": var("send"),
            "mods": {"cmd": {"subtitle": f"Send to {short(r['title'], 40)} and switch to it", "arg": r["key"], "variables": var("send_open")}}}


def chat_items(query, rows):
    q = query.lstrip()
    if q.startswith("@"):
        handle, _, msg = q[1:].partition(" ")
        r = find_chat(handle, rows)
        if not r:
            return [{"title": f"No single chat starts with @{handle}",
                     "subtitle": "Press ⇥ on a chat to fill in its ID, or clear the query to list recent chats", "valid": False}]
        msg = clean_message(msg)
        return [send_row(r, msg)] if msg else [chat_row(r, "type your message, then ↩")]
    words = q.lower().split()
    text = lambda r: " ".join((r["title"], tilde(r["cwd"]), label(r["agent"]), r["id"])).lower()
    hits = [r for r in rows if all(w in text(r) for w in words)]
    if not hits:
        return [{"title": f"No chat matches “{q}”" if q else "No chats yet",
                 "subtitle": "Start one with the new-chat keyword", "valid": False}]
    return [chat_row(r) for r in hits[:40]]


def both_items(query, rows):
    """The cmux keyword: chats and folders in one list. "@<id> msg" messages a chat, "<folder> msg" starts one there."""
    q = query.lstrip()
    if q.startswith("@"):
        return chat_items(q, rows)
    first, _, rest = q.partition(" ")
    if first and any(slug(f) == first.lower() for f in project_folders()) and (rest.strip() or query.endswith(" ")):
        return new_items(query, rows)
    if not q:
        opener = {"title": "Open cmux", "subtitle": "Below: your recent chats, then a new chat in each folder", "arg": "open",
                  "variables": {"action": "open_cmux"}, "valid": True, "uid": "open-cmux"}
        chats = [chat_row(r) for r in rows[:8]]
        return [opener] + chats + new_items("", rows)[:12]
    words = q.lower().split()
    text = lambda r: " ".join((r["title"], tilde(r["cwd"]), label(r["agent"]), r["id"])).lower()
    hits = [chat_row(r) for r in rows if all(w in text(r) for w in words)][:12]
    return hits + new_items(query, rows)[:6]


def script_filter(mode, query):
    out = {"items": [], "skipknowledge": True}
    try:
        if mode == "new":
            rows, _ = recent_chats()
            out["items"] = new_items(query, rows + list(load_json(SEEN_CACHE, {}).values()))
            if not cmux_path():
                out["items"] = [error_item(CmuxError("missing"))] + out["items"]
        elif mode == "both":
            if not enabled_agents():
                return {"items": [NO_AGENTS], "skipknowledge": True}
            rows, loading = all_chats()
            rows = [r for r in rows if r["agent"] in enabled_agents()]
            out["items"] = both_items(query, rows)
            if loading:
                out["rerun"] = 1
        else:
            if not enabled_agents():
                return {"items": [NO_AGENTS], "skipknowledge": True}
            rows, loading = all_chats()
            rows = [r for r in rows if r["agent"] in enabled_agents()]
            out["items"] = chat_items(query, rows)
            if loading:
                out["rerun"] = 1
                if not rows:
                    out["items"] = [{"title": "Reading your recent chats…", "subtitle": "cmux is building the list", "valid": False}]
    except CmuxError as e:
        out["items"] = [error_item(e)]
    return out


# ---------- actions

def placement(folder):
    """The workspace (sidebar item) for a new tab in `folder`, or "" for a new one."""
    if setting("tab_placement", "folder") != "folder":
        return ""
    folders = project_folders()
    target = owner(folder, folders)
    counts = {}
    for it in cmux_json("current", "--json", "--limit", "200").get("items", []):
        p = (it.get("projections") or [{}])[0]
        ws, cwd = p.get("workspace_id"), it.get("cwd")
        if it.get("kind") == "terminal" and ws and cwd:
            counts.setdefault(ws, []).append(owner(cwd, folders))
    best, best_n = "", 0
    for ws, owners in counts.items():
        top = max(set(owners), key=owners.count)
        if top == target and owners.count(target) > best_n:
            best, best_n = ws, owners.count(target)
    return best


def focus(workspace, surface):
    """Show a tab in cmux, unless the Workflow Configuration says to stay in the background. Returns whether it did."""
    if setting("focus_cmux", "1") in ("0", "false"):
        return False
    if workspace:
        cmux("select-workspace", "--workspace", workspace, check=False)
    if surface:
        cmux("rpc", "surface.focus", json.dumps({"surface_id": surface}), check=False)
    subprocess.run(["open", "-b", CMUX_BUNDLE], capture_output=True)
    return True


def open_tab(folder, agent, argv, title=""):
    """Start the agent with `argv` in a new cmux tab in `folder`. Returns (workspace, surface).
    The launcher script is written only once cmux answers, and removed again if the tab can't be opened."""
    start_cmux()
    ws = placement(folder)
    command = launcher(agent, argv)
    script = shlex.split(command)[1]
    try:
        if ws:
            res = cmux("new-surface", f"--workspace={ws}", f"--working-directory={folder}", f"--command={command}", "--focus=false")
        else:
            name = (os.path.basename(folder) or folder).lstrip("-") or "chat"
            res = cmux("new-workspace", f"--name={name}", f"--cwd={folder}", f"--command={command}", "--focus=false")
            m = re.search(r"workspace:\d+", res.stdout)
            ws = m[0] if m else ""
    except CmuxError:
        try:
            os.remove(script)
        except OSError:
            pass
        raise
    m = re.search(r"surface:\d+", res.stdout)
    surface = m[0] if m else ""
    if not surface and ws:
        tabs = cmux_json("rpc", "surface.list", json.dumps({"workspace_id": ws})).get("surfaces", [])
        surface = tabs[-1]["ref"] if tabs else ""
    if title and surface:
        cmux("rename-tab", "--surface", surface, "--workspace", ws, "--", title, check=False)
    focus(ws, surface)
    return ws, surface


def chat_title(note):
    """A tab title from the first words of the note. Leading dashes go, so no program reads it as an option."""
    words = " ".join(clean_message(note).lstrip("-").split()).split(" ")
    return " ".join(words[:6])[:48].strip()


def do_new(agent, folder, note, model="", effort=""):
    if agent not in enabled_agents():
        return "That agent is turned off in the Workflow Configuration"
    if not os.path.isdir(folder):
        return f"That folder no longer exists: {tilde(folder)}"
    note = note.strip()
    title = chat_title(note) if note else ""
    try:
        argv = new_chat_argv(agent, note, title, model, effort)
    except ValueError as e:
        return f"Check the extra arguments for {label(agent)} in the Workflow Configuration: {e}"
    open_tab(folder, agent, argv, "" if agent == "claude" else title)
    return ""


def tty_of(surface):
    """The terminal device of a cmux tab, from `cmux tree`."""
    data = cmux_json("--json", "--id-format", "both", "tree", "--all")
    stack = [data]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            if o.get("type") == "terminal" and surface in (o.get("id"), o.get("ref")):
                return o.get("tty") or ""
            stack.extend(o.values())
        elif isinstance(o, list):
            stack.extend(o)
    return ""


def agent_in_front(tty, agent):
    """Is the agent the program in the foreground of this terminal? Without this check a message could be typed
    into a plain shell after the agent quit, and run as a command."""
    if not re.fullmatch(r"ttys?\d+", tty or ""):
        return False
    out = subprocess.run(["ps", "-t", tty, "-o", "stat=,args="], capture_output=True, text=True).stdout
    names = {"claude": ("claude",), "codex": ("codex",), "agy": ("agy", "antigravity"), "grok": ("grok",)}[agent]
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 2 or "+" not in parts[0]:
            continue
        prog = os.path.basename(parts[1]).lower()
        if prog in ("node", "bun") and len(parts) > 2:  # npm installs run the agent's script under node or bun
            prog = parts[2].lower()
            if any(f"/{n}" in prog or f"{n}-code" in prog or f"/@openai/{n}" in prog for n in names):
                return True
            continue
        if prog.startswith(names):
            return True
    return False


def type_into(surface, msg, agent, tty=""):
    """Send one message to an open chat. Claude Code gets it typed (a paste would be shown as pasted text);
    the others get a paste plus their submit key. cmux refuses when the box holds unsent text or a question is open."""
    if agent == "claude":
        parts = msg.replace("\\", "\\\0").split("\0")  # cmux reads \n, \r and \t in typed text as keys
        for i, part in enumerate(p for p in parts if p):
            force = ["--force"] if i else []
            res = cmux("send", "--surface", surface, *force, "--", part, check=False)
            if res.returncode:
                if i:
                    cmux("send-key", "--surface", surface, "--force", "--", "ctrl+u", check=False)
                return res
        if tty and not agent_in_front(tty, agent):  # the agent quit while the text went in: don't press Enter in a shell
            cmux("send-key", "--surface", surface, "--force", "--", "ctrl+u", check=False)
            return subprocess.CompletedProcess([], 1, "", "the agent quit")
        return cmux("send-key", "--surface", surface, "--force", "--", "enter", check=False)
    return cmux("paste", "--surface", surface, "--submit", "--", msg, check=False)


def do_chat(action, agent, sid, folder, msg=""):
    if agent not in AGENTS or not SESSION_ID.fullmatch(sid or ""):
        return "That chat is no longer in the list"
    if action == "copy_id":
        subprocess.run(["pbcopy"], input=sid, text=True)
        return "Copied the session ID"
    if action == "reveal":
        if not os.path.isabs(folder) or not os.path.isdir(folder):
            return f"That folder no longer exists: {tilde(folder)}"
        subprocess.run(["open", "-R", folder])
        return ""
    start_cmux()
    lv = open_chats().get(sid)
    msg = clean_message(msg)
    if lv:
        if action in ("send", "send_open") and msg:
            tty = tty_of(lv["surface"])
            shown = lambda: " Opened it for you." if focus(lv["workspace"], lv["surface"]) else ""
            if not agent_in_front(tty, agent):
                return f"Not sent: {label(agent)} is not running in that tab any more.{shown()}"
            res = type_into(lv["surface"], msg, agent, tty)
            if res.returncode:
                return f"Not sent: the chat has unsent text or a question open.{shown()}"
            if action == "send_open":
                focus(lv["workspace"], lv["surface"])
            return f"Sent to “{short(lv['title'], 50)}”"
        focus(lv["workspace"], lv["surface"])
        return ""
    if not os.path.isdir(folder):
        return f"The chat's folder no longer exists: {tilde(folder)}"
    try:
        argv = resume_argv(agent, sid, msg if action in ("send", "send_open") else "")
    except ValueError as e:
        return f"Check the extra arguments for {label(agent)} in the Workflow Configuration: {e}"
    open_tab(folder, agent, argv)
    return "Resumed the chat in a new tab with your message" if msg and action.startswith("send") else ""


def act():
    action = ENV.get("action", "")
    try:
        if action == "url":
            url = ENV.get("url", "")
            if url == CMUX_URL:
                subprocess.run(["open", url])
            return ""
        if action == "open_cmux":
            subprocess.run(["open", "-b", CMUX_BUNDLE], capture_output=True)
            return ""
        if action == "new":
            return do_new(ENV.get("agent", ""), ENV.get("folder", ""), ENV.get("note", ""), ENV.get("model", ""), ENV.get("effort", ""))
        return do_chat(action, ENV.get("agent", ""), ENV.get("session", ""), ENV.get("folder", ""), ENV.get("message", ""))
    except CmuxError as e:
        return {"missing": f"cmux is not installed. Download it from {CMUX_URL}.",
                "denied": "cmux does not let Alfred control it yet. In cmux, open Settings → Automation and set Socket Control Mode to Automation.",
                "closed": "cmux is not running, or did not start. Open cmux, then try again.",
                "old": "This cmux is too old for Agent Chats. Update cmux to 0.65 or newer."}.get(e.kind, f"cmux gave an error: {short(str(e), 120)}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    arg = sys.argv[2] if len(sys.argv) > 2 else ""
    if mode in ("new", "chats", "both"):
        print(json.dumps(script_filter(mode, arg)))
    elif mode == "act":
        out = act()
        if out:
            print(out)
    elif mode == "refresh":
        try:
            refresh_vault()
        except CmuxError:
            pass
        finally:
            try:
                os.remove(os.path.join(CACHE, "refresh.lock"))
            except OSError:
                pass
    else:
        sys.exit("usage: agentchats.py new|chats|both <query> | act | refresh")


if __name__ == "__main__":
    main()
