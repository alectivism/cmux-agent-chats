# Agent Chats for cmux

Two optional add-ons for people who run coding agents (Claude Code, Codex, Antigravity `agy`, Grok) in [cmux](https://cmux.com) tabs. Install either one, or both; neither needs the other.

- **[Sidebars](#sidebars):** four custom cmux sidebars that sort your chats by what needs you, by project, or into one compact line per project, plus a details panel for the chat in front of you. Plain JavaScript files that cmux loads; no Alfred needed.
- **[Alfred workflow](#alfred-workflow):** start a chat in a project folder, find an open or closed chat, and message a chat without switching to it, from [Alfred](https://www.alfredapp.com).

## Sidebars

| Sidebar | Where | What it shows |
|---|---|---|
| `chats-inbox` | left | Chats that need you, then running chats, then every project (with [closing lines](#closing-lines), also the chats you can close) |
| `chats-projects` | left | One card per project, in cmux's workspace order, with up to six chats inside (the ones that need you first) |
| `chats-compact` | left | One line per project with live counts and the oldest waiting chat |
| `chat-details` | right panel | The chat in front of you (state, folder, branch), then every chat sorted into lists, then your last prompt, the latest reply, subagents, pull requests and running servers |

`chats-details` is the same details view in the left sidebar; the Inbox / Projects / Compact / This chat bar at the top of each left sidebar switches between them. A project is a folder: every cmux workspace in the same folder counts as one project, named after the folder. Orange means the tab needs you (an agent waiting for input, or output you haven't looked at yet), blue means an agent is working, grey means idle.

### Closing a chat

Every chat in a list has an X. A chat that is [safe to close](#closing-lines) always shows it, and one click closes the tab. On any other chat, and on one whose tab runs a server, the X appears while the pointer is on the row; the first click turns it into a red `Close?` and a second click within five seconds closes the tab. Closing a tab ends the agent in it, as closing it in cmux does, and a project's last chat takes its workspace with it. The conversation itself stays on disk: resume it with your agent's resume command or the [Alfred workflow](#alfred-workflow). `chats-compact` has no list of chats, so no X.

### Closing lines

cmux knows whether an agent is working, not what it said last, so a chat that asked you something looks the same as one that is finished. If your agents end every reply with a fixed line, the sidebars can sort chats by it:

| Last line | List |
|---|---|
| `🔴 You: <what you must do>` | Needs you, longest waiting first |
| `🔴 Running: <what>` | Running |
| `🟢 Safe to close: <why>` | Safe to close, newest first |
| none, or the chat has moved on since the line was read | No status |

This part needs a job on your Mac, which this repo doesn't include, because a sidebar can't read files and agents store their transcripts in different places. The job reads each chat's last reply and rewrites one line in each installed sidebar, `const FEED = null;`, as `const FEED = {"read": 1766600000, "chats": {"<tab UUID>": {"id": "<session id>", "name": "<chat name>", "kind": "asks", "why": "<the line>", "at": 1766599000}}};`. `read` is when the reading began and `at` is when the reply came, both in epoch seconds. `kind` is `prompt`, `asks`, `asked` (a question, while the chat's background agents still run), `stopped`, `stalled`, `running`, `done`, `working` or `unknown`. cmux reloads a sidebar when its file changes and keeps your scroll position. Replace the file in one step (write a copy elsewhere, then rename it), only when something changed.

The sidebar checks each entry against what cmux says now: an agent at work is Running unless its chat has asked you something, and an entry is ignored once its tab has another session, a newer prompt, or a turn that ended after `read`. Without the job, the lists go by cmux's own states.

### Install

Requires cmux 0.65 or newer (tested on 0.65.2) and a POSIX shell. The sidebars read only what cmux reports about its own tabs and call five cmux methods when you click: `workspace.select`, `surface.focus` and `sidebar.custom.select` on a row or the switcher, `surface.close` and `workspace.close` on an X. They need no socket setting and no other software; tapping a pull request or server link opens it in your browser.

Run these in a cmux tab: there the `cmux` command is on your `PATH` and allowed to control cmux. From another terminal, the files still install, and you reload them later from a cmux tab.

```sh
git clone https://github.com/alectivism/cmux-agent-chats.git
cd cmux-agent-chats
sidebars/build.sh            # writes ~/.config/cmux/sidebars/*.js and runs `cmux sidebar reload`
```

Then run `cmux sidebar select chats-inbox`, or right-click the sidebar button beside the window's traffic lights and pick `chats-inbox`. `cmux sidebar open chat-details` opens the details view as a pane; This chat in the left switcher shows the same view. To go back to cmux's own sidebar, right-click the sidebar button and pick Default Workspaces.

| Option | Effect |
|---|---|
| `--dry-run` | Prints what it would write and changes nothing |
| `--force` | Overwrites a same-named sidebar file that this script did not build (otherwise it refuses) |
| `--uninstall` | Removes only the files this script built, then reloads |
| `--no-reload` | Skips `cmux sidebar reload` |
| `CMUX_SIDEBARS_DIR=<dir>` | Writes the files to another folder, for staging or inspection. cmux itself loads only `~/.config/cmux/sidebars`, so pair it with `--no-reload` |

To change a sidebar, edit `sidebars/src/*.js` (`lib.js` holds the shared colours, state logic and switcher) and run `sidebars/build.sh` again; cmux reloads open sidebars. cmux's guide to custom sidebars: https://github.com/manaflow-ai/cmux/blob/main/docs/custom-sidebars.md

### Known limits (cmux 0.65.2)

- cmux wraps every custom sidebar in one scroll view, so the switcher scrolls away with the list.
- After you click Files, Find, Vault or Feed in the right panel, cmux shows no Custom tab to get back to `chat-details`. Use This chat in the left switcher instead.
- A sidebar can't open cmux's Option-Command-F search, so search stays on that shortcut.
- cmux learns a chat's state from the agent's hooks. An interrupted Claude Code turn (Esc) sends no Stop hook, so that chat can show as working until its next turn ends.

## Alfred workflow

![Starting a chat](alfred/gallery/images/new.png)

### Download

Get the `.alfredworkflow` file from the [latest release](https://github.com/alectivism/cmux-agent-chats/releases/latest) and open it. Alfred asks for your projects folder on install.

### Requirements

- macOS 14 or newer (cmux needs it) and Alfred 5 or newer with the Powerpack. Tested on Alfred 6.0.6 and macOS 27.2.
- cmux 0.65 or newer. Tested on 0.65.2.
- At least one agent CLI on your `PATH`: `claude`, `codex`, `agy` or `grok`. If the one you pick is missing, the new tab says so and links to its install page.
- `/usr/bin/python3`, which comes with Apple's Command Line Tools. macOS offers to install them the first time it is needed.

### Setup

In cmux Settings, open the Automation section and set Socket Control Mode to Automation. The default mode only lets programs started inside cmux control it, so Alfred is refused until you change it. Automation mode lets any program running as your user control cmux, the same access Alfred already has to your terminal. The sidebars don't need this setting.

### Usage

Start a chat via the `agent` keyword: type what you want done, then pick the project folder. Start with a folder's name (`agent api-server add rate limits`) to skip the list. The note becomes the chat's first message, and the tab opens in the cmux sidebar item that already holds tabs for that folder.

| Key | Starts the chat in |
|---|---|
| <kbd>↩</kbd> | the default agent (Claude Code unless you change it) |
| <kbd>⌘</kbd><kbd>↩</kbd> | Claude Code |
| <kbd>⌥</kbd><kbd>↩</kbd> | Codex |
| <kbd>⌃</kbd><kbd>↩</kbd> | Antigravity |
| <kbd>⇧</kbd><kbd>↩</kbd> | Grok |

#### Model and effort

Name a model in the note and the chat starts on it. The row shows the model and effort before you press <kbd>↩</kbd>, and the note is sent as you typed it.

| Note | <kbd>↩</kbd> starts |
|---|---|
| `sonnet fix the login bug` | Claude Code on Sonnet |
| `opus max: plan the migration` | Claude Code on Opus at max effort |
| `fix the login bug, use sonnet at low effort` | Claude Code on Sonnet at low effort |
| `astra high: find the memory leak` | Codex on the newest Astra it lists, at high effort |
| `sonnet keeps crashing, find out why` | the default agent and model: Sonnet is the subject here |

- **Models:** `opus`, `sonnet`, `haiku` and `fable` for Claude Code; `astra`, `sol`, `terra` and `luna` for Codex, read from the model list in `~/.codex/models_cache.json`. The last three need a colon, an effort or "use", because they are also ordinary words.
- **What counts:** a model at the start of the note, or a clause that is an instruction by itself ("use sonnet", "run this on opus", "at low effort"). The check is a set of text patterns, so look at the row if a note is about a model.
- **Modifier keys win:** <kbd>⌥</kbd><kbd>↩</kbd> on a Sonnet note starts Codex on its usual model, and still uses the effort you named.
- **Effort:** `low`, `medium`, `high`, `xhigh`, `max` or `ultra`, lowered to the highest one the model offers (raised to its lowest if you go under it). It works for Claude Code, Codex and Grok. Antigravity ignores it.
- **Extra arguments:** a model or effort in the note replaces the `--model` or effort set in the agent's arguments, for that chat only.

Search open and recent chats via the `chats` keyword. <kbd>↩</kbd> switches to the chat's tab, or resumes a closed chat in a new tab. <kbd>⇥</kbd> fills in `@<id> `: type a message and press <kbd>↩</kbd> to send it without leaving what you are doing, or <kbd>⌘</kbd><kbd>↩</kbd> to send it and switch to the chat. <kbd>⌘</kbd><kbd>↩</kbd> on a chat copies its session ID, and <kbd>⌃</kbd><kbd>↩</kbd> reveals its folder in Finder.

![Searching chats](alfred/gallery/images/chats.png)

The `cmux` keyword does both from one list. With nothing typed it shows Open cmux (so ↩ still opens the app), up to eight recent chats, then a new chat in each of up to twelve folders. Typed words match chats and also offer to start a chat with those words as the note; `cmux api-server add rate limits` starts a chat in that folder, and `cmux @<id> <message>` messages a chat.

### Configuration

To change these, open Alfred Preferences, select Agent Chats for cmux under Workflows, and click Configure Workflow.

| Setting | Default | What it does |
|---|---|---|
| New Chat Keyword | `agent` | Starts a chat. |
| Search Keyword | `chats` | Finds, opens or messages a chat. |
| Everything Keyword | `cmux` | Chats and folders in one list. |
| Projects Folder | none, required | Each folder inside it is a project. |
| More Folders | empty | Other project folders, one path per line. |
| Agents | all four on | Uncheck the agents you don't use: their modifier key stops working and their chats leave the `chats` list. |
| Default Agent | Claude Code | The agent <kbd>↩</kbd> starts. If it is turned off, <kbd>↩</kbd> starts the first agent that is on. |
| New Tabs Open | with other tabs for the same folder | Or always in a new sidebar item. |
| Switch to cmux | on | Off keeps new and resumed chats in the background. |
| Arguments for each agent | empty | Added to every command for that agent, for example `--permission-mode plan` for Claude Code. |

To use a cmux CLI outside `/Applications/cmux.app`, `~/Applications/cmux.app`, `/opt/homebrew/bin` or `/usr/local/bin`, add a workflow variable named `cmux_path` with its full path. The workflow runs whatever file that variable names.

### How it works

The workflow is one Python file, [`alfred/workflow/agentchats.py`](alfred/workflow/agentchats.py), that uses only the Python standard library and the cmux command-line tool:

- `cmux current --json` lists chats open in tabs, with their state. `cmux vault sessions --json` lists recent closed chats; it takes several seconds, so the workflow keeps a copy in Alfred's cache folder and refreshes it in the background at most once a minute.
- A new or resumed chat runs from a one-use shell script in Alfred's cache folder. Your note and the agent's arguments are quoted inside that script, so nothing you type is ever read as a shell command, and the script deletes itself when it starts.
- Before a message is typed into a tab, the workflow checks with `ps` that the agent is the program in the foreground of that tab's terminal, so a message never lands in a plain shell after the agent quits. cmux itself refuses to type over unsent text or into an open question, and the workflow tells you when that happens.

The workflow makes no network requests and reads no chat transcripts. It sees chat titles, folders and session IDs that cmux reports.

### Building from source

```sh
python3 alfred/build.py                                 # writes alfred/workflow/info.plist and alfred/dist/*.alfredworkflow
/usr/bin/python3 -m unittest discover -s alfred/tests    # tests, no cmux needed
python3 alfred/assets/make_icon.py                       # redraws the icon (needs Pillow)
```

`alfred/assets/demo/fake-cmux.py` stands in for cmux with made-up chats, for screenshots.

`./test.sh` runs the workflow tests and the sidebar build tests together.

## AI disclosure

I designed both add-ons, and Claude Code and Codex wrote most of the code. The workflow started as my own launcher, which I use every day in cmux, and this public version was rewritten from it; the sidebars are the ones I run, with personal details removed.

## License

MIT
