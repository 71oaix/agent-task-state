"""Loopback regression for laboratory relay transport, with no upstream connection."""
from http.client import HTTPConnection
from http.server import HTTPServer
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
from unittest.mock import patch

from sprint_relay import DELAYS, MODEL, Relay, stream_bytes


def main():
    class SplitThinking:
        def __init__(self):
            chunks = [
                {"reasoning_content": "abc", "content": "<thi"},
                {"content": "nk>def</th"},
                {"content": "ink>visible", "tool_calls": [
                    {"index": 0, "function": {"name": "read", "arguments": '{"path":'}}]},
                {"tool_calls": [{"index": 0, "function": {"arguments": '"/testbed/a"}'}}]},
            ]
            rows = [{"choices": [{"index": 0, "delta": delta}]} for delta in chunks]
            rows += [{"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}]},
                     {"choices": [{"index": 1, "delta": {"content": "<think>ghi"}, "finish_reason": "length"}]}]
            self.stream = io.BytesIO(b"".join(b"data: " + json.dumps(r).encode() + b"\n\n" for r in rows)
                                     + b"data: [DONE]\n\n")

        def getheader(self, name):
            return "text/event-stream"

        def readline(self, size):
            return self.stream.readline(size)

    capture = []
    body, _, witness = stream_bytes(SplitThinking(), lambda: True, thinking_enabled=True, capture=capture)
    forwarded = b"".join(body)
    assert witness["thinking_enabled"] and witness["reasoning_chars"] == 9
    assert witness["finish_reasons"] == ["tool_calls", "length"]
    assert witness["length_without_complete_tool_calls"] and not witness["tool_argument_parse_errors"]
    assert b"visible" in forwarded and b"tool_calls" in forwarded
    assert all(value not in forwarded for value in (b"reasoning_content", b"<think>", b">ghi"))
    assert capture[0]["reasoning_content"] == "abc"
    assert "".join(delta.get("content", "") for delta in capture) == "<think>def</think>visible<think>ghi"
    assert capture[2]["tool_calls"][0]["function"]["arguments"] == '{"path":'

    class Answer:
        def __init__(self, status):
            self.status=status
            chunk={"choices":[{"delta":{"content":"OK","reasoning_content":"hidden",
                                       "tool_calls":[{"index":0,"function":{"name":"read","arguments":"{}"}}]},
                               "finish_reason":"tool_calls"}],
                   "usage":{"prompt_tokens":7,"completion_tokens":2,"total_tokens":9}}
            self.stream=io.BytesIO(b"data: "+json.dumps(chunk).encode()+b"\n\ndata: [DONE]\n\n")
        def getheader(self,name):
            return "text/event-stream"
        def readline(self,size):
            return self.stream.readline(size)

    sequence=iter([429,503,TimeoutError(),429,500,ConnectionResetError(),200,200])
    class Transport:
        def __init__(self,host,port,timeout):
            assert (host,port)==("host.docker.internal",18080)
        def request(self, verb, address, body, headers):
            payload=json.loads(body)
            assert verb=="POST" and address=="/v1/chat/completions" and payload["model"]==MODEL
            assert payload["seed"]==2 and payload["stream"] and "thinking" not in payload
            enabled = sent[0] == len(DELAYS) + 1
            assert payload["chat_template_kwargs"]=={"enable_thinking":enabled} and payload["max_tokens"]==8192
            sent[0] += 1
        def getresponse(self):
            status=next(sequence)
            if isinstance(status,Exception):
                raise status
            return Answer(status)
        def close(self):
            pass

    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/"01").mkdir()
        Relay.marker=root/"active-issue.json"
        Relay.marker.write_text(json.dumps({"issue":"fixture","order":1,"deadline":time.monotonic()+600}))
        Relay.ledger=root/"provider.jsonl"
        Relay.limit=1
        Relay.seed=2
        Relay.model=MODEL
        Relay.config={"sampling":{"temperature":0.2},"max_output_tokens":8192}
        server=HTTPServer(("127.0.0.1",0),Relay)
        server.main_calls=server.logical=0
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        delay=[]
        sent=[0]
        try:
            with patch("sprint_relay.http.client.HTTPConnection",Transport), patch("sprint_relay.time.sleep",delay.append):
                for role in ("main", "diagnostic/fixture"):
                    Relay.config["thinking"] = role.startswith("diagnostic")
                    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                    conn.request("POST",f"/{role}/v1/chat/completions",json.dumps(
                        {"model":MODEL,"messages":[{"role":"user","content":"fixture"}],"thinking":True}))
                    response=conn.getresponse()
                    body=response.read()
                    assert response.status==200 and b"[DONE]" in body and b"tool_calls" in body
                    assert b"reasoning_content" not in body and b"hidden" not in body
                    conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        rows=[json.loads(line) for line in Relay.ledger.read_text().splitlines()]
    assert delay==list(DELAYS) and server.main_calls==1
    assert len([row for row in rows if row["event"]=="attempt"])==8
    assert rows[-1]["usage_reported"] and rows[-1]["usage"]["total"]==9
    assert [(r["role"], r["thinking"]["reasoning_chars"]) for r in rows if r["event"]=="completion"] == [
        ("main",6), ("diagnostic",6)]
    assert [r["thinking"]["thinking_enabled"] for r in rows if r["event"]=="completion"] == [False, True]
    print(json.dumps({"pass":True,"online_model_calls":0,"main_requests":server.main_calls,
                      "delay_seconds":delay,"provider":rows},indent=2))


if __name__=="__main__":
    main()
