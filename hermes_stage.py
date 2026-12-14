"""Stage only verified Python dependencies of Hermes's memory dispatcher."""
import ast
import hashlib
from pathlib import Path
import re
import subprocess
import zipfile


def stage_manager(root, checkout, revision):
    wheel=Path(__file__).with_name(".yaml.whl")
    if hashlib.sha256(wheel.read_bytes()).hexdigest()!="048f26d64245bae57a4f9ef6feb5b552a386830ef7a826f235ffb804c59efbba":
        raise ValueError("unexpected ruamel.yaml wheel")
    with zipfile.ZipFile(wheel) as archive:
        for file in archive.namelist():
            if file.startswith("ruamel/") and file.endswith(".py"):
                archive.extract(file,root)
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("full Hermes revision required")
    tree=subprocess.check_output(["git","-c","safe.directory="+checkout.as_posix(),
        "-C",str(checkout),"ls-tree","-r",revision],text=True,encoding="utf8")
    tracked={}
    for line in tree.splitlines():
        attrs,_,path=line.partition("\t")
        if attrs.startswith("100644 blob ") and (path.endswith(".py") or path=="hermes_cli/local_runtime/catalog.json"):
            tracked[path]=attrs.split()[-1]
    todo=["agent.inline_tool_executors","agent.memory_manager","hermes_cli.observability.shared_metrics_loop","hermes_scope","hermes_platform.host.runtime","tools.toolsets","agent.daemon_pool","agent.message_metadata","hermes_cli.moa_config","hermes_dir_acl","hermes_cli.config_home","hermes_cli.config_issues","agent.safe_worker_policy","hermes_cli.platforms"]
    if root.name in (".contained-dev",".contained-turn314","Jarvis-Hermes-Dev314","Jarvis-Stability-Dev"):
        from hermes_wheels import install
        install(root)
        import io
        archive=subprocess.check_output(["git","-c","safe.directory="+checkout.as_posix(),
            "-C",str(checkout),"archive","--format=zip",revision,"*.py","hermes_cli/local_runtime/catalog.json"])
        with zipfile.ZipFile(io.BytesIO(archive)) as sources:
            for item in sources.namelist():
                upstream=root.name==".contained-turn314" and (item=="tests/waiting.py" or re.fullmatch(r"tests/agent/test_memory[a-z_]*\.py",item))
                if item not in tracked or (not upstream and any(x in item.split("/") for x in ("tests","scripts","examples","benchmarks"))):
                    continue
                data=sources.read(item).replace(b"\r\n",b"\n")
                if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=tracked[item]:
                    raise ValueError(item)
                if item=="agent/memory_caller_scope.py":
                    # Render Windows paths literally, retaining repr escapes for control characters.
                    if data.count(b"%r")!=7:
                        raise ValueError("review Hermes path diagnostics")
                    data=data.replace(b"home %r",b"home %s").replace(b"provider bound to %r",b"provider bound to %s").replace(
                        b"reason, caller_home, bound_home, multiplexed)",
                        b"reason, _display_home(caller_home), _display_home(bound_home), multiplexed)"
                    ).replace(b'str(home), SHARED_INSTANCE_REFUSAL',b'_display_home(home), SHARED_INSTANCE_REFUSAL').replace(
                        b'str(home),\n                                   SHARED_INSTANCE_REFUSAL',b'_display_home(home),\n                                   SHARED_INSTANCE_REFUSAL')
                    data+=b"\ndef _display_home(value):\n    return str(value) if str(value).isprintable() else repr(value)\n"
                target=root/item
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
        return
    seen=set()
    while todo:
        name=todo.pop()
        if not name or name in seen:
            continue
        seen.add(name)
        path=name.replace(".","/")+".py"
        if path not in tracked:
            if path[:-3]+"/__init__.py" in tracked:
                todo.append(name+".__init__")
            continue
        data=(checkout/path).read_bytes().replace(b"\r\n",b"\n")
        if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=tracked[path]:
            raise ValueError("unverified Hermes dependency: "+path)
        dest=root/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        for statement in ast.parse(data).body:
            if isinstance(statement,ast.Import):
                todo.extend(alias.name for alias in statement.names)
            if isinstance(statement,ast.ImportFrom):
                parts=name.split(".")[:-statement.level] if statement.level else []
                module=".".join(parts+([statement.module] if statement.module else []))
                todo.append(module)
                todo.extend(module+"."+alias.name for alias in statement.names)
    if not (root/"agent/memory_manager.py").is_file():
        raise RuntimeError("missing pinned manager")
