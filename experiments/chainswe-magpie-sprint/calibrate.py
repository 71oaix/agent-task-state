"""Bounded two-task calibration of the laboratory model."""
import argparse
from collections import Counter
import hashlib
import http.client
import json
import re
from statistics import median
import time
import zlib

from sprint_relay import MODEL, UPSTREAM_PORT, headers, stream_bytes
from sprint_run import CALIBRATION_OUT, detect, integrity, run_arm
from sprint_support import HERE, entries, read, write


PRESETS = {
    1: ("medium", 2048, 8192, 0.2, 0.0),
    2: ("medium", 2560, 12288, 0.6, 0.2),
    3: ("low", 1536, 8192, 0.6, 0.2),
}
TARGETS = (("woodwork", 1026), ("babel", 1132))


def preset(number):
    effort, budget, limit, temperature, presence = PRESETS[number]
    return {"reasoning_effort": effort, "reasoning_budget_tokens": budget, "max_output_tokens": limit,
            "sampling": {"temperature": temperature, "presence_penalty": presence, "top_k": 20,
                         "top_p": 0.95, "min_p": 0.05}}


def archive_integrity():
    root = HERE / "artifacts"
    digest = hashlib.sha256()
    files = sorted(path for directory in ("overnight", "thinking-on-ablation")
                   for path in (root / directory).rglob("*") if path.is_file())
    for path in files:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return {"count": len(files), "sha256": digest.hexdigest(), "official_hashes_verified": integrity()}


def post(path, payload, decode):
    conn = http.client.HTTPConnection("127.0.0.1", UPSTREAM_PORT, timeout=12)
    try:
        conn.request("POST", path, json.dumps(payload), headers=headers())
        response = conn.getresponse()
        if response.status != 200:
            return {"status": response.status, "error": response.read(1500).decode(errors="replace")}
        return {"status": 200, **decode(response)}
    finally:
        conn.close()


def interface():
    detect()
    out = CALIBRATION_OUT / "interface"
    out.mkdir(parents=True, exist_ok=False)
    write(CALIBRATION_OUT / "integrity-before.json", archive_integrity())
    prompt = ("Exactly how many 9-digit integers using each of 1 through 9 once have no adjacent digits "
              "differing by 1 and no prime-valued sum of any three consecutive digits? Derive an exact "
              "count by setting up a recurrence, manually evaluating or checking several nontrivial "
              "cases and using an independent consistency check. Give a short final answer.")
    sampling = {**preset(1)["sampling"], "seed": 1}
    results = []
    for label, effort, budget in (("default-xhigh", None, None), ("budget-512", None, 512),
                                   ("medium", "medium", None)):
        parameters = {**sampling, "max_tokens": 896, "chat_template_kwargs": {"enable_thinking": True}}
        if effort:
            parameters["chat_template_kwargs"]["reasoning_effort"] = effort
        if budget is not None:
            parameters["reasoning_budget_tokens"] = budget
        capture = []

        def decode(response):
            _, usage, evidence = stream_bytes(response, lambda: True, True, capture)
            return {"usage": usage, "thinking": evidence}

        start = time.monotonic()
        request = {"model": MODEL, "messages": [{"role": "user", "content": prompt}],
                   "stream": True, "stream_options": {"include_usage": True}, **parameters}
        try:
            result = post("/v1/chat/completions", request, decode)
        except (OSError, http.client.HTTPException, ValueError) as error:
            result = {"error": str(error)}
        elapsed = round(time.monotonic() - start, 3)
        thoughts = "".join(delta.get("reasoning_content") or "" for delta in capture)
        visible = "".join(delta.get("content") or "" for delta in capture)
        row = {"label": label, "parameters": parameters, "elapsed": elapsed, "deltas": capture, **result}
        write(out / (label + ".json"), row)
        tokenization = post("/tokenize", {"content": thoughts, "add_special": False},
                            lambda response: {"tokens": json.load(response)["tokens"]}) if thoughts else {}
        count = len(tokenization.get("tokens", [])) if tokenization.get("status") == 200 else None
        results.append({"label": label, "status": result.get("status"), "elapsed": elapsed, "reasoning_tokens": count,
                        "content_chars": len(visible), "thinking": result.get("thinking"), "error": result.get("error")})
        write(out / "summary.json", {"results": results})
        if result.get("status") in (401, 403) or result.get("status") is None:
            break
    report = interface_summary(results)
    write(out / "summary.json", report)
    print(json.dumps(report))


def interface_summary(results):
    by_label = {row["label"]: row for row in results}
    xhigh = by_label.get("default-xhigh", {}).get("reasoning_tokens")
    bounded = by_label.get("budget-512", {})
    count = bounded.get("reasoning_tokens")
    # The short probe can exhaust the overall response cap after it switches to visible output.
    passed = (xhigh is not None and xhigh > 575 and count is not None and 450 <= count <= 575
              and bounded["content_chars"] > 0)
    return {"results": results, "single_request_budget_verified": passed}


def analyze(out, summary):
    traces = [row for row in entries(out / "reasoning_trace.jsonl") if row["status"] == 200]
    completed = {(row["request"], row["retry"]) for row in entries(out / "provider.jsonl")
                 if row["event"] == "completion"}
    traces = [row for row in traces if (row["request"], row["retry"]) in completed]
    stats = []
    lengths = []
    for row in traces:
        thought = "".join(d.get("reasoning_content") or d.get("reasoning") or "" for d in row["deltas"])
        lengths.append(len(thought))
        if thought:
            tail = thought[-4000:]
            pairs = Counter(tail[i:i + 80] for i in range(max(0, len(tail) - 79)))
            compressed = len(zlib.compress(tail.encode())) / len(tail.encode())
            stats.append({"request": row["request"], "chars": len(thought), "tail_zlib_ratio": round(compressed, 4),
                          "peak_80_char_repetition": max(pairs.values(), default=0),
                          "mechanical": compressed < 0.17 and max(pairs.values(), default=0) >= 8})
    loops = []
    scores = []
    for issue in summary["issues"]:
        folder = out / "raw" / f'{issue["order"]:02}'
        previous = {}
        recent = []
        for row in entries(folder / "events.jsonl"):
            kind = row.get("type")
            if kind == "tool_execution_start":
                previous[row["toolCallId"]] = row
            if kind != "tool_execution_end":
                continue
            call = previous.pop(row.get("toolCallId"), {})
            tool = call.get("toolName")
            command = call.get("args", {}).get("command", "")
            readonly = tool == "read" or (tool == "bash" and not re.search(
                r"(?m)(?:^|[; &|])(?:edit|sed -i|rm|mv|cp|touch|git (?:apply|stash|checkout|restore))\b|\.write(?:_text|_bytes)?\(", command))
            if not readonly:
                recent.clear()
                continue
            signature = json.dumps((tool, call.get("args"), row.get("result", {}).get("content")), sort_keys=True)
            recent.append(signature)
            for period in (1, 2, 3):
                if len(recent) >= period * 8 and recent[-period * 8:] == recent[-period:] * 8:
                    loops.append({"issue": issue["issue"], "period": period, "tool_call_id": row.get("toolCallId")})
                    break
        score = read(out / issue["score"])
        scores.append({"issue": issue["issue"], "fix": [score["fix"]["passed"], score["fix"]["total"]],
                       "stable": [score["stable"]["passed"], score["stable"]["total"]], "network": score["network"]})
    thinking = summary["ledger"]["thinking"]
    report = {"complete": summary["complete"], "seconds": summary["agent_seconds"],
              "requests": summary["ledger"]["main_requests"], "scores": scores, "thinking": thinking,
              "reasoning_chars_median": median(lengths) if lengths else 0,
              "reasoning_chars_peak": max(lengths, default=0),
              "loop_hits": loops[:5], "mechanical_hits": [r for r in stats if r["mechanical"]],
              "trace_completed": len(traces), "per_request": stats}
    report["pass"] = bool(summary["complete"] and scores and scores[-1]["fix"][0] == scores[-1]["fix"][1]
                          and not thinking["length_finishes"] and not thinking["length_without_complete_tool_calls"]
                          and not loops and not report["mechanical_hits"] and stats
                          and len(traces) == summary["ledger"]["completed_responses"])
    write(out / "assessment.json", report)
    print(json.dumps({k: v for k, v in report.items() if k not in ("per_request","thinking")}), flush=True)
    return report


def run(number, smoke):
    if not read(CALIBRATION_OUT / "interface/summary.json").get("single_request_budget_verified"):
        raise RuntimeError("The per-request hard budget must be verified or a separately authorized server profile used")
    if smoke:
        if not all(read(CALIBRATION_OUT / f"方案{number}" / f"{chain}-{issue}" / "assessment.json")["pass"]
                   for chain, issue in TARGETS):
            raise RuntimeError("Both calibration targets must pass before the full-chain smoke")
        out = CALIBRATION_OUT / "winner-woodwork-smoke"
        summary = run_arm("woodwork", "v0.2.1-exp", "fresh", "s1", out, thinking="on", calibration=preset(number))
        analyze(out, summary)
    else:
        for chain, issue in TARGETS:
            out = CALIBRATION_OUT / f"方案{number}" / f"{chain}-{issue}"
            summary = run_arm(chain, "v0.0.0", "fresh", "s1", out, thinking="on",
                              calibration=preset(number), only_issue=issue)
            analyze(out, summary)
    after = archive_integrity()
    if after != read(CALIBRATION_OUT / "integrity-before.json"):
        raise RuntimeError("Protected archive integrity changed")
    write(CALIBRATION_OUT / "integrity-after.json", after)


def compare_sampling():
    if not read(CALIBRATION_OUT / "interface/summary.json").get("single_request_budget_verified"):
        raise RuntimeError("The laboratory reasoning budget needs a verified receipt")
    protected = archive_integrity()
    if protected != read(CALIBRATION_OUT / "integrity-after.json"):
        raise RuntimeError("Protected archive integrity changed since calibration")
    root = CALIBRATION_OUT / "sampling-ablation"
    root.mkdir(exist_ok=False)
    current = preset(2)
    current["sampling"]["repeat_penalty"] = 1.0
    official = {**current, "sampling": {**current["sampling"], "temperature": 1.0,
                                       "min_p": 0.0, "presence_penalty": 0.0}}
    configs = {"preset-2": current, "qwen-official": official}
    sequence = [("s1", "preset-2"), ("s1", "qwen-official"),
                ("s2", "qwen-official"), ("s2", "preset-2")]
    plan = {"chain": "woodwork", "issue": 1015, "arm": "v0.0.0", "session_mode": "fresh",
            "start": "frozen upstream #1001 production patch on chain base",
            "profiles": configs, "sequence": sequence, "integrity_before": protected}
    write(root / "plan.json", plan)
    rows = []
    for seed, label in sequence:
        output = root / f"{seed}-{label}"
        print(f"Starting {output.name}", flush=True)
        result = run_arm("woodwork", "v0.0.0", "fresh", seed, output, thinking="on",
                         calibration=configs[label], only_issue=1015)
        assessment = analyze(output, result)
        issue = result["issues"][0] if result["issues"] else {}
        rows.append({"seed": seed, "profile": label, "start_tree": issue.get("before_tree"),
                     "resources_removed": result["resources_removed"], "receipt": output.name + "/summary.json",
                     "assessment": output.name + "/assessment.json",
                     **{k: v for k, v in assessment.items() if k != "per_request"}})
        write(root / "summary.json", {"complete": False, "arms": rows, "plan": "plan.json"})
    after = archive_integrity()
    if after != protected:
        raise RuntimeError("Protected archive integrity changed during sampling comparison")
    trees = {row["start_tree"] for row in rows}
    if len(trees) != 1 or None in trees:
        raise RuntimeError("Sampling arms did not start at the same verified code tree")
    write(root / "summary.json", {"complete": True, "arms": rows, "plan": "plan.json", "integrity_after": after})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("interface", "candidate", "smoke", "sampling"))
    parser.add_argument("--preset", type=int, choices=PRESETS, default=1)
    args = parser.parse_args()
    if args.stage == "interface":
        interface()
    elif args.stage == "sampling":
        compare_sampling()
    else:
        run(args.preset, args.stage == "smoke")
