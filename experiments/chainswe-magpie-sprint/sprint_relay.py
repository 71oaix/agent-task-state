"""Serial OpenAI-compatible relay for the laboratory llama.cpp tunnel."""
import http.client
import json
import os
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import sys
import time

MODEL = "qwen3.8-27b"
UPSTREAM_PORT = 18080
BASE_URL = f"http://127.0.0.1:{UPSTREAM_PORT}/v1"
DELAYS = (5, 10, 20, 40, 60, 60)
SEEDS = {"s1": 1, "s2": 2}
GENERATION_FIELDS = frozenset(("temperature", "top_p", "top_k", "min_p", "seed", "presence_penalty",
    "repeat_penalty", "frequency_penalty", "max_tokens", "chat_template_kwargs", "reasoning_budget_tokens"))


def headers():
    return {"Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ.get("LLAMA_SPRINT_API_KEY", "local-no-auth")}


def usage_fields(data):
    if not isinstance(data, dict):
        return {}
    detail = data.get("prompt_tokens_details") or {}
    return {"input": data.get("prompt_tokens"), "cached": detail.get("cached_tokens", data.get("prompt_cache_hit_tokens")),
            "output": data.get("completion_tokens"), "total": data.get("total_tokens")}


def stream_bytes(response, alive, thinking_enabled=False, capture=None):
    """Buffer each attempt so partial tool calls cannot be replayed after a retry."""
    evidence = {"thinking_enabled": thinking_enabled, "reasoning_chars": 0, "raw_delta_fields": [],
                "raw_reasoning_keys": [], "raw_content_prefix": "", "finish_reasons": [],
                "length_without_complete_tool_calls": False, "tool_argument_parse_errors": 0}
    choices = {}

    def inspect_choice(choice):
        delta = choice.get("delta", {})
        index = choice.get("index", 0)
        if capture is not None:
            capture.append({"index": index, "finish_reason": choice.get("finish_reason"),
                            **{key: delta[key] for key in ("reasoning_content", "reasoning", "content", "tool_calls")
                               if key in delta}})
        state = choices.setdefault(index, {"content": [], "tools": {}, "finish": None})
        evidence["raw_delta_fields"] = sorted(set(evidence["raw_delta_fields"]) | delta.keys())
        for key in ("reasoning_content", "reasoning"):
            if key in delta:
                if key not in evidence["raw_reasoning_keys"]:
                    evidence["raw_reasoning_keys"].append(key)
                value = delta.pop(key)
                if value:
                    evidence["reasoning_chars"] += len(value) if isinstance(value, str) else len(json.dumps(value))
        if isinstance(delta.get("content"), str):
            evidence["raw_content_prefix"] = (evidence["raw_content_prefix"] + delta["content"])[:160]
            state["content"].append(delta)
        for call in delta.get("tool_calls") or []:
            tool = state["tools"].setdefault(call.get("index", 0), {"name": "", "arguments": ""})
            function = call.get("function") or {}
            for key in tool:
                tool[key] += function.get(key) or ""
        if choice.get("finish_reason") is not None:
            state["finish"] = choice["finish_reason"]

    def finalize():
        for state in choices.values():
            finish = state["finish"]
            if finish is not None:
                evidence["finish_reasons"].append(finish)
            content = state["content"]
            raw = "".join(delta["content"] for delta in content)
            # SSE can split the delimiters themselves across deltas.
            tag = re.compile(r"<think>(.*?)(?:</think>|\Z)", re.DOTALL | re.IGNORECASE)
            parts = tag.findall(raw)
            if parts:
                evidence["reasoning_chars"] += sum(map(len, parts))
                evidence["raw_reasoning_keys"].append("inline_think")
                content[0]["content"] = tag.sub("", raw)
                for delta in content[1:]:
                    delta["content"] = ""
            invalid = 0
            for tool in state["tools"].values():
                try:
                    valid = bool(tool["name"]) and isinstance(json.loads(tool["arguments"]), dict)
                except ValueError:
                    valid = False
                invalid += not valid
            evidence["tool_argument_parse_errors"] += invalid
            if finish == "length" and (not state["tools"] or invalid):
                evidence["length_without_complete_tool_calls"] = True

    if "application/json" in (response.getheader("Content-Type") or ""):
        full = json.loads(response.read(8_000_000))
        chunks = []
        for choice in full["choices"]:
            delta = dict(choice["message"])
            if delta.get("tool_calls"):
                delta["tool_calls"] = [{"index": n, **call} for n, call in enumerate(delta["tool_calls"])]
            item = {"index": choice["index"], "delta": delta, "finish_reason": choice.get("finish_reason")}
            inspect_choice(item)
            chunks.append(item)
        finalize()
        usage = full.get("usage")
        chunk = {**full, "object": "chat.completion.chunk", "choices": chunks}
        return [b"data: " + json.dumps(chunk).encode() + b"\n\n", b"data: [DONE]\n\n"], usage, evidence
    lines, size, done, usage, finished = [], 0, False, None, False
    while alive():
        line = response.readline(8_000_000)
        if not line:
            break
        size += len(line)
        if size > 16_000_000:
            raise RuntimeError("Response exceeded buffer limit")
        if line.startswith(b"data:"):
            data = line[5:].strip()
            if data == b"[DONE]":
                lines.append(line)
                done = True
                break
            chunk = json.loads(data)
            if chunk.get("error"):
                raise RuntimeError("Upstream SSE error")
            for choice in chunk.get("choices", []):
                inspect_choice(choice)
            line = chunk
            usage = chunk.get("usage") or usage
            finished |= any(choice.get("finish_reason") is not None for choice in chunk.get("choices", []))
        lines.append(line)
    if not done:
        if not finished or not alive():
            raise http.client.IncompleteRead(b"")
        lines.append(b"\ndata: [DONE]\n\n")
    finalize()
    lines = [b"data: " + json.dumps(line).encode() + b"\n" if isinstance(line, dict) else line for line in lines]
    return lines, usage, evidence


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def record(self, event, **data):
        with self.ledger.open("a", encoding="utf-8") as dest:
            print(json.dumps({"time": datetime.now().astimezone().isoformat(), "role": self.role,
                "model": self.model, "issue": self.window["issue"], "event": event, **data}), file=dest, flush=True)
            os.fsync(dest.fileno())

    def active(self):
        try:
            return json.loads(self.marker.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    def remaining(self):
        return max(0, self.window["deadline"]-time.monotonic()) if self.active()==self.window else 0

    def violation(self):
        return (self.issue_dir / "workspace-violation").is_file()

    def do_POST(self):
        route = re.fullmatch(r"/(main|diagnostic/([\w-]+))/v1/chat/completions", self.path)
        if not route:
            self.send_error(404)
            return
        self.role = "diagnostic" if route[2] else "main"
        self.window = self.active()
        if not self.window or not self.remaining():
            self.send_error(403)
            return
        self.issue_dir = self.marker.parent / ("%02d" % self.window["order"])
        if self.violation():
            self.send_error(403)
            return
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 8_000_000:
                raise ValueError()
            payload = json.loads(self.rfile.read(length))
            if payload.get("model") != self.model or not isinstance(payload.get("messages"), list):
                raise ValueError()
        except (ValueError, TypeError, AttributeError, KeyError):
            self.send_error(400)
            return
        for item in ("thinking", "reasoning_effort", "reasoning", "store", "max_completion_tokens"):
            payload.pop(item, None)
        if payload.get("tool_choice") == "auto":
            payload.pop("tool_choice")
        payload.update(stream=True, stream_options={"include_usage": True})
        payload.update(self.config["sampling"], seed=self.seed,
                       chat_template_kwargs={"enable_thinking": self.config.get("thinking", False)})
        payload.pop("reasoning_budget_tokens", None)
        for key in ("reasoning_effort", "reasoning_budget_tokens"):
            if key in self.config and payload["chat_template_kwargs"]["enable_thinking"]:
                if key == "reasoning_effort":
                    payload["chat_template_kwargs"][key] = self.config[key]
                else:
                    payload[key] = self.config[key]
        output_cap = self.config["max_output_tokens"]
        requested = payload.get("max_tokens")
        payload["max_tokens"] = min(requested, output_cap) if isinstance(requested, int) and requested > 0 else output_cap
        if self.role == "main":
            if self.server.main_calls >= self.limit:
                self.record("local_limit", status=429)
                self.send_error(429)
                return
            self.server.main_calls += 1
        self.server.logical += 1
        inflight = self.issue_dir / "provider-inflight"
        inflight.touch()
        last = 502
        try:
            for retry in range(len(DELAYS)+1):
                if self.violation() or not self.remaining():
                    last = 403
                    break
                last, body = self.attempt(payload, self.server.logical, retry, route[2])
                if self.violation():
                    last = 403
                    break
                if body is not None:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    try:
                        self.wfile.writelines(body)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    return
                if last != 429 and last < 500 or retry >= len(DELAYS) or self.remaining() <= DELAYS[retry]:
                    break
                self.record("transport_retry", request=self.server.logical, after_seconds=DELAYS[retry], status=last)
                time.sleep(DELAYS[retry])
            self.send_error(last)
        finally:
            try:
                inflight.unlink()
            except FileNotFoundError:
                pass

    def attempt(self, payload, logical, retry, diagnostic):
        conn = http.client.HTTPConnection("host.docker.internal", UPSTREAM_PORT,
                                          timeout=max(0.05, min(120, self.remaining())))
        status = None
        capture = [] if self.trace is not None else None
        parameters = {key: value for key, value in payload.items() if key in GENERATION_FIELDS}
        self.record("attempt", request=logical, retry=retry, diagnostic_id=diagnostic,
                    thinking_enabled=payload["chat_template_kwargs"]["enable_thinking"])
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(payload), headers=headers())
            response = conn.getresponse()
            status = response.status
            self.record("http", request=logical, retry=retry, status=status, diagnostic_id=diagnostic)
            if status != 200:
                return status if status >= 400 else 400, None
            body, usage, thinking = stream_bytes(
                response, lambda: self.remaining() > 0, payload["chat_template_kwargs"]["enable_thinking"], capture)
            self.record("completion", request=logical, retry=retry, diagnostic_id=diagnostic,
                        usage=usage_fields(usage), usage_reported=bool(usage), thinking=thinking)
            return 200, body
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, RuntimeError) as error:
            self.record("transport_error", request=logical, retry=retry, error=type(error).__name__,
                        gateway_unreachable=status is None and isinstance(error, OSError))
            return 502, None
        finally:
            conn.close()
            if capture is not None:
                row = {"request": logical, "retry": retry, "issue": self.window["issue"], "role": self.role,
                       "status": status, "parameters": parameters, "deltas": capture}
                with self.trace.open("a", encoding="utf-8") as dest:
                    print(json.dumps(row, ensure_ascii=False), file=dest, flush=True)
                    os.fsync(dest.fileno())

    trace = None


if __name__ == "__main__":
    Relay.marker = Path(sys.argv[1])
    Relay.ledger = Path(sys.argv[2])
    Relay.limit = int(sys.argv[3])
    Relay.seed = SEEDS[sys.argv[4]]
    Relay.config = json.loads(Path(sys.argv[5]).read_text(encoding="utf-8"))
    Relay.trace = Path(sys.argv[6]) if len(sys.argv) > 6 else None
    Relay.model = Relay.config["model_id"]
    server = HTTPServer(("0.0.0.0", 3425), Relay)
    server.main_calls = server.logical = 0
    server.serve_forever()
