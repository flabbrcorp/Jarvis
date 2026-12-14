"""Offline QA integration. Only the host can validate artifacts or change tasks."""
import json
from pathlib import Path
import tempfile

ROUTES={"csv":"team_csv","md":"team_md","txt":"team_txt"}


def select_workflow(model,kind,question):
    expected=ROUTES[kind]
    grammar=r'root ::= "{\"workflow\":\"" ("team_csv" | "team_md" | "team_txt" | "none") "\"}"'
    plan=model("Choose the learned checklist for this artifact. CSV uses team_csv, Markdown uses team_md, "
               "plain text uses team_txt. Otherwise choose none. "+question[:300],grammar,27)
    if plan!={"workflow":expected}:
        raise ValueError("workflow does not match the submitted artifact")
    return plan


def exercise_crew(base,backend):
    from agent.memory_manager import MemoryManager
    from letta_provider import LettaMemory
    from agent_turn import exercise_turn,_Msg,_Resp,_Tool
    from dream_worker import Model,temporary_storage
    from team_capture import exercise
    temporary_storage(base)
    model=Model(base)
    completed=[]
    def review(engine,kind):
        backend.sleep=engine
        backend.worker_id="argus"
        manager=MemoryManager()
        manager.add_provider(LettaMemory(backend))
        def scenario(agent):
            question=f"Which check should Argus repeat on the {kind} file status.{kind}?"
            calls=[]
            def transport(*args,**kwargs):
                api=args[0] if args else kwargs.get("api_kwargs") or {}
                messages=api.get("messages",[]) if isinstance(api,dict) else kwargs["messages"]
                calls.append(len(messages))
                if len(calls)==1:
                    user=next(m["content"] for m in reversed(messages) if m["role"]=="user")
                    plan=select_workflow(model,kind,user.split("<memory-context>",1)[0].strip())
                    fn=_Tool(name="jarvis_checklist",arguments=json.dumps(plan))
                    return _Resp(_Msg("",[_Tool(id="qa_"+kind,type="function",function=fn)],finish_reason="tool_calls"))
                if len(calls)!=2:
                    raise ValueError("unexpected extra turn")
                raw=next(m["content"] for m in reversed(messages) if m["role"]=="tool")
                evidence=json.loads(raw)
                if evidence!={"checks":["required_text"],"verified":False} or evidence["verified"] is not False:
                    raise ValueError("unexpected checklist evidence")
                return _Resp(_Msg("Review "+evidence["checks"][0]))
            agent._interruptible_api_call=transport
            result=agent.run_conversation(question)
            assert len(calls)==2 and result["final_response"]=="Review required_text",(kind,calls,str(result.get("final_response"))[:150])
        try:
            assert manager.initialize_for_agent(session_id="qa_"+kind,hermes_home=str(backend.home))
            exercise_turn(manager,scenario=scenario)
            assert manager.flush_pending(timeout=15)
        finally:
            manager.shutdown_all()
        completed.append(kind)
    with tempfile.TemporaryDirectory(dir=base/"state") as folder:
        exercise(Path(folder),review)
    assert completed==list(ROUTES)
