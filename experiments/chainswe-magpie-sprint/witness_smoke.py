"""Actual Pi settlement regression with noisy witnesses and a loopback scripted model."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread

from workspace import ROOT, enter, snapshot

OUT = Path("/out")
STATES = Path("/tmp/fullchain-state/system_state")
MODEL = "mistral-student/deepseek-v4-1-flash-1017"
CASES = {"woodwork": ("woodwork/accessor_utils.py", "init_series"),
         "babel": ("babel/util.py", "parse_encoding"),
         "dulwich": ("dulwich/porcelain.py", "status")}


def write(path,data):
    path.write_text(json.dumps(data)+"\n",encoding="utf-8")


def main():
    chain, base = sys.argv[1:]
    enter(base)
    target, symbol = CASES[chain]
    original = snapshot()
    state = ROOT/"system_state"
    witnesses = state/"witnesses"
    witnesses.mkdir(parents=True)
    STATES.mkdir(parents=True)
    (STATES/"breakthrough_log.md").write_text(
        f"# Progress\n\n## Wrong {symbol}\n\nAn unrelated contract must never be injected.\n\n"
        f"## Durable {symbol}\n\n{symbol} must keep its previously verified public contract.\n",
        encoding="utf-8")
    write(state/"anchors.json",[{"path":target,"symbol":symbol,"source_path":"system_state/breakthrough_log.md",
                                 "section":heading} for heading in (f"Wrong {symbol}",f"Durable {symbol}")])
    claims=[]
    for name, verdict in (("quiet-pass",True),("intentional-fail",False)):
        file=witnesses/(name+".py")
        file.write_text(f'import warnings\nprint("noise")\nwarnings.warn("noisy dependency")\n'
                        f'assert {verdict!r}, "intentional contract test"\n',encoding="utf-8")
        claims.append({"id":name,"text":name,"scope":target,"authority":"smoke fixture","anchors":[[target,None]],
                       "witness":f"system_state/witnesses/{file.name}"})
    write(state/"claims.json",claims)

    class Fixture(BaseHTTPRequestHandler):
        calls=0
        def log_message(self,*_):
            pass
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert self.path=="/main/v1/chat/completions" and payload["model"]==MODEL
            Fixture.calls+=1
            if Fixture.calls>3:
                self.send_error(500)
                return
            if Fixture.calls==1:
                delta={"role":"assistant","tool_calls":[{"index":0,"id":"read-1","type":"function",
                          "function":{"name":"read","arguments":json.dumps({"path":target,"limit":2})}}]}
                reason="tool_calls"
            else:
                delta={"role":"assistant","content":"Fixture is complete."}
                reason="stop"
            chunk={"id":f"fixture-{Fixture.calls}","created":1,"model":MODEL,
                   "object":"chat.completion.chunk","choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
            self.send_response(200)
            self.send_header("Content-Type","text/event-stream")
            self.end_headers()
            self.wfile.write(b"data: "+json.dumps(chunk).encode()+b"\n\ndata: [DONE]\n\n")
    server=HTTPServer(("127.0.0.1",0),Fixture)
    worker=Thread(target=server.serve_forever,daemon=True)
    worker.start()
    config={"arm":"v0.2.1-exp","session_mode":"fresh","order":2,"issue":chain+"-noisy-witness",
            "base_commit":base,"remaining":90,"previous":{"after_tree":original},
            "relay":f"http://127.0.0.1:{server.server_port}","model":MODEL,"prompt":"Run the offline fixture."}
    try:
        with (OUT/"arm.log").open("w",encoding="utf-8") as trace:
            result=subprocess.run([sys.executable,"-B","/fullchain/arm.py"],input=json.dumps(config),text=True,
                                  stdout=trace,stderr=subprocess.STDOUT,timeout=110)
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
    assert result.returncode==0
    raw=OUT/"02"
    checkpoint=json.loads((raw/"checkpoint.json").read_text())
    events=(raw/"events.jsonl").read_text()
    rows=[json.loads(l) for l in (raw/"witness.jsonl").read_text().splitlines()]
    logs=[json.loads(l) for l in (raw/"witness-worker.jsonl").read_text().splitlines()]
    states={row["id"]:row["state"]["verdict"] for item in rows for row in item.get("rows",[])}
    assert checkpoint["complete"] and Fixture.calls==3
    assert states=={"quiet-pass":"PASS","intentional-fail":"FAIL"},states
    assert any(row.get("phase")=="settle" and "intentional-fail" in row.get("delivery",[]) for row in rows)
    assert logs and all("noise" in log["stdout"] and "noisy dependency" in log["stderr"] for log in logs)
    assert f"{symbol} must keep its previously verified public contract." in events
    assert "An unrelated contract must never be injected." not in events
    write(OUT/"summary.json",{"pass":True,"chain":chain,"network":"none","online_model_calls":0,
          "python":sys.version.split()[0],"states":states,"settle_fail_gate":True,"jit_relevance":True,"worker_logs":len(logs)})


if __name__=="__main__":
    main()
