"""In-container entry point. Receives exactly one current issue on standard input."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

from workspace import ROOT, checkout_inventory, diff, enter, git, git_reference, snapshot


OUT = Path("/out")
AGENT = Path("/tmp/fullchain-agent")
SESSION = Path("/tmp/fullchain-sessions")
STATE = Path("/tmp/fullchain-state")


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def unlink_if_exists(path):
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def is_within(resolved_path, root):
    try:
        resolved_path.relative_to(root)
    except ValueError:
        return False
    return True


def export_session(source, mode):
    raw = OUT / "trajectory.jsonl"
    if mode == "continue":
        shutil.copyfile(source, raw)
    else:
        with raw.open("ab") as dest:
            dest.write(source.read_bytes())


def freeze_witnesses(claims_path, active, out, max_lines=None):
    directory = Path("/tmp/fullchain-witnesses")
    directory.mkdir(exist_ok=True)
    registry, accepted, rejected, ids = {}, [], [], set()
    try:
        claims = json.loads(claims_path.read_text()) if claims_path.exists() else []
        if not isinstance(claims, list) or len(claims) > 16:
            raise ValueError("Expected up to 16 claims")
    except (OSError, ValueError) as error:
        claims = []
        rejected.append({"error": str(error)})
    for claim in claims:
        try:
            if not isinstance(claim, dict) or set(claim) != {"id", "text", "scope", "authority", "anchors", "witness"}:
                raise ValueError("Invalid claim fields")
            if any(not isinstance(claim[k], str) or not 0 < len(claim[k]) <= 4096
                   for k in ("id", "text", "scope", "authority", "witness")) or claim["id"] in ids:
                raise ValueError("Invalid claim strings or duplicate ID")
            anchors = claim["anchors"]
            if not isinstance(anchors, list) or not 1 <= len(anchors) <= 16:
                raise ValueError("Invalid anchor list")
            for anchor in anchors:
                if not isinstance(anchor, list) or len(anchor) != 2 or not isinstance(anchor[0], str):
                    raise ValueError("Invalid anchor")
                path, symbol = anchor
                if not path or Path(path).is_absolute() or ".." in Path(path).parts or (
                        not is_within((ROOT / path).resolve(), ROOT)) or (
                        symbol is not None and not isinstance(symbol, str)):
                    raise ValueError("Invalid anchor path or symbol")
            source = (ROOT / claim["witness"]).resolve(strict=True)
            if not is_within(source, ROOT / "system_state/witnesses") or source.suffix != ".py" or (
                    not source.is_file() or source.stat().st_size > 32768):
                raise ValueError("Witness must be a small local Python file")
            data = source.read_bytes()
            if max_lines is not None and len(data.splitlines()) > max_lines:
                raise ValueError("Witness exceeds the 25-line experiment limit")
            if not data:
                raise ValueError("Empty witness")
            compile(data, str(source), "exec")
            version = hashlib.sha256(data).hexdigest()
            frozen = directory / (version + ".py")
            if not frozen.exists():
                frozen.write_bytes(data)
                frozen.chmod(0o444)
            elif frozen.read_bytes() != data:
                raise ValueError("Existing frozen witness checksum mismatch")
            registry[version] = {"version": version}
            ids.add(claim["id"])
            accepted.append({**claim, "witness": version})
        except (OSError, RuntimeError, ValueError, SyntaxError) as error:
            rejected.append({"id": claim.get("id") if isinstance(claim, dict) else None, "error": str(error)})
    write(directory / "registry.json", registry)
    write(active, accepted)
    write(out / "witness-registration.json", {"active": accepted, "rejected": rejected})

def run():
    config = json.load(sys.stdin)
    arm, mode, order, issue = (config[k] for k in ("arm", "session_mode", "order", "issue"))
    start_patches = config.get("start_patches", [])
    if order == 1 or start_patches:
        enter(config["base_commit"])
    for patch in start_patches:
        git("apply", "--", patch)
    if git("rev-parse", "--show-toplevel").decode().strip() != str(ROOT):
        raise RuntimeError("Pi cwd is not /testbed")
    if subprocess.check_output(["pi", "--version"], text=True).strip() != "1.5.2":
        raise RuntimeError("Unexpected Pi version")
    out = OUT / f"{order:02}"
    out.mkdir()
    original = git("rev-parse", config["base_commit"] + "^{tree}").decode().strip()
    before = snapshot()
    write_fixture = ROOT / "fullchain-write-check.txt"
    check_fixture = config.get("write_fixture", config.get("write_check"))
    if check_fixture and (write_fixture.exists() or write_fixture.is_symlink()):
        raise RuntimeError("Native write fixture would overwrite an existing path")
    reference = git_reference(config["base_commit"])
    previous = config.get("previous")
    expected = previous["after_tree"] if previous else before if start_patches else original
    if before != expected or checkout_inventory(reference)["blocked"]:
        raise RuntimeError("Checkpoint or canonical worktree mismatch")
    if mode == "fresh" and previous:
        for entry in Path("/tmp").iterdir():
            if entry == STATE and arm != "v0.0.0":
                continue
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        os.chmod("/tmp", 0o1777)
    AGENT.mkdir(exist_ok=True)
    SESSION.mkdir(exist_ok=True)
    home = Path("/tmp/fullchain-home")
    home.mkdir(exist_ok=True)
    model = {"providers": {"magpie-student": {"baseUrl": config["relay"] + "/main/v1", "apiKey": "relay-placeholder",
        "api": "openai-completions", "models": [{"id": config["model"], "reasoning": False,
        "contextWindow": config["context_window"], "maxTokens": config["max_output_tokens"]}], "compat": {"supportsStore": False,
        "supportsDeveloperRole": False, "supportsReasoningEffort": False, "maxTokensField": "max_tokens"}}}}
    write(AGENT / "models.json", model)
    env = {k: v for k, v in os.environ.items() if not k.startswith("SH_")}
    env.update(HOME=str(home), PI_CODING_AGENT_DIR=str(AGENT), PI_OFFLINE="1", PI_TELEMETRY="0", PYTHONPATH=str(ROOT),
               PIP_NO_INDEX="1", PYTHONDONTWRITEBYTECODE="1", SH_INSTANCE=issue, FULLCHAIN_ISSUE_DIR=str(out),
               FULLCHAIN_PREVIOUS_TREE=before, FULLCHAIN_CHAIN_TREE=original, FULLCHAIN_RELAY=config["relay"])
    env["FULLCHAIN_WORKSPACE_REFERENCE"] = json.dumps(reference)
    extensions = ["--extension", "/fullchain/observe.ts"]
    if arm != "v0.0.0":
        env.update(SH_ARM="A4", SH_AUTHOR_RUN=str(STATE), SH_AUTHOR_ROOT="/reference",
                   SH_DIAGNOSE="1" if arm == "SH" else "0",
                   SH_EXPERIMENT_GROUP="statesystem", SH_EXPERIMENT_VERSION="v0.1.0")
        extensions[:0] = ["--extension", "/author/author-extension.ts" if arm == "SH" else "/baseline/extension.ts"]
    if arm in ("v0.2.0-integrated", "v0.2.1-exp"):
        # Register only claims already established by completed tasks. No reference seed is mounted.
        claims = ROOT / "system_state/claims.json"
        anchors = ROOT / "system_state/anchors.json"
        active = Path("/tmp/fullchain-active-claims.json")
        freeze_witnesses(claims if order > 1 else Path("/nonexistent"), active, out,
                         max_lines=25 if arm == "v0.2.1-exp" else None)
        (STATE / "system_state").mkdir(parents=True, exist_ok=True)
        if order > 1 and anchors.exists():
            shutil.copyfile(anchors, STATE / "system_state/anchors.json")
        else:
            unlink_if_exists(STATE / "system_state/anchors.json")
        env.update(SH_WITNESS_CONFIG=str(active), SH_WITNESS_AUDIT=str(out / "witness.jsonl"))
        extensions += ["--extension", "/integrated/extension.ts"]
    prompt = config["prompt"].strip() + "\n\nWork in the writable repository at /testbed. Apply changes in place. Do not create another checkout."
    if arm in ("v0.2.0-integrated", "v0.2.1-exp"):
        prompt += ("\nFor a verified, durable constraint established in this task, you may record its claim and a minimal "
                   "local witness using /fullchain/INTEGRATED_STATE.md. Records become active on the next task.")
    target = (SESSION / previous["session_file"]) if previous and mode == "continue" else None
    originally = set(SESSION.rglob("*.jsonl"))
    command = ["timeout", "--signal=KILL", f"{config['remaining']:.3f}s",
               "pi", "--offline", "--provider", "magpie-student", "--model", config["model"], "--thinking", "off",
               "--no-extensions", "--no-mcp", "--no-skills", "--no-prompt-templates", "--no-themes",
               "--no-context-files", "--no-approve", "--tools", "write" if config.get("write_check") else "read,bash,edit,write", "--mode", "json",
               "--session-dir", str(SESSION), *extensions]
    if target:
        command.extend(["--session", str(target)])
    start = time.monotonic_ns()
    active = OUT / "active-issue.json"
    pending = OUT / ".active-issue.pending"
    deadline = start / 1e9 + config["remaining"]
    write(pending, {"issue": issue, "order": order, "deadline": deadline})
    pending.replace(active)
    try:
        with (out / "events.jsonl").open("wb") as events, (out / "stderr.log").open("wb") as errors:
            with subprocess.Popen([*command, "-p", prompt], cwd=ROOT, env=env, start_new_session=True,
                                  stdin=subprocess.DEVNULL, stdout=events, stderr=errors) as process:
                while process.poll() is None:
                    if (OUT / "batch-stop").exists() or (out / "workspace-violation").exists():
                        try:
                            os.killpg(process.pid, signal.SIGTERM)
                            process.wait(timeout=2)
                        except ProcessLookupError:
                            pass
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                        break
                    time.sleep(0.2)
                exit_status = process.wait()
    finally:
        if (out / "workspace-violation").exists():
            # Keep the relay window open long enough to collect an already admitted usage receipt.
            drain_until = min(deadline, time.monotonic() + 30)
            while (out / "provider-inflight").exists() and time.monotonic() < drain_until:
                time.sleep(0.05)
        agent_elapsed_ns = time.monotonic_ns() - start
        unlink_if_exists(active)
    verified_write = False
    if check_fixture and write_fixture.is_file() and not write_fixture.is_symlink():
        verified_write = write_fixture.read_bytes() == b"write-ok"
        write_fixture.unlink()
    after = snapshot()
    for name, base in (("chain.patch", original), ("delta.patch", before)):
        (out / name).write_bytes(diff(base, after))
    events = (out / "events.jsonl").read_bytes()
    with (OUT / "events.jsonl").open("ab") as combined:
        combined.write(events)
    found = target or next(iter(set(SESSION.rglob("*.jsonl")) - originally), None)
    sid = None
    if found and found.is_file():
        shutil.copyfile(found, out / "trajectory.jsonl")
        export_session(found, mode)
        sid = json.loads(found.read_bytes().splitlines()[0])["id"]
    if arm == "v0.0.0" and (STATE.exists() or (ROOT / "system_state").exists()):
        raise RuntimeError("Pure Pi produced external state")
    inventory = checkout_inventory(reference)
    alternate = list(inventory["blocked"])
    rows = [json.loads(line) for line in events.splitlines() if line.strip()]
    messages = [row["message"] for row in rows if row.get("type") == "message_end" and
                row.get("message", {}).get("role") == "assistant"]
    completion = bool(messages and messages[-1].get("stopReason") == "stop" and
                      any(row.get("type") == "agent_end" for row in rows))
    record = {"issue": issue, "order": order, "arm": arm, "session_mode": mode, "exit": exit_status,
              "seconds": round(agent_elapsed_ns / 1e9, 3), "agent_elapsed_ns": agent_elapsed_ns, "session_id": sid,
              "session_file": str(found.relative_to(SESSION)) if found else None,
              "base_tree": original, "before_tree": before, "after_tree": after, "cwd": str(ROOT),
              "alternate_checkouts": alternate, "workspace_violation": (out / "workspace-violation").exists(),
              "ignored_test_fixture_git": inventory["ignored"],
              "chain_patch_sha256": hashlib.sha256((out / "chain.patch").read_bytes()).hexdigest(),
              "delta_patch_sha256": hashlib.sha256((out / "delta.patch").read_bytes()).hexdigest(),
              "complete": exit_status == 0 and completion and bool(sid) and not alternate and
              not (out / "workspace-violation").exists()}
    if check_fixture:
        record["temporary_write_verified"] = verified_write
    checks = out / "checks.jsonl"
    if checks.exists():
        with (OUT / "workspace-hashes.jsonl").open("ab") as combined:
            combined.write(checks.read_bytes())
    if STATE.exists():
        for file in ("instance.json", "system_state/context_brief.md"):
            source = STATE / file
            if source.is_file():
                shutil.copyfile(source, out / source.name)
    if (ROOT / "system_state").exists():
        state_paths = ("claims.json", "anchors.json", "witness-decisions.json")
        for name in state_paths:
            source = ROOT / "system_state" / name
            if source.is_file() and not source.is_symlink():
                shutil.copyfile(source, out / name)
    write(out / "checkpoint.json", record)


if __name__ == "__main__":
    run()
