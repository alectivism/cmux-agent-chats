"""Tests for agentchats.py. Run: /usr/bin/python3 -m unittest discover -s alfred/tests -v (no cmux needed)."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "workflow"))
import agentchats as ac  # noqa: E402

NASTY = ["it's $(touch {p}) `touch {p}` ; touch {p} && echo \\n \"quoted\" \\'x\\' $HOME *", "-starts-with-dash", "{bin} {command}"]


def fake_bin(folder, name):
    """A stand-in agent that prints each argument on its own line."""
    path = os.path.join(folder, name)
    with open(path, "w") as f:
        f.write('#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done\n')
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


class Launcher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        for a in ac.AGENTS.values():
            fake_bin(self.bin, a["bin"])
        self.env = mock.patch.dict(os.environ, {"alfred_workflow_cache": os.path.join(self.tmp, "cache")})
        self.env.start()
        ac.ENV = os.environ
        ac.CACHE = os.environ["alfred_workflow_cache"]

    def tearDown(self):
        self.env.stop()

    def run_launcher(self, agent, argv, path=None):
        cmd = ac.launcher(agent, argv)
        script = cmd.split(" ", 1)[1].strip("'")
        res = subprocess.run(["/bin/sh", script], capture_output=True, text=True,
                             env={"PATH": path or f"{self.bin}:/usr/bin:/bin", "HOME": self.tmp})
        self.assertFalse(os.path.exists(script), "the launcher deletes itself")
        return res

    def test_user_text_reaches_the_agent_unchanged(self):
        pwned = os.path.join(self.tmp, "pwned")
        notes = [n.replace("{p}", pwned) for n in NASTY]
        for agent in ac.AGENTS:
            for note in notes:
                res = self.run_launcher(agent, ac.new_chat_argv(agent, note, "title"))
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout.splitlines()[-1], note)
        self.assertFalse(os.path.exists(pwned), "nothing in a note runs as a command")

    def test_missing_agent_says_how_to_install(self):
        res = self.run_launcher("codex", ["--", "hi"], path="/usr/bin:/bin")
        self.assertEqual(res.returncode, 127)
        self.assertIn("Codex (codex) is not installed", res.stdout)
        self.assertIn(ac.AGENTS["codex"]["install"], res.stdout)

    def test_cmux_wrappers_do_not_count_as_installed(self):
        wrapper = os.path.join(self.tmp, "cmux.app", "Contents", "Resources", "bin")
        os.makedirs(wrapper)
        fake_bin(wrapper, "grok")
        res = self.run_launcher("grok", ["hi"], path=f"{wrapper}:/usr/bin:/bin")
        self.assertEqual(res.returncode, 127)

    def test_extra_arguments_are_split_like_a_shell_and_bad_quoting_is_reported(self):
        with mock.patch.dict(os.environ, {"claude_args": "--model opus --append-system-prompt 'be brief'"}):
            self.assertEqual(ac.new_chat_argv("claude", "hi"), ["--model", "opus", "--append-system-prompt", "be brief", "--", "hi"])
        with mock.patch.dict(os.environ, {"codex_args": "--model 'gpt"}):
            self.assertIn("extra arguments", ac.do_new("codex", self.tmp, "hi"))


class Arguments(unittest.TestCase):
    def test_new_chat(self):
        self.assertEqual(ac.new_chat_argv("claude", "fix it", "fix it"), ["--name", "fix it", "--", "fix it"])
        self.assertEqual(ac.new_chat_argv("agy", "fix it"), ["-i", "fix it"])
        self.assertEqual(ac.new_chat_argv("codex", ""), [])

    def test_resume(self):
        self.assertEqual(ac.resume_argv("claude", "abc12345", "go on"), ["--resume", "abc12345", "--", "go on"])
        self.assertEqual(ac.resume_argv("codex", "abc12345", "go on"), ["resume", "--", "abc12345", "go on"])
        self.assertEqual(ac.resume_argv("agy", "abc12345"), ["--conversation", "abc12345"])
        self.assertEqual(ac.resume_argv("grok", "abc12345", "-x"), ["-r", "abc12345", "--", "-x"])


class NamedModel(unittest.TestCase):
    """A note can name the chat's model and effort. A note that only mentions one keeps the normal launch."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        listed = lambda slug, *efforts, visibility="list": {"slug": slug, "visibility": visibility,
                                                            "supported_reasoning_levels": [{"effort": e} for e in efforts]}
        with open(os.path.join(self.tmp, "models_cache.json"), "w") as f:
            json.dump({"models": [listed("gpt-6.2-astra", "low", "high"), listed("gpt-6.10-astra", "medium", "high"),
                                  listed("gpt-7-astra", "high", visibility="hide"), listed("gpt-6.2-sol", "low", "medium")]}, f)
        clear = {f"{a}_args": "" for a in ac.AGENTS}
        clear.update({f"use_{a}": "1" for a in ac.AGENTS})
        self.env = mock.patch.dict(os.environ, {"CODEX_HOME": self.tmp, "default_agent": "claude", **clear})
        self.env.start()
        ac.ENV = os.environ

    def tearDown(self):
        self.env.stop()

    def test_requests(self):
        for note, want in {
            "sonnet my mac restarted a couple of times. many chats were reopened": ("sonnet", ""),
            "sonnet fix the login bug": ("sonnet", ""),
            "Sonnet: check this": ("sonnet", ""),
            "opus max: plan the migration": ("opus", "max"),
            "sonnet at low effort check the logs": ("sonnet", "low"),
            "astra xhigh find the leak": ("astra", "xhigh"),
            "sol: tidy the imports": ("sol", ""),
            "use sonnet to fix the login bug": ("sonnet", ""),
            "Fix the login bug. Use Sonnet at low effort.": ("sonnet", "low"),
            "fix the login bug, use sonnet": ("sonnet", ""),
            "fix the login bug (use haiku for this, low effort is fine)": ("haiku", "low"),
            "run this on opus, extra high effort please": ("opus", "xhigh"),
            "check the logs, at low effort": ("", "low"),
        }.items():
            self.assertEqual(ac.read_choice(note), want, note)

    def test_mentions(self):
        for note in ("sonnet keeps crashing, find out why", "Sonnet 5.6 pricing", "opus vs sonnet for tests", "Astra vs Sol",
                     "opus, sonnet or haiku?", "Opus max keeps crashing", "the reviewer should use sonnet at low effort",
                     "find every script that would use sonnet and update it", "when I use sonnet, it breaks", "don't use sonnet",
                     "use sonnet in the browser worker", "should I use sonnet? use opus?", 'I typed "sonnet" but it launched opus',
                     "write a sonnet about cats", "haiku about spring", "luna theme fix", "sol is the sun",
                     "high effort, low reward", "read https://example.com/use/sonnet", "sonnet.example.com is down", "sonnet", ""):
            self.assertEqual(ac.read_choice(note), ("", ""), note)

    def test_mention_keeps_the_normal_launch(self):
        self.assertEqual(ac.launch_choice("the reviewer should use sonnet at low effort"), ("claude", "", ""))
        self.assertEqual(ac.new_chat_argv("claude", "sonnet keeps crashing"), ["--", "sonnet keeps crashing"])

    def test_the_named_model_picks_the_agent_and_the_newest_codex_version(self):
        self.assertEqual(ac.launch_choice("astra high: fix it"), ("codex", "gpt-6.10-astra", "high"))
        with mock.patch.dict(os.environ, {"default_agent": "codex"}):
            self.assertEqual(ac.launch_choice("sonnet fix it"), ("claude", "sonnet", ""))

    def test_a_modifier_key_wins_over_the_note(self):
        self.assertEqual(ac.launch_choice("sonnet low: fix it", "codex"), ("codex", "", "low"))
        self.assertEqual(ac.launch_choice("sonnet low: fix it", "claude"), ("claude", "sonnet", "low"))

    def test_effort_is_fitted_to_the_model(self):
        self.assertEqual(ac.launch_choice("haiku max: fix it")[2], "high")
        self.assertEqual(ac.launch_choice("astra low: fix it")[2], "medium")
        self.assertEqual(ac.launch_choice("sonnet low: fix it", "agy"), ("agy", "", ""))

    def test_a_model_that_cannot_run_is_ignored(self):
        self.assertEqual(ac.launch_choice("terra: fix it"), ("claude", "", ""))  # not in Codex's list
        with mock.patch.dict(os.environ, {"use_codex": "0"}):
            self.assertEqual(ac.launch_choice("astra fix it"), ("claude", "", ""))
        with mock.patch.dict(os.environ, {"CODEX_HOME": os.path.join(self.tmp, "none")}):
            self.assertEqual(ac.launch_choice("astra fix it"), ("claude", "", ""))

    def test_the_choice_replaces_configured_arguments(self):
        with mock.patch.dict(os.environ, {"claude_args": "--model opus --effort=max --permission-mode plan",
                                          "codex_args": "-m old --config=model=older -c 'model_reasoning_effort=\"low\"' -c sandbox_mode=x --search",
                                          "grok_args": "--reasoning-effort high --model grok-4.7"}):
            self.assertEqual(ac.new_chat_argv("claude", "hi", "", "sonnet", "low"),
                             ["--permission-mode", "plan", "--model", "sonnet", "--effort", "low", "--", "hi"])
            self.assertEqual(ac.new_chat_argv("claude", "hi", "", "sonnet"),
                             ["--effort=max", "--permission-mode", "plan", "--model", "sonnet", "--", "hi"])
            self.assertEqual(ac.new_chat_argv("codex", "hi", "", "gpt-6.10-astra", "high"),
                             ["-c", "sandbox_mode=x", "--search", "--model", "gpt-6.10-astra", "-c", 'model_reasoning_effort="high"', "--", "hi"])
            self.assertEqual(ac.new_chat_argv("grok", "hi", "", "", "low"), ["--model", "grok-4.7", "--effort", "low", "--", "hi"])

    def test_each_key_launches_what_its_subtitle_says(self):
        note = "sonnet low: fix it"
        row = ac.new_row("t", "", self.tmp, note)
        self.assertIn("↩ Claude Code (sonnet, low effort)", row["subtitle"])
        self.assertIn("Codex (low effort)", row["mods"]["alt"]["subtitle"])
        want = {"": ("claude", ["--name", note, "--model", "sonnet", "--effort", "low", "--", note]),
                "alt": ("codex", ["-c", 'model_reasoning_effort="low"', "--", note]), "ctrl": ("agy", ["-i", note])}
        for key, (agent, argv) in want.items():
            variables = (row["mods"][key] if key else row)["variables"]
            with mock.patch.dict(os.environ, variables), mock.patch.object(ac, "open_tab") as opened:
                self.assertEqual(ac.act(), "")
            self.assertEqual(opened.call_args[0][1:3], (agent, argv))


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        for d in ("alpha", "Beta Project", ".hidden"):
            os.makedirs(os.path.join(self.tmp, "projects", d))
        os.makedirs(os.path.join(self.tmp, "other"))
        env = {"projects_folder": os.path.join(self.tmp, "projects"),
               "extra_folders": f"{self.tmp}/other\n{self.tmp}/missing\n", "default_agent": "claude"}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_folders_skip_hidden_and_missing(self):
        names = [os.path.basename(f) for f in ac.project_folders()]
        self.assertEqual(names, ["alpha", "Beta Project", "other"])

    def test_recent_folder_first(self):
        rows = [{"cwd": os.path.join(self.tmp, "other"), "ts": 100}]
        self.assertEqual(os.path.basename(ac.ranked_folders(rows)[0]), "other")

    def test_note_with_named_folder(self):
        items = ac.new_items("beta-project write the readme")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["variables"]["note"], "write the readme")
        self.assertTrue(items[0]["variables"]["folder"].endswith("Beta Project"))
        self.assertEqual(items[0]["mods"]["alt"]["variables"]["agent"], "codex")

    def test_plain_note_offers_every_folder(self):
        items = ac.new_items("write the readme")
        self.assertEqual({i["variables"]["note"] for i in items}, {"write the readme"})
        self.assertEqual(len(items), 3)

    def test_no_folders_explains_setup(self):
        with mock.patch.dict(os.environ, {"projects_folder": "", "extra_folders": ""}):
            items = ac.new_items("hi")
        self.assertFalse(items[0]["valid"])
        self.assertIn("Configure Workflow", items[0]["subtitle"])

    def test_turned_off_agents_lose_their_keys_and_default(self):
        with mock.patch.dict(os.environ, {"use_claude": "0", "use_grok": "0"}):
            item = ac.new_items("write the readme")[0]
            self.assertEqual(item["variables"]["agent"], "codex", "the default falls back to the first agent that is on")
            self.assertFalse(item["mods"]["shift"]["valid"])
            self.assertFalse(item["mods"]["cmd"]["valid"])
            self.assertEqual(item["mods"]["ctrl"]["variables"]["agent"], "agy")
            self.assertNotIn("Grok", item["subtitle"])
            self.assertIn("turned off", ac.do_new("grok", self.tmp, "hi"))
        with mock.patch.dict(os.environ, {f"use_{a}": "0" for a in ac.AGENTS}):
            self.assertEqual(ac.new_items("hi")[0]["title"], "Turn on at least one agent")
            self.assertEqual(ac.script_filter("chats", "")["items"][0]["title"], "Turn on at least one agent")

    def test_cmux_keyword_lists_chats_and_folders(self):
        chat = {"key": "claude:11111111-aaaa", "agent": "claude", "id": "11111111-aaaa", "title": "Fix login",
                "cwd": os.path.join(self.tmp, "other"), "ts": 100}
        items = ac.both_items("", [chat])
        self.assertEqual([i["title"] for i in items[:2]], ["Open cmux", "Fix login"])
        self.assertTrue(any(i.get("variables", {}).get("action") == "new" for i in items))
        items = ac.both_items("login", [chat])
        self.assertEqual(items[0]["title"], "Fix login")
        self.assertEqual(items[1]["variables"]["note"], "login", "typed words can also start a chat")
        items = ac.both_items("alpha fix the tests", [chat])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["variables"]["note"], "fix the tests")
        self.assertEqual(ac.both_items("@11111111 hi", [chat])[0]["variables"]["message"], "hi")

    def test_owner_is_the_deepest_configured_folder(self):
        folders = [os.path.join(self.tmp, "projects"), os.path.join(self.tmp, "projects", "alpha")]
        self.assertEqual(ac.owner(os.path.join(self.tmp, "projects", "alpha", "src"), folders), folders[1])


CURRENT = {"items": [
    {"kind": "terminal", "label": "Fix login", "cwd": "/home/sample/app", "projections": [{"panel_id": "P1", "workspace_id": "W1"}],
     "agents": [{"kind": "claude", "session_id": "11111111-aaaa", "state": "idle", "last_activity_at": "2026-12-17T10:00:00Z"},
                {"kind": "codex", "session_id": "22222222-bbbb", "state": "ended", "last_activity_at": "2026-12-17T11:00:00Z"}]},
    {"kind": "terminal", "label": "shell", "cwd": "/home/sample", "projections": [{"panel_id": "P2", "workspace_id": "W1"}], "agents": []},
    {"kind": "terminal", "label": "bad id", "cwd": "/home/sample", "projections": [{"panel_id": "P3", "workspace_id": "W1"}],
     "agents": [{"kind": "claude", "session_id": "$(rm -rf ~)", "state": "idle"}]},
]}
VAULT = {"sessions": [
    {"agent": "antigravity", "session_id": "33333333-cccc", "cwd": "/home/sample/app", "title": "Plan the API", "modified": "2026-12-16T09:00:00Z"},
    {"agent": "codex", "session_id": "44444444-dddd", "cwd": "/private/tmp/run", "title": "headless"},
    {"agent": "pi", "session_id": "55555555-eeee", "cwd": "/home/sample/app", "title": "unknown agent"},
]}


class Chats(unittest.TestCase):
    def test_open_chats_ignore_ended_unknown_and_bad_ids(self):
        live = ac.open_chats(CURRENT["items"])
        self.assertEqual(list(live), ["11111111-aaaa"])
        self.assertEqual(live["11111111-aaaa"]["surface"], "P1")

    def test_vault_rows_skip_temp_folders_and_unknown_agents(self):
        rows = ac.vault_rows(VAULT)
        self.assertEqual([(r["agent"], r["id"]) for r in rows], [("agy", "33333333-cccc")])
        rows = ac.vault_rows(VAULT, ["/private/tmp/run"])
        self.assertEqual([r["id"] for r in rows], ["33333333-cccc", "44444444-dddd"], "a configured temp folder counts")

    def test_message_rows(self):
        rows = [dict(ac.open_chats(CURRENT["items"])["11111111-aaaa"], live={"state": "idle"})]
        item = ac.chat_items("@11111111 ship it\x1b[31m", rows)[0]
        self.assertEqual(item["variables"]["message"], "ship it [31m")
        self.assertEqual(ac.chat_items("@zzzz hi", rows)[0]["valid"], False)

    def test_errors_are_named(self):
        self.assertEqual(ac.classify("Access denied - only processes started inside cmux can connect")[0], "denied")
        self.assertEqual(ac.classify("Error: Socket not found at /x")[0], "closed")
        self.assertEqual(ac.classify("Error: Unknown command 'vault'")[0], "old")
        self.assertIn("Automation", ac.error_item(ac.CmuxError("denied"))["subtitle"])

    def test_script_filter_survives_missing_cmux(self):
        with mock.patch.object(ac, "cmux_path", return_value=""), mock.patch.object(ac, "recent_chats", return_value=([], False)):
            out = ac.script_filter("chats", "")
        self.assertEqual(out["items"][0]["title"], "cmux is not installed")
        json.dumps(out)

    def test_only_a_foreground_agent_counts(self):
        ps = mock.Mock(stdout="Ss   -zsh\nS+   /home/sample/.local/bin/claude\n")
        with mock.patch.object(ac.subprocess, "run", return_value=ps):
            self.assertTrue(ac.agent_in_front("ttys003", "claude"))
            self.assertFalse(ac.agent_in_front("ttys003", "codex"))
        self.assertFalse(ac.agent_in_front("; rm", "claude"))
        ps = mock.Mock(stdout="S+   node /usr/local/lib/node_modules/@anthropic-ai/claude-code/cli.js\nS+   node /x/other.js\n")
        with mock.patch.object(ac.subprocess, "run", return_value=ps):
            self.assertTrue(ac.agent_in_front("ttys003", "claude"))
            self.assertFalse(ac.agent_in_front("ttys003", "grok"))

    def test_short_or_shared_ids_pick_no_chat(self):
        rows = [{"id": "11111111-aaaa"}, {"id": "11111111-bbbb"}, {"id": "22222222-cccc"}]
        self.assertIsNone(ac.find_chat("2222", rows))
        self.assertIsNone(ac.find_chat("11111111", rows))
        self.assertEqual(ac.find_chat("22222222", rows)["id"], "22222222-cccc")

    def test_titles_and_messages_lose_dashes_and_hidden_characters(self):
        self.assertEqual(ac.chat_title("--help me fix the build now please"), "help me fix the build now")
        self.assertEqual(ac.clean_message("ok\u202edlrow\x85"), "ok dlrow")


if __name__ == "__main__":
    unittest.main()
