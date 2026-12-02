import fs from "node:fs";
import path from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

type Anchor = { path: string; symbol: string; source_path: string; section?: string };

function relativePath(root: string, input: string) {
  const relative = path.relative(root, path.resolve(root, input.replace(/^@/, "")));
  if (!relative || relative === ".." || relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative)) return;
  return relative.split(path.sep).join("/");
}

function readRecord(file: string) {
  try {
    const stat = fs.statSync(file);
    if (stat.isFile() && stat.size <= 2 * 1024 * 1024) return fs.readFileSync(file, "utf8");
  } catch (error) {
    const code = (error as NodeJS.ErrnoException).code;
    if (code !== "ENOENT" && code !== "ENOTDIR") throw error;
  }
}

function realPath(file: string) {
  try {
    return fs.realpathSync(file);
  } catch (error) {
    const code = (error as NodeJS.ErrnoException).code;
    if (code !== "ENOENT" && code !== "ENOTDIR") throw error;
  }
}

function firstLine(content: string, section: string) {
  const lines = content.replace(/<!--[\s\S]*?-->/g, "").split(/\r?\n/);
  const start = lines.findIndex(line => line.trimEnd() === `## ${section}`);
  if (start < 0) return;
  for (const line of lines.slice(start + 1)) {
    const text = line.trim();
    if (/^#{1,2}(?:\s|$)/.test(text)) break;
    if (text) return Array.from(text).slice(0, 160).join("");
  }
}

export default function recall(pi: ExtensionAPI) {
  const run = process.env.SH_AUTHOR_RUN;
  const issue = process.env.SH_INSTANCE;
  if (!run || !issue) throw new Error("Usage recall requires the StateSystem run and issue");
  const state = path.join(run, "system_state");
  const index = readRecord(path.join(state, "anchors.json"));
  if (!index) return;
  const anchors: Anchor[] = JSON.parse(index);
  const seen = new Set<string>();

  pi.on("tool_result", (event, ctx) => {
    if (event.isError) return;
    const repoPath = event.toolName === "read" && typeof event.input.path === "string"
      ? relativePath(ctx.cwd, event.input.path) : undefined;
    const command = event.toolName === "bash" && typeof event.input.command === "string"
      ? event.input.command : undefined;
    if (!repoPath && !command) return;

    for (const anchor of anchors) {
      const { path: target, symbol, source_path: source, section = "Current Focus" } = anchor;
      if ([target, symbol, source, section].some(value => typeof value !== "string" || !value || /[\r\n]/.test(value))) continue;
      const escaped = target.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const boundary = `[\\s"':;=&|()]`;
      if (target !== repoPath && !(command && new RegExp(`(?:^|${boundary})(?:\\./)?${escaped}(?=$|${boundary})`).test(command))) continue;
      if (relativePath(ctx.cwd, target) !== target) continue;
      const resolvedTarget = realPath(path.join(ctx.cwd, target));
      if (resolvedTarget && !relativePath(fs.realpathSync(ctx.cwd), resolvedTarget)) continue;

      if (!["system_state/breakthrough_log.md", "system_state/file_relation_graph.md"].includes(source)) continue;
      const namesTarget = (text: string) => text.includes(target) ||
        (symbol !== "module" && text.split(/[^\p{L}\p{N}_]+/u).includes(symbol));
      if (!namesTarget(section)) continue;
      const sourceFile = path.resolve(run, source);
      if (!relativePath(state, sourceFile)) continue;
      const resolved = realPath(sourceFile);
      if (!resolved || !relativePath(fs.realpathSync(state), resolved)) continue;
      const content = readRecord(resolved);
      if (!content) continue;
      const summary = firstLine(content, section);
      if (!summary || !namesTarget(summary)) continue;
      const key = JSON.stringify([issue, target, source, section]);
      if (seen.has(key)) continue;
      seen.add(key);
      const note = `> [StateSystem JIT] ${target} (${symbol}): ${summary} (source: ${source})`;
      const result = [...event.content];
      const last = result.at(-1);
      if (last?.type === "text") result[result.length - 1] = { ...last, text: `${last.text}\n${note}` };
      else result.push({ type: "text", text: note });
      return { content: result, structuredContent: event.structuredContent };
    }
  });
}
