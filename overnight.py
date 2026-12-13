"""Run one bounded night in the isolated lab, never a production profile."""
from datetime import datetime, timedelta
from pathlib import Path
import ctypes
import json
import os
import shutil
import sys
import time

from contained import BASE,launch
from dream_lab import prepare
from night_cases import TOPICS
from sleep_cycle import WindowsIdle
from solar_gateway import SOLAR,lab_key,route


def available():
    mem=(ctypes.c_ulonglong*8)()
    mem[0]=64
    return bool(ctypes.windll.kernel32.GlobalMemoryStatusEx(mem) and mem[2]>=5*1024**3)


def main(day,check=False):
    start=datetime.strptime(day,"%Y-%m-%d").replace(hour=22)
    end=start+timedelta(hours=9)
    if datetime.now()>=end:
        raise ValueError("night has ended")
    name="night-"+day
    status=BASE/("."+name+".json")
    stop=BASE/("."+name+".stop")
    root=prepare("lab")
    shutil.copyfile(BASE/"night_cases.py",root/"night_cases.py")
    folder=root/"state"/name
    folder.mkdir(exist_ok=True)

    def completed():
        return [topic for topic in TOPICS if (folder/(topic+".md")).is_file()]

    last_route={}

    def update(message):
        data=dict(primary=SOLAR,fallback="Qwen 3.5 4B",last_route=last_route,status=message,pid=os.getpid(),updated=datetime.now().isoformat(timespec="seconds"),
                  start=start.isoformat(),end=end.isoformat(),completed=completed())
        temp=status.with_suffix(".tmp")
        temp.write_text(json.dumps(data),encoding="utf8")
        temp.replace(status)

    def invoke(index,seed=0,cancel=None):
        args=["-I","-S","-B","night_cases.py",name,str(index),str(seed)]
        if index!="check":
            if cancel and cancel():
                raise InterruptedError()
            topic=TOPICS[index]
            plan=route(topic)
            if cancel and cancel():
                raise InterruptedError()
            last_route[topic]=SOLAR if "solar" in plan else "Qwen: "+plan["reason"]
            target=root/"night-plan.json"
            temp=target.with_suffix(".tmp")
            temp.write_text(json.dumps(dict(topic=topic,seed=str(seed),**plan)),encoding="utf8")
            temp.replace(target)
            args.append("routed")
        launch(root,root/"python.exe",args,
               timeout=175,cancel=cancel)

    invoke("check")
    if check:
        print((folder/"ready.txt").read_text())
        print("Dedicated lab credential available:",bool(lab_key()))
        return
    monitor=WindowsIdle()
    def stop_now():
        return stop.exists() or datetime.now()>=end

    def interrupted():
        return stop_now() or monitor.sample()!="dream" or not available()

    failures=0
    next_try=0
    while not stop_now():
        done=completed()
        if len(done)==len(TOPICS):
            update("All four investigations complete")
            return
        if datetime.now()<start:
            update("Armed for tonight")
        elif time.time()<next_try:
            update("Cooling down")
        elif interrupted():
            update("Waiting for idle computer and sufficient resources")
        else:
            index=next(i for i,name in enumerate(TOPICS) if name not in done)
            update("Investigating "+TOPICS[index])
            try:
                invoke(index,int(time.time())%100000,interrupted)
                if TOPICS[index] not in completed():
                    raise RuntimeError("missing report")
                next_try=time.time()+3600
                failures=0
                update("Completed "+TOPICS[index])
            except InterruptedError:
                update("Paused for activity or resource usage")
                next_try=time.time()+120
            except Exception as exc:
                failures+=1
                with (BASE/("."+name+".errors")).open("a") as log:
                    print(datetime.now(),TOPICS[index],repr(exc),file=log)
                if failures>=3:
                    update("Stopped after three failed attempts")
                    raise
                next_try=time.time()+600
        time.sleep(30)
    update("Stopped by request" if stop.exists() else "Overnight window ended")


if __name__=="__main__":
    main(sys.argv[1],"--check" in sys.argv)
