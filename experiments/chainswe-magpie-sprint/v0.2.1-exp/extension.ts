import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import projection from "./projection.ts";

type Failure = { claim: string; scope: string; authority: string; detail: string };
type Row = { id: string; state: { verdict?: string; snapshot?: string }; failure?: Failure };

export default function witnessExtension(pi: ExtensionAPI) {
  const config = process.env.SH_WITNESS_CONFIG;
  const audit = process.env.SH_WITNESS_AUDIT;
  const issue = process.env.SH_INSTANCE;
  if (!config || !audit || !issue || process.env.SH_DIAGNOSE !== "0") {
    throw new Error("Witness configuration, audit, issue, and SH_DIAGNOSE=0 are required");
  }
  projection(pi);
  const decisions = "system_state/witness-decisions.json";
  const continuationMarker = audit + ".continued-" + createHash("sha256").update(issue).digest("hex");
  let child: ChildProcessWithoutNullStreams | undefined;
  let exchange: ((value: string | undefined) => void) | undefined;

  function ctxWorktree(cwd: string) {
    if (cwd !== "/testbed") throw new Error("Pi worktree changed");
    return cwd;
  }

  function record(event: object) {
    fs.appendFileSync(audit!, JSON.stringify({ issue, aux_diagnostic_calls: 0, ...event }) + "\n");
  }

  async function inspect(cwd: string, phase: string): Promise<Row[]> {
    try {
      if (!child) {
        const bridge = fileURLToPath(new URL("./pi-bridge.py", import.meta.url));
        child = spawn("python", ["-B", bridge, cwd, config!, path.join(cwd, decisions)], { stdio: "pipe" });
        createInterface({ input: child.stdout }).on("line", (line) => exchange?.(line));
        child.stderr.resume();
        child.stdin.on("error", () => exchange?.(undefined));
        child.once("error", () => exchange?.(undefined));
        child.once("exit", () => exchange?.(undefined));
      }
      const line = await new Promise<string | undefined>((resolve) => {
        const timer = setTimeout(() => exchange?.(undefined), 20000);
        exchange = (value) => {
          clearTimeout(timer);
          exchange = undefined;
          resolve(value);
        };
        child!.stdin.write(JSON.stringify({ phase, workspace: ctxWorktree(cwd) }) + "\n");
      });
      if (!line) throw new Error("Witness bridge did not return a result");
      const result = JSON.parse(line);
      record(result);
      return result.rows;
    } catch (error) {
      child?.kill();
      child = undefined;
      record({ phase, state: "WITNESS_ERROR", detail: String(error).slice(0, 300) });
      return [];
    }
  }

  function notice(rows: Row[]) {
    const failures = rows.filter((row) => row.state.verdict === "FAIL" && row.failure);
    if (!failures.length) return undefined;
    record({ phase: "settle", delivery: failures.map((row) => row.id) });
    return { customType: "witness-failure", display: false, content: failures.map(({ failure: f }) =>
      `[WITNESS_FAILED] ${f!.claim}\nScope: ${f!.scope}\nAuthority: ${f!.authority}\nCounterexample: ${f!.detail}`).join("\n\n") };
  }

  pi.on("before_agent_start", async (event, ctx) => {
    await inspect(ctx.cwd, "start");
    return { systemPrompt: event.systemPrompt + `\nWitness failures cite a maintained claim. Repair an unintended regression. If a new requirement authorizes replacement, record it in ${decisions} as an object keyed by claim ID with status SUPERSEDED, authority, and reason.` };
  });
  pi.on("turn_end", async (event, ctx) => {
    if (!event.toolResults.length || event.outcome !== "completed") return;
    await inspect(ctx.cwd, "batch");
  });
  pi.on("agent_before_settle", async (event, ctx) => {
    if (event.outcome !== "completed") return;
    const rows = await inspect(ctx.cwd, "settle");
    if (!rows.some((row) => row.state.verdict === "FAIL" && row.failure)) return;
    try {
      fs.writeFileSync(continuationMarker, issue, { flag: "wx" });
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "EEXIST") throw error;
      return;
    }
    const message = notice(rows)!;
    record({ phase: "settle", continuations: 1 });
    return { entries: [...event.entries, { type: "custom_message", ...message }], continue: true };
  });
  pi.on("session_shutdown", () => { child?.stdin.end(); });
}
