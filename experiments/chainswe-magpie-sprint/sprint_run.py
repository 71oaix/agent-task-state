"""One isolated laboratory arm. The official runner and its accounting are read-only."""
import argparse
from datetime import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import time
import uuid

from sprint_relay import BASE_URL, DELAYS, MODEL, SEEDS, UPSTREAM_PORT, headers
from sprint_support import (HERE, OFFICIAL, REFERENCE, STATE, archive_issue, derive_author,
                            derive_integrated, docker, entries, grade, mount, read, remove, setup,
                            wait_relay, write)

ARMS = ("v0.0.0", "v0.1.0", "SH", "v0.2.0-integrated", "v0.2.1-exp")
CHAINS = ("woodwork", "babel", "dulwich")
PROBE_TOOLS = {"bash", "read", "edit", "write"}
PROBE_OUT = HERE / "artifacts/live-probe-qwen38-woodwork-1001"
THINKING_PROBE_OUT = HERE / "artifacts/live-probe-qwen38-thinking-on-1001"
THINKING_ABLATION_OUT = HERE / "artifacts/thinking-on-ablation"
CALIBRATION_OUT = HERE / "artifacts/param-calibration"


def integrity():
    before = read(HERE / "official-integrity-before.json")
    for file, expected in before.items():
        if hashlib.sha256((HERE.parents[1] / file).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Official asset hash changed during sprint: {file}")
    return len(before)


def detect(deadline=None, retry=False):
    route = read(HERE / "route.json")
    if ((route["base_url"], route["expected_model_id"], route["context_window"]) != (BASE_URL, MODEL, 65536)
            or not isinstance(route.get("thinking"), bool)):
        raise RuntimeError("Unexpected local route lock")
    for attempt in range((len(DELAYS) if retry else 0) + 1):
        if deadline and datetime.now().astimezone() >= deadline:
            raise TimeoutError("Deadline reached before model discovery")
        connection = http.client.HTTPConnection("127.0.0.1", UPSTREAM_PORT, timeout=5)
        try:
            connection.request("GET", "/v1/models", headers=headers())
            response = connection.getresponse()
            if response.status == 429 or response.status >= 500:
                raise ConnectionError(f"Laboratory model catalog HTTP {response.status}")
            if response.status != 200:
                raise RuntimeError(f"Laboratory model catalog HTTP {response.status}")
            catalog = json.loads(response.read(2_000_000))
        except (OSError, http.client.HTTPException):
            if not retry or attempt == len(DELAYS):
                raise
            if deadline and (deadline - datetime.now().astimezone()).total_seconds() <= DELAYS[attempt]:
                raise TimeoutError("Deadline reached while waiting for the laboratory tunnel")
            time.sleep(DELAYS[attempt])
        else:
            break
        finally:
            connection.close()
    models = catalog.get("data", [])
    if [row.get("id") for row in models] != [MODEL]:
        raise RuntimeError("Laboratory model mismatch: " + repr([row.get("id") for row in models]))
    actual = models[0]
    meta = actual.get("meta") or {}
    if meta.get("n_ctx") != route["context_window"] or meta.get("ftype") != "Q4_K - Medium":
        raise RuntimeError("Laboratory model context or quantization differs from the profile lock")
    return {**route, "model_id": actual["id"], "server_model_metadata": meta,
            "declared_not_reported_by_models": ["profile", "mtp_n", "llama_cpp_build"]}


def ledger_result(path, thinking_enabled=False):
    records = entries(path)
    attempts = [r for r in records if r["event"] == "attempt"]
    completed = [r for r in records if r["event"] == "completion"]
    auth = any(r.get("status") in (401, 403) for r in records if r["event"] == "http")
    unreachable = bool(attempts) and not any(r["event"] == "http" for r in records) and any(
        r.get("gateway_unreachable") for r in records)
    return {"attempts": len(attempts), "completed_responses": len(completed),
            "main_requests": len({r["request"] for r in attempts if r["role"] == "main"}),
            "diagnostic_requests": len({r["request"] for r in attempts if r["role"] == "diagnostic"}),
            "usage_receipts": sum(r["usage_reported"] for r in completed),
            "missing_usage": sum(not r["usage_reported"] for r in completed),
            "retries": sum(r["event"] == "transport_retry" for r in records),
            "provider_auth_failed": auth, "gateway_unreachable": unreachable,
            "thinking": {"thinking_enabled": thinking_enabled, "observed_responses": len(completed),
                         "reasoning_chars": sum(r["thinking"]["reasoning_chars"] for r in completed),
                         "max_reasoning_chars": max((r["thinking"]["reasoning_chars"] for r in completed), default=0),
                         "length_finishes": sum("length" in r["thinking"].get("finish_reasons", []) for r in completed),
                         "length_without_complete_tool_calls": sum(
                             r["thinking"].get("length_without_complete_tool_calls", False) for r in completed),
                         "tool_argument_parse_errors": sum(r["thinking"].get("tool_argument_parse_errors", 0) for r in completed),
                         "first_raw_response_excerpt": completed[0]["thinking"] if completed else None}}


def run_arm(chain, arm, mode, seed, out, probe=False, deadline=None, write_check=False, thinking="off",
            calibration=None, only_issue=None):
    integrity()
    out = out.resolve()
    if not out.is_relative_to(HERE / "artifacts"):
        raise ValueError("Output must be below the sprint artifacts directory")
    if calibration is not None and (not out.is_relative_to(CALIBRATION_OUT.resolve()) or thinking != "on"
                                    or mode != "fresh" or (seed != "s1" and only_issue != 1015)):
        raise ValueError("Calibration requires the isolated output and a supported fresh seed")
    if only_issue is not None and (calibration is None or (chain, only_issue) not in
                                  (("woodwork", 1015), ("woodwork", 1026), ("babel", 1132)) or arm != "v0.0.0"):
        raise ValueError("Single-task selection requires a frozen calibration target and pure Pi")
    if thinking == "on" and calibration is None and not (
        (probe and out == THINKING_PROBE_OUT.resolve()) or
        (write_check and out.parent == THINKING_PROBE_OUT.resolve()) or
        (not probe and not write_check and out.is_relative_to(THINKING_ABLATION_OUT.resolve()))
    ):
        raise ValueError("Thinking-on runs require the isolated ablation or probe output")
    out.mkdir(parents=True, exist_ok=False)
    raw, live, control = (out/name for name in ("raw","live","control"))
    for folder in (raw,live,control):
        folder.mkdir()
    journal = out/"provider.jsonl"
    journal.touch()
    summary = {"complete":False, "chain":chain,"arm":arm,"session_mode":mode,"seed":seed,
               "model":None,"probe":probe,"write_check":write_check,"thinking":thinking,"issues":[]}
    prefix = "magpie-sprint-" + uuid.uuid4().hex[:12]
    agent, relay, network = (prefix + suffix for suffix in ("-pi","-relay","-net"))
    elapsed = 0
    grade_seconds = 0
    resources = []
    try:
        route = detect(deadline=deadline, retry=not (probe or write_check))
        if calibration is not None:
            route.update({key: value for key, value in calibration.items() if key != "sampling"})
            route["sampling"] = {**route["sampling"], **calibration.get("sampling", {})}
        summary["model"] = route["model_id"]
        summary["route"] = {**route, "thinking": thinking == "on", "sampling": {**route["sampling"], "seed": SEEDS[seed]}}
        write(control/"route.json", summary["route"])
        binding = setup()[chain]
        selected = list(enumerate(binding["issues"], 1))
        if probe or write_check:
            selected = selected[:1]
        if only_issue is not None:
            selected = [(n, key) for n, key in selected if key.endswith("-" + str(only_issue))]
            if len(selected) != 1:
                raise ValueError("Missing frozen calibration issue")
        size = len(selected)
        question_seconds, arm_seconds, main_requests = (45, 45, 4) if write_check else (
            600, 600 if only_issue else size * 450, size * 60)
        summary["limits"] = {"question_seconds":question_seconds,"arm_seconds":arm_seconds,"main_requests":main_requests}
        mounts = mount(HERE/"sprint_arm.py","/fullchain/arm.py") + mount(live,"/out",True)
        for name in ("workspace.py","observe.ts"):
            mounts += mount(OFFICIAL/name, f"/fullchain/{name}")
        start_patches = []
        if only_issue and selected[0][0] > 1:
            predecessors = read(binding["grading_file"])["bug_fixes"][:selected[0][0] - 1]
            for index, predecessor in enumerate(predecessors, 1):
                source = control / f"predecessor-{index:02}.patch"
                source.write_bytes(predecessor["patch"].encode("utf-8"))
                target = f"/fullchain/predecessor-{index:02}.patch"
                start_patches.append(target)
                mounts += mount(source, target)
            summary["controlled_predecessors"] = [row["swebench_instance_id"] for row in predecessors]
        if arm != "v0.0.0":
            mounts += mount(REFERENCE,"/reference/state_harness_skills")
        if arm == "SH":
            author = control/"author"
            derive_author(author)
            mounts += mount(author,"/author")
        if arm in ("v0.1.0","v0.2.0-integrated","v0.2.1-exp"):
            mounts += mount(STATE/"v0.1.0/extension.ts","/baseline/extension.ts")
        if arm in ("v0.2.0-integrated","v0.2.1-exp"):
            if arm == "v0.2.0-integrated":
                integrated = derive_integrated(control/"integrated")
                instructions = OFFICIAL/"INTEGRATED_STATE.md"
            else:
                integrated = HERE/"v0.2.1-exp"
                instructions = integrated/"INTEGRATED_STATE.md"
            mounts += mount(integrated,"/integrated")+mount(instructions,"/fullchain/INTEGRATED_STATE.md")

        docker("network","create","--internal",network,stdout=subprocess.DEVNULL)
        resources.append(("network",network))
        relay_mount = mount(HERE/"sprint_relay.py","/relay.py")+mount(journal,"/provider.jsonl",True)+mount(live,"/out",True)
        relay_mount += mount(control/"route.json","/route.json")
        trace_arg = []
        if calibration is not None:
            trace = out/"reasoning_trace.jsonl"
            trace.touch()
            relay_mount += mount(trace, "/reasoning_trace.jsonl", True)
            trace_arg = ["/reasoning_trace.jsonl"]
        key_env = ["--env","LLAMA_SPRINT_API_KEY"] if os.environ.get("LLAMA_SPRINT_API_KEY") else []
        docker("create","--pull=never","--name",relay,"--network","bridge","--read-only","--cap-drop=ALL",
               "--security-opt=no-new-privileges",*key_env,*relay_mount,"--entrypoint","python",binding["pi"],
               "-B","/relay.py","/out/active-issue.json","/provider.jsonl",str(main_requests),seed,"/route.json",*trace_arg,
               stdout=subprocess.DEVNULL)
        resources.append(("container",relay))
        docker("network","connect","--alias","magpie-relay",network,relay)
        docker("start",relay,stdout=subprocess.DEVNULL)
        wait_relay(relay)
        docker("run","-d","--pull=never","--name",agent,"--network",network,*mounts,
               "--tmpfs","/tmp:rw,nosuid,nodev,mode=1777,size=1g","--cap-drop=ALL","--cap-add=SETUID",
               "--cap-add=SETGID","--cap-add=KILL","--security-opt=no-new-privileges","--pids-limit=192",
               "--entrypoint","sleep",binding["pi"],"infinity",stdout=subprocess.DEVNULL)
        resources.append(("container",agent))
        previous = None
        for number, issue in selected:
            remaining = min(question_seconds,arm_seconds-elapsed)
            if deadline:
                remaining = min(remaining,(deadline-datetime.now().astimezone()).total_seconds())
            if remaining <= 0:
                summary["stop"]="deadline"
                break
            prompt = binding["prompts"][issue]
            if probe:
                prompt += ("\n\nTool compatibility check for this run: use native read to inspect the source, "
                           "edit for the production change, bash for validation, and write if you add a test.")
                if thinking == "on":
                    prompt += (" For the probe, first use native write to create /testbed/fullchain-write-check.txt "
                               "containing exactly write-ok. The harness will remove this file before scoring.")
            if write_check:
                prompt = ("Check the native Pi write tool for the Woodwork #1001 probe. Use the write tool "
                          "to create /testbed/fullchain-write-check.txt containing exactly write-ok. "
                          "Do not modify any other file. After the tool call, report completion.")
            cfg={"arm":arm,"session_mode":mode,"order":number,"issue":issue,"base_commit":binding["base"],
                 "remaining":remaining,"previous":previous,"relay":"http://magpie-relay:3425",
                 "model":route["model_id"],"context_window":route["context_window"],
                 "max_output_tokens":route["max_output_tokens"],"prompt":prompt,"write_check":write_check,
                 "write_fixture":write_check or (probe and thinking == "on"), "start_patches":start_patches}
            with (raw/f"{number:02}-docker.log").open("wb") as log:
                docker("exec","-i",*([] if previous is None else ["-w","/testbed"]),agent,
                       "python","-B","/fullchain/arm.py",input=json.dumps(cfg).encode(),
                       stdout=log,stderr=subprocess.STDOUT,timeout=remaining+120)
            folder=archive_issue(live,raw,number,mode)
            checkpoint=read(folder/"checkpoint.json")
            elapsed+=checkpoint["agent_elapsed_ns"]/1e9
            patch=folder/"chain.patch"
            if checkpoint["chain_patch_sha256"]!=hashlib.sha256(patch.read_bytes()).hexdigest():
                raise RuntimeError("Checkpoint patch hash mismatch")
            if checkpoint["cwd"]!="/testbed" or checkpoint["workspace_violation"] or checkpoint["alternate_checkouts"]:
                raise RuntimeError("Worktree invariant failed")
            if write_check:
                if not checkpoint["temporary_write_verified"] or patch.stat().st_size:
                    raise RuntimeError("Native write check did not produce the expected temporary file and empty patch")
            else:
                start=time.monotonic()
                score_path=out/"scores"/f"{number:02}"
                score=grade(binding,score_path,"candidate",patch,number)
                grade_seconds+=time.monotonic()-start
                if score["network"]!="none" or score["candidate_sha256"]!=checkpoint["chain_patch_sha256"]:
                    raise RuntimeError("Offline scoring receipt mismatch")
                checkpoint["score"]=score_path.relative_to(out).as_posix()+"/summary.json"
            tools = [r for r in entries(folder/"events.jsonl") if r.get("type")=="tool_execution_end"]
            checkpoint["tool_calls"]=len(tools)
            checkpoint["successful_tool_names"]=sorted({r["toolName"] for r in tools if r.get("toolName") and not r.get("isError")})
            summary["issues"].append(checkpoint)
            write(out/"summary.json",summary)
            if not checkpoint["complete"]:
                break
            previous={k:checkpoint[k] for k in ("after_tree","session_file")
                      if mode=="continue" or k=="after_tree"}
        sessions={r["session_id"] for r in summary["issues"]}
        summary["complete"]=(len(summary["issues"])==size and all(r["complete"] for r in summary["issues"])
                             and len(sessions)==(1 if mode=="continue" else size))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        summary["error"]=str(error)
        summary["gateway_unreachable"]=isinstance(error,(ConnectionError,TimeoutError,http.client.HTTPException))
    except KeyboardInterrupt:
        summary["stop"] = "interrupted"
        raise
    finally:
        (live/"active-issue.json").unlink(missing_ok=True)
        for kind,name in reversed(resources):
            remove(kind,name)
        leftovers=[name for kind,name in resources if subprocess.run(
            ["docker",kind,"inspect",name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0]
        summary.update({"resources_removed":not leftovers,"leftovers":leftovers,
                        "agent_seconds":round(elapsed,3),"grade_wall_seconds":round(grade_seconds,3),
                        "ledger":ledger_result(journal, thinking == "on")})
        if not leftovers:
            archive_issue(live,raw,len(summary["issues"])+1,mode)
        summary["complete"] &= not leftovers
        if probe:
            summary["probe_passed"] = probe_passed(summary)
        summary["official_hashes_verified"]=integrity()
        write(out/"summary.json",summary)
    return summary


def probe_passed(summary):
    issues = summary.get("issues", [])
    ledger = summary.get("ledger", {})
    thinking = ledger.get("thinking", {})
    tools = set(issues[0].get("successful_tool_names", [])) if len(issues) == 1 else set()
    if summary.get("native_write_followup", {}).get("passed") is True:
        tools.add("write")
    if summary.get("thinking") == "on":
        thinking_ok = (thinking.get("thinking_enabled") is True and thinking.get("reasoning_chars", 0) > 0 and
                       thinking.get("length_without_complete_tool_calls") == 0 and
                       thinking.get("tool_argument_parse_errors") == 0 and
                       (issues and (issues[0].get("temporary_write_verified") or
                                    summary.get("native_write_followup", {}).get("passed") is True)))
    else:
        thinking_ok = thinking.get("max_reasoning_chars") == 0
    return (summary.get("complete") is True and summary.get("resources_removed") is True and
            summary.get("probe") is True and
            (summary.get("chain"), summary.get("arm"), summary.get("model")) == ("woodwork", "v0.0.0", MODEL) and
            len(issues) == 1 and issues[0].get("issue") == "alteryx__woodwork-1001" and
            PROBE_TOOLS <= tools and bool(issues[0].get("score")) and
            ledger.get("provider_auth_failed") is False and
            thinking.get("observed_responses", 0) > 0 and bool(thinking_ok))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--detect",action="store_true")
    cli.add_argument("--probe",action="store_true")
    cli.add_argument("--probe-write-check",action="store_true")
    cli.add_argument("--thinking",choices=("off","on"),default="off")
    cli.add_argument("--chain",choices=CHAINS)
    cli.add_argument("--arm",choices=ARMS)
    cli.add_argument("--session-mode",choices=("fresh","continue"),default="fresh")
    cli.add_argument("--seed",choices=SEEDS,default="s1")
    cli.add_argument("--out",type=Path)
    args=cli.parse_args()
    if args.detect:
        print(json.dumps(detect(),indent=2))
        return
    if args.probe_write_check:
        probe_out = THINKING_PROBE_OUT if args.thinking == "on" else PROBE_OUT
        path = probe_out / "summary.json"
        original = read(path)
        if probe_passed(original) or not probe_passed({**original, "native_write_followup": {"passed": True}}):
            cli.error("The saved Woodwork probe must have passed every check except native write")
        result = run_arm("woodwork","v0.0.0","fresh","s1",probe_out/"write-check-in-tree",
                         write_check=True,thinking=args.thinking)
        ledger = result["ledger"]
        stats = ledger["thinking"]
        expected_reasoning = stats["reasoning_chars"] > 0 if args.thinking == "on" else stats["max_reasoning_chars"] == 0
        passed = (result["complete"] and result["model"] == original["model"] and result["official_hashes_verified"] == 7
                  and not ledger["provider_auth_failed"] and ledger["thinking"]["observed_responses"] > 0
                  and expected_reasoning and not stats["length_without_complete_tool_calls"]
                  and not stats["tool_argument_parse_errors"]
                  and result["issues"][0]["temporary_write_verified"]
                  and "write" in result["issues"][0]["successful_tool_names"])
        earlier = original.get("native_write_followup")
        if earlier:
            original["native_write_initial_attempt"] = earlier
        original["native_write_followup"] = {
            "passed": passed, "receipt": "write-check-in-tree/summary.json", "ledger": ledger}
        original["probe_passed"] = probe_passed(original)
        write(path, original)
        print(json.dumps(original["native_write_followup"]))
        raise SystemExit(0 if passed else 1)
    if not args.out or not args.chain or not args.arm:
        cli.error("--chain, --arm, and --out are required for an arm")
    if args.probe and (args.chain,args.arm,args.seed)!=("woodwork","v0.0.0","s1"):
        cli.error("The live probe only permits woodwork #1001, pure Pi, seed s1")
    result=run_arm(args.chain,args.arm,args.session_mode,args.seed,args.out,args.probe,thinking=args.thinking)
    print(json.dumps({k:result[k] for k in ("complete","model","resources_removed","ledger")}))
    if not result["complete"] or (args.probe and not result["probe_passed"]):
        raise SystemExit(1)


if __name__=="__main__":
    main()
