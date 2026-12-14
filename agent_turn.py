"""Offline Hermes turn using a deterministic model transport."""
import json
from types import SimpleNamespace as Obj
from copy import deepcopy


class _Tool(dict):
    """SDK-compatible attributes with JSON serialization."""
    def __getattr__(self,name):
        if name in self:
            return self[name]
        raise AttributeError(name)


def select_read(model,question):
    """Let the local model decline a lookup. Only a literal project name is accepted."""
    import re
    prompt=("Choose letta_recall for a question about a saved project fact. "
            "Choose none for greetings or requests to change data. "
            "For recall copy the word after project into query. Request: "+question[:400])
    grammar=r'root ::= "{\"tool\":\"none\"}" | "{\"tool\":\"letta_recall\",\"query\":\"" [a-zA-Z]{2,24} "\"}"'
    plan=model(prompt,grammar,17)
    if plan=={"tool":"none"}:
        return None
    if (type(plan)!=dict or set(plan)!={"tool","query"} or plan["tool"]!="letta_recall"
            or type(plan["query"])!=str or not re.fullmatch("[a-zA-Z]{2,24}",plan["query"])):
        raise ValueError("invalid read plan")
    match=re.search(r"\bproject ([a-z]{2,24})\b",question,re.I)
    if not match or match[1].casefold()!=plan["query"].casefold():
        raise ValueError("unbound project")
    return plan


def current_fact(memory):
    """Ignore chat echoes when answering the synthetic durable-fact probe."""
    import re
    facts=[block.partition("\n")[2].strip() for block in memory.split("\n\n")
           if re.fullmatch(r'\[facts/fact-[a-f0-9]{20}\.md\] name: "turn probe"',block.partition("\n")[0])]
    if len(facts)!=1 or not re.fullmatch(r"Project albatross uses [a-z]+\.",facts[0]):
        return None
    return facts[0]


def exercise_turn(manager,model=None,*,scenario=None):
    from run_agent import AIAgent
    class OfflineAgent(AIAgent):
        def _create_openai_client(self,*args,**kwargs):
            return _Client()
    from agent.context_compressor import ContextCompressor
    from unittest.mock import patch
    from agent.memory_manager_tools import inject_memory_provider_tools
    with patch.object(ContextCompressor,"_resolve_context_length",return_value=65536):
        return drive(OfflineAgent,manager,inject_memory_provider_tools,model,scenario)


class _Client:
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


def drive(OfflineAgent,manager,inject_memory_provider_tools,model,scenario=None):
    agent=OfflineAgent(provider="custom", base_url="http://127.0.0.1:1/v1", api_key="synthetic",
                  model="offline-test", max_iterations=3, enabled_toolsets=["memory"], quiet_mode=True,
                  skip_context_files=True, skip_background_review=True, skip_memory=True)
    try:
        agent.auto_recovery_cycles=0
        agent.max_retries=1
        agent._disable_streaming=True
        agent._memory_manager=manager
        inject_memory_provider_tools(agent)
        if scenario:
            agent.client=_Client()
            return scenario(agent)
        import secrets
        expected=secrets.choice(("amber","cobalt","violet","indigo","silver","bronze")) if model else "cobalt"
        saved=json.loads(manager.handle_tool_call("letta_remember",dict(name="turn probe",content=f"Project albatross uses {expected}.")))
        assert saved["readback_verified"]
        agent.client=_Client()
        calls=[]
        def transport(*args, **kwargs):
            api = args[0] if args else kwargs.get("api_kwargs") or {}
            messages = api.get("messages") if isinstance(api, dict) else kwargs.get("messages")
            calls.append(deepcopy(messages))
            n = len(calls)
            if n == 1:
                query="albatross"
                if model:
                    user=next(m["content"] for m in reversed(messages) if m["role"]=="user")
                    question=str(user).split("<memory-context>",1)[0].strip()
                    plan=select_read(model,question)
                    if plan is None:
                        raise ValueError("required lookup declined")
                    query=plan["query"]
                fn=_Tool(name=plan["tool"] if model else "letta_recall",arguments=json.dumps({"query":query}))
                msg=_Msg("",[_Tool(id="call_0",type="function",function=fn)],finish_reason="tool_calls")
            else:
                answer="verified synthetic turn"
                if model:
                    evidence=next(m["content"] for m in reversed(messages) if m["role"]=="tool")
                    fact=current_fact(json.loads(evidence).get("memory",""))
                    if not fact:
                        if n!=2:
                            raise ValueError("no recall evidence")
                        fn=_Tool(name="letta_recall",arguments=json.dumps({"query":question_text}))
                        return _Resp(_Msg("",[_Tool(id="call_retry",type="function",function=fn)],finish_reason="tool_calls"))
                    answer=model("Return the single color word used by project albatross in these recalled data: "+
                                 fact,r'''root ::= "{\"answer\":\"" [a-zA-Z]{2,24} "\"}"''',18)["answer"]
                    if "uses "+answer.casefold()+"." not in fact:
                        raise ValueError("Qwen answer unsupported by the current fact")
                msg = _Msg(answer)
            return _Resp(msg)
        agent._interruptible_api_call = transport
        question_text="What color does project albatross use?"
        if model and select_read(model,"Good morning!") is not None:
            raise ValueError("greeting must not trigger memory lookup")
        result=agent.run_conversation(question_text)
        assert result.get("final_response","").strip().lower()==(expected if model else "verified synthetic turn"),str(result)[:400]
        assert len(calls) in (2,3) and any(m.get("role")=="tool" and expected in str(m.get("content")) for m in calls[-1])
    finally:
        agent.close()
