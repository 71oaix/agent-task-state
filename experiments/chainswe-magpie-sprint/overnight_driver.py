"""Deterministic laboratory queue. Run only after the one-probe handover."""
import argparse
from datetime import datetime, time, timedelta
import json
import os
from pathlib import Path

from sprint_run import (CHAINS, PROBE_OUT, THINKING_ABLATION_OUT, THINKING_PROBE_OUT,
                        detect, integrity, probe_passed, run_arm)
from sprint_support import HERE, read, write


def queue(profile="overnight"):
    jobs = [(1, c, a, "fresh", "s1") for a in ("v0.0.0", "v0.2.0-integrated", "v0.2.1-exp") for c in CHAINS]
    jobs += [(2, c, a, "fresh", "s1") for a in ("v0.1.0", "SH") for c in CHAINS]
    jobs += [(3, "babel", a, "continue", "s1") for a in
             ("v0.0.0", "v0.2.1-exp", "v0.2.0-integrated", "v0.1.0")]
    jobs += [(4, "babel", a, "fresh", "s2") for a in
             ("v0.0.0", "v0.1.0", "v0.2.0-integrated", "v0.2.1-exp")]
    if profile == "thinking-on-short":
        jobs = [(phase, chain, arm, "fresh", "s1")
                for phase, chain in enumerate(("woodwork", "babel"), 1)
                for arm in ("v0.0.0", "v0.2.1-exp", "v0.1.0")]
    return [{"phase": phase,"chain":c,"arm":a,"session_mode": mode,"seed":seed,
             "id":f"p{phase}-{c}-{a}-{mode}-{seed}"} for phase,c,a,mode,seed in jobs]


def save(state, path):
    temp=path.with_suffix(".pending")
    write(temp,state)
    temp.replace(path)


def note(path, message):
    with path.open("a",encoding="utf-8") as stream:
        stream.write(f"- {datetime.now().astimezone().isoformat(timespec='seconds')} {message}\n")


def parse_deadline(value, now=None):
    if value.lower() == "none":
        return None
    now = now or datetime.now().astimezone()
    try:
        clock = time.fromisoformat(value)
    except ValueError:
        target = datetime.fromisoformat(value)
        if target.tzinfo is None:
            target = target.replace(tzinfo=now.tzinfo)
        return target
    if clock.tzinfo is not None:
        raise ValueError("Enter a local time or a full ISO date and time")
    target = datetime.combine(now.date(), clock, tzinfo=now.tzinfo)
    return target + timedelta(days=1) if target < now else target


def drive(args, model_id):
    short = args.profile == "thinking-on-short"
    batch = args.out_dir if short else HERE
    path = batch / ("state.json" if short else "overnight-state.json")
    report_path = batch / ("summary.json" if short else "overnight-summary.json")
    progress = batch / "LIVE_PROGRESS.md"
    arms_out = batch / "arms" if short else HERE / "artifacts/overnight"
    expected=queue(args.profile)
    if args.resume:
        state=read(path)
        if (state["queue"]!=expected or state["model"]!=model_id or state.get("requested_deadline")!=args.deadline
                or state.get("thinking", "off") != args.thinking):
            raise RuntimeError("Saved queue, deadline, or route differs")
        if not short and state.get("stop") == "queue_exhausted":
            print(json.dumps(read(report_path)))
            return
        deadline=datetime.fromisoformat(state["deadline"]) if state["deadline"] else None
    else:
        if path.exists():
            raise FileExistsError("Run state already exists. Use --resume.")
        deadline=parse_deadline(args.deadline)
        state={"model":model_id,"deadline":deadline.isoformat() if deadline else None,"requested_deadline":args.deadline,
               "queue":expected,"arms":{},"consecutive_gateway_failures":0,"thinking":args.thinking}
        save(state,path)
    for job in expected:
        if deadline and datetime.now().astimezone()>=deadline:
            state["stop"]="deadline"
            break
        if state["consecutive_gateway_failures"]>=3:
            state["stop"]="gateway_or_auth_three_arms"
            break
        identity=job["id"]
        old=state["arms"].get(identity)
        out=arms_out/identity
        if old and old["state"]!="running":
            continue
        if old:
            receipt=out/"summary.json"
            result=read(receipt) if receipt.is_file() else {"complete":False,"error":"Interrupted before terminal receipt"}
        else:
            state["arms"][identity]={"state":"running","path":str(out)}
            save(state,path)
            note(progress, f"{identity} started")
            try:
                result=run_arm(job["chain"],job["arm"],job["session_mode"],job["seed"],out,
                               deadline=deadline,thinking=args.thinking)
            except KeyboardInterrupt:
                state["stop"]="interrupted"
                note(progress, f"{identity} interrupted")
                break
            except (RuntimeError, OSError, ValueError) as error:
                result={"complete":False,"error":str(error)}
        ledger=result.get("ledger",{})
        gateway=any((result.get("gateway_unreachable"),ledger.get("gateway_unreachable"),ledger.get("provider_auth_failed")))
        state["consecutive_gateway_failures"]=state["consecutive_gateway_failures"]+1 if gateway else 0
        status="completed" if result.get("complete") else "failed"
        state["arms"][identity]={"state":status,"path":str(out),"receipt":str(out/"summary.json"),
                                 "error":result.get("error") or result.get("stop"),"ledger":ledger}
        save(state,path)
        note(progress, f"{identity} {status} ({state['arms'][identity]['error'] or 'receipt saved'})")
        integrity()
    else:
        state["stop"]="queue_exhausted"
    save(state,path)
    report={"stop":state["stop"],"model":model_id,"deadline":state["deadline"],"expected_arms":len(expected),
            "thinking":args.thinking,
            "completed":sum(row["state"]=="completed" for row in state["arms"].values()),"arms":state["arms"]}
    save(report, report_path)
    print(json.dumps(report))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deadline",default="none")
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--profile",choices=("overnight","thinking-on-short"),default="overnight")
    parser.add_argument("--thinking",choices=("off","on"),default="off")
    parser.add_argument("--out-dir",type=Path)
    parser.add_argument("--validated-probe",type=Path)
    parser.add_argument("--list",action="store_true",help="Print the queue without starting containers or contacting the laboratory")
    args=parser.parse_args()
    short = args.profile == "thinking-on-short"
    if args.list:
        print(json.dumps(queue(args.profile),indent=2))
        return
    if short:
        args.out_dir = (args.out_dir or THINKING_ABLATION_OUT).resolve()
        if args.thinking != "on" or args.out_dir != THINKING_ABLATION_OUT.resolve():
            parser.error("thinking-on-short requires --thinking on and the isolated thinking-on-ablation output")
    elif args.thinking != "off" or args.out_dir is not None:
        parser.error("The overnight profile uses the historical thinking-off layout")
    integrity()
    default_probe = THINKING_PROBE_OUT if short else PROBE_OUT
    probe_path=(args.validated_probe or default_probe/"summary.json").resolve()
    if not probe_path.is_relative_to(HERE/"artifacts"):
        parser.error("The probe receipt must be inside the sprint artifacts directory")
    probe=read(probe_path)
    if (not probe_passed(probe) or probe.get("official_hashes_verified") != 7 or
            probe.get("thinking", "off") != args.thinking):
        parser.error("Overnight execution requires a successful Woodwork #1001 live probe receipt")
    if short:
        args.out_dir.mkdir(parents=True, exist_ok=True)
    lock = (args.out_dir/"run.lock") if short else HERE/"overnight.lock"
    with lock.open("x",encoding="utf-8") as marker:
        marker.write(str(os.getpid()))
    try:
        route = detect(retry=True)
        drive(args, route["model_id"])
    finally:
        lock.unlink()


if __name__=="__main__":
    main()
