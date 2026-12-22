"""Optional genuine Codex CLI session probe with a fixture-only Responses server."""

from __future__ import annotations

import http.server
import json
from pathlib import Path
import queue
import shlex
import subprocess
import sys
import threading
import time

DIAGNOSTIC = "Generated local Home configuration matches recorded rule evidence."


class LocalResponses(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"data":[],"object":"list"}')

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if not self.path.endswith("/responses"):
            self.send_response(404)
            self.end_headers()
            return
        try:
            payload = json.loads(raw)
        except ValueError:
            self.send_response(400)
            self.end_headers()
            return
        self.server.requests.append(DIAGNOSTIC in json.dumps(payload, ensure_ascii=False))
        response_id = f"fixture-{len(self.server.requests)}"
        item = {"type": "message", "id": "fixture-message", "role": "assistant",
                "content": [{"type": "output_text", "text": "Synthetic fixture response"}]}
        script = self.server.script
        if script is not None and not script["issued"]:
            candidates = [tool for tool in payload.get("tools", [])
                          if tool.get("type") == "function" and tool.get("name") in {"exec_command", "shell_command"}]
            if candidates:
                tool = candidates[0]
                properties = tool.get("parameters", {}).get("properties", {})
                key = "cmd" if "cmd" in properties else "command"
                if key in properties:
                    arguments = {key: script["command"]}
                    if "workdir" in properties:
                        arguments["workdir"] = script["workdir"]
                    item = {"id": "fixture-command", "type": "function_call", "name": tool["name"],
                            "call_id": "fixture-call", "arguments": json.dumps(arguments)}
                    script["issued"] = True
        elif script is not None:
            # Only record assertions about synthetic tool output, never retain a transcript.
            for entry in payload.get("input", []):
                if isinstance(entry, dict) and entry.get("type") == "function_call_output" and entry.get("call_id") == "fixture-call":
                    output = json.dumps(entry.get("output", ""))
                    script["read"] = "DISPOSABLE_FIXTURE" in output
                    script["denied"] = any(word in output.casefold() for word in ("operation not permitted", "permission denied"))
        events = [
            {"type": "response.created", "response": {"id": response_id}},
            {"type": "response.output_item.added", "output_index": 0, "item": item},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": response_id,
                       "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
                                 "input_tokens_details": None, "output_tokens_details": None}}},
        ]
        if item["type"] == "message":
            events.insert(2, {"type": "response.output_text.delta", "delta": "Synthetic fixture response"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in events:
            self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
        self.wfile.flush()

    def log_message(self, *args):
        pass


class AppServer:
    """Only fixture-local hook discovery and review RPCs; no model or auth calls."""
    def __init__(self, fixture):
        self.process = subprocess.Popen([fixture.codex, "app-server", "--listen", "stdio://"],
                                        env=fixture.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
        self.lines = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()
        self.request_id = 0

    def read(self):
        for line in self.process.stdout:
            try:
                self.lines.put(json.loads(line))
            except ValueError:
                continue
        self.lines.put(None)

    def send(self, payload):
        self.process.stdin.write(json.dumps(payload) + "\n")
        self.process.stdin.flush()

    def request(self, method, params):
        self.request_id += 1
        self.send({"jsonrpc": "2.0", "id": self.request_id, "method": method, "params": params})
        deadline = time.monotonic() + 20
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise queue.Empty()
            item = self.lines.get(timeout=remaining)
            if item is None:
                raise RuntimeError("fixture app-server terminated")
            if item.get("id") != self.request_id:
                continue
            if "error" in item:
                raise RuntimeError(f"fixture app-server rejected {method}")
            return item["result"]

    def __enter__(self):
        try:
            self.request("initialize", {"clientInfo": {"name": "permission-fixture",
                                                      "version": "1.0.0", "title": "Permission fixture"},
                                        "capabilities": {"experimentalApi": True}})
            self.send({"jsonrpc": "2.0", "method": "initialized"})
            return self
        except Exception:
            self.__exit__()
            raise

    def __exit__(self, *args):
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)

    def inventory(self, fixture):
        data = self.request("hooks/list", {"cwds": [str(fixture.home)]})
        entries = data["data"]
        hooks = [hook for entry in entries for hook in entry["hooks"]]
        if len(hooks) != 1:
            raise RuntimeError("expected one synthetic project hook")
        hook = hooks[0]
        if Path(hook["sourcePath"]) != fixture.home / ".codex/hooks.json":
            raise RuntimeError("fixture hook inventory source differs from generated file")
        return hook


def session_probe(fixture):
    from home_permissions_e2e import observation
    config = fixture.codex_home / "config.toml"
    original = config.read_text()
    stage = "initialize offline provider"
    try:
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), LocalResponses) as server:
            server.requests = []
            server.script = None
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_address[1]}/v1"
                config.write_text('model_provider = "permission_fixture"\nmodel = "gpt-5.2"\n'
                                  'approval_policy = "never"\n' + original +
                                  '[model_providers.permission_fixture]\nname = "Permission fixture"\n'
                                  f'base_url = "{url}"\nwire_api = "responses"\nrequires_openai_auth = false\n')
                hook_file = fixture.home / ".codex/hooks.json"
                registration = json.loads(hook_file.read_text())["hooks"]["SessionStart"]
                expected_command = [str(Path(sys.executable)), "-B",
                                    str(fixture.permission / "check_permissions.py"),
                                    str(fixture.home), "--session-start"]
                if len(registration) != 1 or len(registration[0]["hooks"]) != 1:
                    raise RuntimeError("unexpected extra fixture hooks")
                handler = registration[0]["hooks"][0]
                if handler["type"] != "command" or shlex.split(handler["command"]) != expected_command:
                    raise RuntimeError("generated fixture hook command did not match reviewed source")

                def fresh_turn():
                    start = len(server.requests)
                    result = subprocess.run([fixture.codex, "exec", "--json", "--ephemeral",
                                             "-C", str(fixture.home),
                                             "Return only the synthetic fixture response."],
                                            env=fixture.env, capture_output=True, text=True, timeout=40)
                    if result.returncode != 0 or len(server.requests) <= start:
                        raise RuntimeError("actual Codex CLI did not complete an offline provider turn")
                    return any(server.requests[start:])

                stage = "discover initially untrusted fixture hook"
                with AppServer(fixture) as app:
                    hook = app.inventory(fixture)
                    if hook["trustStatus"] != "untrusted":
                        raise RuntimeError("fresh fixture hook was not untrusted")
                stage = "actual untrusted SessionStart"
                absent = not fresh_turn()
                observation(fixture.cases, 11, "actual-session-scripted-provider",
                            "passed" if absent else "failed", "untrusted hook skipped",
                            "fresh actual CLI turn through offline provider")
                stage = "review exact synthetic hook trust"
                # Same supported config RPC used by the Codex Hooks UI.
                # Trust only the reviewed fixture definition in disposable config.
                with AppServer(fixture) as app:
                    current = app.inventory(fixture)
                    if current["key"] != hook["key"] or current["currentHash"] != hook["currentHash"]:
                        raise RuntimeError("fixture hook changed during review")
                    app.request("config/batchWrite", {
                        "edits": [{"keyPath": "hooks.state",
                                   "value": {current["key"]: {"trusted_hash": current["currentHash"]}},
                                   "mergeStrategy": "upsert"}],
                        "reloadUserConfig": True,
                    })
                    if app.inventory(fixture)["trustStatus"] != "trusted":
                        raise RuntimeError("fixture trust review was not persisted by Codex")
                stage = "restart approved SessionStart"
                present = fresh_turn()
                observation(fixture.cases, 11, "actual-session-scripted-provider",
                            "passed" if present else "failed", "trusted actual SessionStart context",
                            "new CLI Session reached offline model endpoint with generated hook diagnostic")
                stage = "scripted actual Session command sandbox"
                for number, name, expected in ((15, "read", True), (20, "denied", False)):
                    checkout = fixture.repos[name]
                    server.script = {"command": f"cd {shlex.quote(str(checkout))} && cat normal.txt",
                                     "workdir": str(fixture.home), "issued": False,
                                     "read": None, "denied": None}
                    try:
                        fresh_turn()
                        script = server.script
                        if script["issued"] and script["read"] is not None:
                            if expected:
                                ok = script["read"] and not script["denied"]
                            else:
                                ok = not script["read"] and script["denied"]
                            observation(fixture.cases, number, "actual-session-scripted-provider",
                                        "passed" if ok else "failed", "actual Session scripted command",
                                        "read permitted under actual Session" if expected else
                                        "same actual Session cannot read denied checkout by changing directory")
                        else:
                            observation(fixture.cases, number, "actual-session-scripted-provider", "blocked",
                                        "actual Session scripted command", "installed tool protocol did not return a synthetic command result")
                    except (RuntimeError, OSError, subprocess.TimeoutExpired):
                        observation(fixture.cases, number, "actual-session-scripted-provider", "blocked",
                                    "actual Session scripted command", "offline turn did not complete")
                    finally:
                        server.script = None
            finally:
                server.shutdown()
                thread.join(timeout=5)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, queue.Empty, subprocess.TimeoutExpired):
        observation(fixture.cases, 11, "actual-session-scripted-provider", "blocked",
                    stage, "installed Codex CLI/RPC or offline provider did not complete this observed stage")
    finally:
        config.write_text(original)
