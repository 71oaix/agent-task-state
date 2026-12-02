"""Read-only adapters for the frozen source bundles, Pi assets and offline scorer."""
import json
from pathlib import Path
import shutil
import subprocess
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OFFICIAL = REPO / "experiments/chainswe-fullchain"
PI = REPO / "evidence/pi-baseline"
FROZEN = PI / "frozen-chainswe-v1"
STATE = PI / "statesystem/versions"
STAGE2 = STATE / "v0.2.0-integrated"
SH = PI / "stateharness-port"
REFERENCE = REPO / "evidence/agent-task-state/third-party/stateharness-archive-3de667b1/state_harness_skills"


def docker(*args, **options):
    return subprocess.run(["docker", *args], check=True, **options)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def entries(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def mount(source, target, writable=False):
    return ["--mount", f"type=bind,source={source.resolve(strict=True)},target={target}" + ("" if writable else ",readonly")]


def setup():
    bindings = read(OFFICIAL / "chains.json")
    roster = {item["chain_id"]: item for item in read(REPO / "experiments/chainswe-baseline/sample-v1.json")["main"]}
    for binding in bindings.values():
        chain = roster[binding["id"]]
        binding["base"] = chain["base_commit"]
        binding["issues"] = [row["id"] for row in chain["issues"]]
        data = FROZEN / binding["id"]
        scoring = read(data / "scoring.json")
        if (scoring["base_commit"] != binding["base"] or scoring["swebench_instance_ids"] != binding["issues"] or
                [row["swebench_instance_id"] for row in scoring["bug_fixes"]] != binding["issues"]):
            raise ValueError(f"Scoring bundle differs from frozen sample: {binding['id']}")
        binding["grading_file"] = data / "scoring.json"
        binding["prompts"] = {row["swebench_instance_id"]: row["problem_statement"] for row in read(data / "prompts.json")}
        if set(binding["prompts"]) != set(binding["issues"]):
            raise ValueError(f"Prompt bundle differs from frozen sample: {binding['id']}")
    return bindings


def grade(binding, out, mode, candidate=None, order=None):
    out.mkdir(parents=True)
    args = (["--network", "none", "--env", "PYTHONPATH=/testbed", "--env", "PYTHONDONTWRITEBYTECODE=1"] +
            mount(OFFICIAL / "grade.py", "/grader/grade.py") + mount(OFFICIAL / "workspace.py", "/grader/workspace.py") +
            mount(binding["grading_file"], "/grading/scoring.json") + mount(out, "/out", True))
    command = ["-B", "/grader/grade.py", mode, "/out"]
    if candidate is not None:
        args += mount(candidate, "/candidate.patch")
        command += [str(order), "/candidate.patch"]
    with (out / "docker.log").open("wb") as log:
        docker("run", "--rm", "--pull=never", *args, "--entrypoint", "python", binding["grade"], *command,
               stdout=log, stderr=subprocess.STDOUT)
    return read(out / "summary.json")


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Historical extension contract changed")
    return source.replace(old, new)


def derive_author(root):
    root.mkdir()
    shutil.copytree(SH / "diagnostic-bin", root / "diagnostic-bin")
    source = (SH / "author-extension.ts").read_text(encoding="utf-8")
    source = replace_once(source, 'const diagnosticBin = path.join(run, "diagnostic-bin");',
                          'const diagnosticBin = "/opt/fullchain-diagnostic-bin";')
    source = replace_once(source, '    try {\n      const body = [];', '''    const id = randomUUID();
    const receipt = "/out/diagnostic.jsonl";
    const record = (data: object) => fs.appendFileSync(receipt, JSON.stringify({ id, issue: process.env.SH_INSTANCE, ...data }) + "\\n");
    record({ event: "diagnostic_started" });
    try {
      const body = [];''')
    source = replace_once(source, "ctx.modelRegistry.streamSimple(ctx.model, {",
                          'ctx.modelRegistry.streamSimple({ ...ctx.model, baseUrl: process.env.FULLCHAIN_RELAY + "/diagnostic/" + id + "/v1" }, {')
    source = replace_once(source, '''      const previous = readFile(audit);
      fs.writeFileSync(audit, previous + JSON.stringify({ model: ctx.model.id, usage: result.usage, stopReason: result.stopReason }) + "\\n");''',
        '''      record({ event: "diagnostic_result", model: ctx.model.id, usage: result.usage, stopReason: result.stopReason });''')
    source = replace_once(source, "    } catch {\n      response.writeHead(502).end();",
                          '    } catch (error) {\n      record({ event: "diagnostic_error", detail: String(error).slice(0, 300) });\n      response.writeHead(502).end();')
    (root / "author-extension.ts").write_text(source, encoding="utf-8")


def wait_relay(name):
    for attempt in range(25):
        result = subprocess.run(["docker", "exec", name, "python", "-c",
            "import socket; socket.create_connection(('127.0.0.1',3425),1).close()"], capture_output=True)
        if result.returncode == 0:
            return
        time.sleep(0.2)
    raise RuntimeError(f"Relay not reachable in local container: {name}")


def remove(kind, name):
    return subprocess.run(["docker", kind, "rm", *(["-f"] if kind == "container" else []), name],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def archive_issue(live, raw, order, session_mode):
    folder = f"{order:02}"
    for item in live.iterdir():
        if item.name in ("active-issue.json", ".active-issue.pending"):
            continue
        destination = raw / item.name
        if item.suffix == ".jsonl":
            if item.name == "trajectory.jsonl" and session_mode == "continue":
                shutil.copyfile(item, destination)
            else:
                with destination.open("ab") as aggregate:
                    aggregate.write(item.read_bytes())
            item.unlink()
        else:
            if destination.exists():
                if item.name != "batch-stop":
                    raise RuntimeError(f"Duplicate archived artifact: {destination}")
                item.unlink()
            else:
                item.rename(destination)
    return raw / folder


def derive_integrated(path):
    path.mkdir()
    for file in ("extension.ts", "projection.ts", "harness.py", "pi-bridge.py"):
        shutil.copyfile(STAGE2 / file, path / file)
    worker = (STAGE2 / "worker.py").read_text(encoding="utf-8")
    worker = worker[:worker.index("def babel(")] + """
def main():
    try:
        restrict()
        witness, work, *_ = sys.argv[1:]
        root = Path(work)
        if len(witness) != 64 or any(c not in '0123456789abcdef' for c in witness):
            raise ValueError('Invalid frozen witness ID')
        probe = Path('/tmp/fullchain-witnesses') / (witness + '.py')
        import hashlib
        source = probe.read_bytes()
        if hashlib.sha256(source).hexdigest() != witness:
            raise ValueError('Frozen witness hash mismatch')
        code = compile(source, str(probe), 'exec')
        sys.path.insert(0, str(root))
        try:
            exec(code, {'__name__': '__main__', '__file__': str(probe)})
        except (Exception, SystemExit) as error:
            raise WitnessFailure(describe(error)) from error
        verdict, detail = 'PASS', 'Recorded witness passed'
    except WitnessFailure as error:
        verdict, detail = 'FAIL', str(error)
    except Exception as error:
        verdict, detail = 'WITNESS_ERROR', describe(error)
    print(json.dumps({'verdict': verdict, 'detail': detail.encode()[:2048].decode(errors='ignore')}))


if __name__ == '__main__':
    main()
"""
    (path / "worker.py").write_text(worker, encoding="utf-8")
    harness = path / "harness.py"
    source = replace_once(harness.read_text(encoding="utf-8"), "(ROOT / 'registry.json')",
                          "Path('/tmp/fullchain-witnesses/registry.json')")
    source = replace_once(source, "import time\n", "import time\nfrom typing import Optional, Tuple\n")
    source = replace_once(source, "tuple[tuple[str, str | None], ...]", "Tuple[Tuple[str, Optional[str]], ...]")
    harness.write_text(source, encoding="utf-8")
    return path

