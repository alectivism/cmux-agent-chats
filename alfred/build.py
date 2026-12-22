#!/usr/bin/env python3
"""Build the Agent Chats for cmux workflow.

  python3 alfred/build.py            write alfred/workflow/info.plist and alfred/dist/Agent-Chats-for-cmux-<version>.alfredworkflow
  python3 alfred/build.py --install  also copy the workflow into Alfred's workflows folder (as its own workflow, by bundle id)

The .alfredworkflow is a zip of workflow/ (info.plist, agentchats.py, icon.png, images/). Nothing else is bundled.
"""
import os
import plistlib
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.join(HERE, "workflow")
VERSION = "1.3.0"
BUNDLE = "com.alecfoster.cmux-agent-chats"
NAME = "Agent Chats for cmux"
WEBSITE = "https://github.com/alectivism/cmux-agent-chats"
PY = "/usr/bin/python3 ./agentchats.py"
CMD, ALT, CTRL, SHIFT = 1048576, 524288, 262144, 131072
U = {k: f"A6E47C4A-0000-4000-8000-{i:012d}" for i, k in enumerate(
    ["new", "chats", "act", "notify", "hot_new", "hot_chats", "both", "hot_both"], start=1)}


def script_filter(uid, keyword_var, mode, title, subtext, running):
    return {"uid": uid, "type": "alfred.workflow.input.scriptfilter", "version": 3,
            "config": {"keyword": "{var:%s}" % keyword_var, "argumenttype": 1, "withspace": True, "title": title,
                       "subtext": subtext, "runningsubtext": running, "script": f'{PY} {mode} "$1"',
                       "type": 0, "scriptargtype": 1, "scriptfile": "", "escaping": 0,
                       "alfredfiltersresults": False, "alfredfiltersresultsmatchmode": 0,
                       "argumenttrimmode": 0, "argumenttreatemptyqueryasnil": False,
                       "queuedelaycustom": 3, "queuedelayimmediatelyinitially": True,
                       "queuedelaymode": 0, "queuemode": 2}}


def hotkey(uid):
    return {"uid": uid, "type": "alfred.workflow.trigger.hotkey", "version": 2,
            "config": {"action": 0, "argument": 0, "focusedappvariable": False, "focusedappvariablename": "",
                       "hotkey": 0, "hotmod": 0, "leftcursor": False, "modsmode": 0, "relatedAppsMode": 0}}


def link(dest, mod=0):
    return {"destinationuid": dest, "modifiers": mod, "modifiersubtext": "", "vitoclose": False}


def text(var, label, default, description, required=True):
    return {"type": "textfield", "variable": var, "label": label, "description": description,
            "config": {"default": default, "placeholder": "", "required": required, "trim": True}}


CONFIG = [
    text("new_keyword", "New Chat Keyword", "agent", "Type this, then what you want done."),
    text("chats_keyword", "Search Keyword", "chats", "Type this to find, open or message a chat."),
    text("both_keyword", "Everything Keyword", "cmux", "Chats and folders in one list: pick a chat, or type a folder name and a note to start one."),
    {"type": "filepicker", "variable": "projects_folder", "label": "Projects Folder",
     "description": "Each folder inside it is a project you can start a chat in.",
     "config": {"default": "", "filtermode": 1, "placeholder": "~/Projects", "required": True}},
    {"type": "textarea", "variable": "extra_folders", "label": "More Folders",
     "description": "Other project folders, one path per line.",
     "config": {"default": "", "required": False, "trim": True, "verticalsize": 3}},
    *[{"type": "checkbox", "variable": f"use_{a}", "label": "Agents" if i == 0 else "",
       "description": desc, "config": {"default": True, "required": False, "text": name}}
      for i, (a, name, desc) in enumerate([
          ("claude", "Claude Code", "Uncheck agents you don't use: their keys and chats disappear."),
          ("codex", "Codex", ""), ("agy", "Antigravity (Gemini)", ""), ("grok", "Grok", "")])],
    {"type": "popupbutton", "variable": "default_agent", "label": "Default Agent",
     "description": "Started by ↩. If it is turned off above, ↩ starts the first agent that is on.",
     "config": {"default": "claude", "pairs": [["Claude Code", "claude"], ["Codex", "codex"], ["Antigravity", "agy"], ["Grok", "grok"]]}},
    {"type": "popupbutton", "variable": "tab_placement", "label": "New Tabs Open",
     "description": "Where a new chat's tab goes in the cmux sidebar.",
     "config": {"default": "folder", "pairs": [["With other tabs for the same folder", "folder"], ["In a new sidebar item", "new"]]}},
    {"type": "checkbox", "variable": "focus_cmux", "label": "",
     "description": "Off: new and resumed chats open in the background.",
     "config": {"default": True, "required": False, "text": "Switch to cmux after opening a chat"}},
    text("claude_args", "Claude Code Arguments", "", "Added to every claude command, e.g. --permission-mode plan", False),
    text("codex_args", "Codex Arguments", "", "Added to every codex command, e.g. --model <model name>", False),
    text("agy_args", "Antigravity Arguments", "", "Added to every agy command, e.g. --mode plan", False),
    text("grok_args", "Grok Arguments", "", "Added to every grok command, e.g. --model <model name>", False),
]


def build():
    with open(os.path.join(HERE, "gallery", "readme.md")) as f:
        readme = f.read()
    objects = [
        script_filter(U["new"], "new_keyword", "new", "New agent chat", "Type what you want done, then pick a folder", "…"),
        script_filter(U["chats"], "chats_keyword", "chats", "Search agent chats", "Find, open or message a chat in cmux", "Reading chats…"),
        {"uid": U["act"], "type": "alfred.workflow.action.script", "version": 2,
         "config": {"script": f"{PY} act", "type": 0, "scriptargtype": 1, "scriptfile": "", "concurrently": False, "escaping": 0}},
        {"uid": U["notify"], "type": "alfred.workflow.output.notification", "version": 1,
         "config": {"lastpathcomponent": False, "onlyshowifquerypopulated": True, "removeextension": False,
                    "text": "{query}", "title": NAME}},
        script_filter(U["both"], "both_keyword", "both", "Agent chats in cmux", "Recent chats and new chats in one list", "Reading chats…"),
        hotkey(U["hot_new"]), hotkey(U["hot_chats"]), hotkey(U["hot_both"]),
    ]
    mods = [0, CMD, ALT, CTRL, SHIFT]
    info = {
        "bundleid": BUNDLE, "name": NAME, "createdby": "Alec Foster", "version": VERSION, "webaddress": WEBSITE,
        "description": "Start, find and message Claude Code, Codex, Antigravity and Grok chats in cmux",
        "category": "Productivity", "readme": readme, "objects": objects, "disabled": False,
        "connections": {U["new"]: [link(U["act"], m) for m in mods], U["chats"]: [link(U["act"], m) for m in mods],
                        U["both"]: [link(U["act"], m) for m in mods], U["hot_both"]: [link(U["both"])],
                        U["act"]: [link(U["notify"])], U["hot_new"]: [link(U["new"])], U["hot_chats"]: [link(U["chats"])]},
        "uidata": {U["hot_new"]: {"xpos": 30, "ypos": 40}, U["new"]: {"xpos": 230, "ypos": 40},
                   U["hot_chats"]: {"xpos": 30, "ypos": 220}, U["chats"]: {"xpos": 230, "ypos": 220},
                   U["hot_both"]: {"xpos": 30, "ypos": 400}, U["both"]: {"xpos": 230, "ypos": 400},
                   U["act"]: {"xpos": 480, "ypos": 220}, U["notify"]: {"xpos": 700, "ypos": 220}},
        "userconfigurationconfig": CONFIG, "variablesdontexport": [],
    }
    with open(os.path.join(WF, "info.plist"), "wb") as f:
        plistlib.dump(info, f)
    images = os.path.join(HERE, "gallery", "images")
    if os.path.isdir(images):
        shutil.rmtree(os.path.join(WF, "images"), ignore_errors=True)
        shutil.copytree(images, os.path.join(WF, "images"))
    os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
    out = os.path.join(HERE, "dist", f"Agent-Chats-for-cmux-{VERSION}.alfredworkflow")
    files = ["info.plist", "agentchats.py", "icon.png"] + [os.path.join("images", n) for n in sorted(os.listdir(os.path.join(WF, "images"))) if not n.startswith(".")] \
        if os.path.isdir(os.path.join(WF, "images")) else ["info.plist", "agentchats.py", "icon.png"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(os.path.join(WF, name), name)
    print("built", out)
    return out


def install():
    """Copy into Alfred's workflows folder, replacing only a workflow with this bundle id."""
    prefs = os.path.expanduser("~/Library/Application Support/Alfred/Alfred.alfredpreferences")
    folder = os.path.join(os.path.realpath(prefs), "workflows")
    target = None
    for name in os.listdir(folder):
        p = os.path.join(folder, name, "info.plist")
        try:
            with open(p, "rb") as f:
                if plistlib.load(f).get("bundleid") == BUNDLE:
                    target = os.path.join(folder, name)
        except (OSError, ValueError):
            continue
    target = target or os.path.join(folder, "user.workflow.A6E47C4A-C0DE-4A6E-8C4A-7C4A6E47C4A0")
    os.makedirs(target, exist_ok=True)
    for name in ("info.plist", "agentchats.py", "icon.png"):
        shutil.copy2(os.path.join(WF, name), os.path.join(target, name))
    if os.path.isdir(os.path.join(WF, "images")):
        shutil.rmtree(os.path.join(target, "images"), ignore_errors=True)
        shutil.copytree(os.path.join(WF, "images"), os.path.join(target, "images"))
    print("installed", target)


if __name__ == "__main__":
    build()
    if "--install" in sys.argv:
        install()
