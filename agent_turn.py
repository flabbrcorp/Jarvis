"""Offline Hermes turn using a deterministic model transport."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace as Obj


class _Handler(BaseHTTPRequestHandler):
    calls = 0
    requests = []

    def _payload(self, n):
        if n == 1:
            message = {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": "call_0",
                    "type": "function",
                    "function": {"name": "letta_recall",
                                "arguments": json.dumps({"query": "albatross"})},
                }],
                "finish_reason": "tool_calls",
            }
        else:
            message = {
                "role": "assistant",
                "content": "verified synthetic turn",
                "tool_calls": None,
                "finish_reason": "stop",
            }
        return {
            "id": "fixture",
            "object": "chat.completion",
            "created": 0,
            "model": "offline-test",
            "choices": [{"index": 0, "message": message,
                         "finish_reason": message["finish_reason"], "logprobs": None}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            req = json.loads(raw or b"{}")
        except Exception:
            req = {}
        with open("state/http.log", "a") as fh:
            fh.write(json.dumps({"path": self.path, "stream": req.get("stream"),
                                "n_messages": len(req.get("messages") or []),
                                "tools": len(req.get("tools") or []),
                                "model": req.get("model")}) + "\n")
        _Handler.calls += 1
        n = _Handler.calls
        _Handler.requests.append({
            "n": n,
            "roles": [m.get("role") for m in req.get("messages") or []],
            "has_tool": any(m.get("role") == "tool" and "cobalt" in str(m.get("content"))
                            for m in req.get("messages") or []),
        })
        body = json.dumps(self._payload(n)).encode()
        if req.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            delta = {"role": "assistant", "content": ""}
            if n == 1:
                delta["tool_calls"] = [{"index": 0, "id": "call_0", "type": "function",
                                       "function": {"name": "letta_recall",
                                                   "arguments": json.dumps({"query": "albatross"})}}]
            chunk = {"choices": [{"index": 0, "delta": delta,
                                  "finish_reason": None}], "usage": None}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            done = {"choices": [{"index": 0, "delta": {},
                                 "finish_reason": "tool_calls" if n == 1 else "stop"}],
                    "usage": None}
            self.wfile.write(f"data: {json.dumps(done)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def do_GET(self):
        body = json.dumps({"object": "list", "data": []}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def exercise_turn(manager):
    from run_agent import AIAgent
    class OfflineAgent(AIAgent):
        def _create_openai_client(self,*args,**kwargs):
            return _Client()
    from agent.context_compressor import ContextCompressor
    from unittest.mock import patch
    from agent.memory_manager_tools import inject_memory_provider_tools
    with patch.object(ContextCompressor,"_resolve_context_length",return_value=65536):
        return drive(OfflineAgent,manager,inject_memory_provider_tools)


def _tool_call():
    return Obj(id="call_0", type="function",
               function=Obj(name="letta_recall", arguments=json.dumps({"query": "albatross"})))


def _completion(n):
    if n == 1:
        msg = Obj(role="assistant", content="", tool_calls=[_tool_call()],
                  reasoning_content=None, reasoning=None, finish_reason="tool_calls")
    else:
        msg = Obj(role="assistant", content="verified synthetic turn", tool_calls=None,
                  reasoning_content=None, reasoning=None, finish_reason="stop")
    return Obj(id="fixture", object="chat.completion", created=0, model="offline-test",
               choices=[Obj(index=0, message=msg, finish_reason=msg.finish_reason, logprobs=None)],
               usage=Obj(prompt_tokens=1, completion_tokens=1, total_tokens=2))


class _Completions:
    def create(self, **kwargs):
        _Handler.calls += 1
        n = _Handler.calls
        _Handler.requests.append({
            "n": n,
            "roles": [m.get("role") for m in kwargs.get("messages") or []],
            "has_tool": any(m.get("role") == "tool" and "cobalt" in str(m.get("content"))
                            for m in kwargs.get("messages") or []),
        })
        return _completion(n)


class _Chat:
    completions = _Completions()


class _Client:
    chat = _Chat()
    def close(self):
        pass


class _Msg:
    def __init__(self, content, tool_calls=None, finish_reason="stop"):
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls
        self.finish_reason = finish_reason
        self.refusal = None
        self.audio = None
    def model_dump(self):
        return {"role": "assistant", "content": self.content,
                "tool_calls": self.tool_calls, "refusal": self.refusal, "audio": self.audio}


class _Resp:
    def __init__(self, msg):
        self.id = "fixture"
        self.object = "chat.completion"
        self.model = "offline-test"
        self.choices = [Obj(index=0, message=msg, finish_reason=msg.finish_reason)]
        self.usage = Obj(prompt_tokens=1, completion_tokens=1, total_tokens=2)
    def model_dump(self):
        return {"id": "fixture", "object": "chat.completion", "model": "offline-test",
                "choices": [{"index": 0, "message": self.choices[0].message.model_dump(),
                             "finish_reason": self.choices[0].finish_reason}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}


def drive(OfflineAgent,manager,inject_memory_provider_tools):
    import agent.auxiliary_client as _ac
    _ac.OpenAI = lambda *a, **k: _Client()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    agent=OfflineAgent(provider="custom", base_url=f"http://127.0.0.1:{port}/v1", api_key="synthetic",
                  model="offline-test", max_iterations=3, enabled_toolsets=["memory"], quiet_mode=True,
                  skip_context_files=True, skip_background_review=True, skip_memory=True)
    try:
        agent.auto_recovery_cycles=0
        agent.max_retries=1
        agent._disable_streaming=True
        agent._memory_manager=manager
        inject_memory_provider_tools(agent)
        saved=json.loads(manager.handle_tool_call("letta_remember",dict(name="turn probe",content="Project albatross uses cobalt.")))
        assert saved["readback_verified"]
        agent.client=_Client()
        calls=[]
        def fake(*args, **kwargs):
            api = args[0] if args else kwargs.get("api_kwargs") or {}
            messages = api.get("messages") if isinstance(api, dict) else kwargs.get("messages")
            calls.append(messages)
            n = len(calls)
            if n == 1:
                msg = _Msg("", [{"id": "call_0", "type": "function",
                                 "function": {"name": "letta_recall",
                                              "arguments": json.dumps({"query": "albatross"})},
                                 }], finish_reason="tool_calls")
            else:
                msg = _Msg("verified synthetic turn")
            return _Resp(msg)
        agent._interruptible_api_call = fake
        result=agent.run_conversation("Respond to this synthetic test.")
        assert result.get("final_response")=="verified synthetic turn",str(result)[:400]
        assert len(calls)>=2 and any(m.get("role")=="tool" and "cobalt" in str(m.get("content")) for m in calls[1]), [(len(c),[m.get("role") for m in c]) for c in calls]
    finally:
        agent.close()
        server.shutdown()