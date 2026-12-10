import { spawnSync } from "node:child_process";

const WRITE_TOOLS = new Set([
  "write",
  "edit",
  "multiedit",
  "patch",
  "apply_patch",
  "write_file",
  "edit_file",
]);

function extractTargetPath(input, output) {
  const args = output?.args || input?.args || input || {};
  return (
    args.filePath ||
    args.file_path ||
    args.target_file ||
    args.TargetFile ||
    args.path ||
    args.Path ||
    ""
  );
}

function isVaultPath(rawPath) {
  if (!rawPath) return false;
  const norm = String(rawPath).replace(/\\/g, "/");
  return (
    norm.startsWith("engram/") ||
    norm.includes("/engram/") ||
    norm.includes("/wiki/") ||
    norm.includes("/research/") ||
    norm.includes("/_sources/") ||
    norm.includes("/_archive/")
  );
}

function runEngramHook(eventName, payload) {
  return spawnSync("engram", ["hook", "opencode", "--event", eventName], {
    input: JSON.stringify(payload),
    encoding: "utf-8",
    stdio: ["pipe", "pipe", "pipe"],
  });
}

export const EngramPlugin = async ({ directory }) => {
  return {
    "tool.execute.before": async (input, output) => {
      const toolName = String(input?.tool || "").toLowerCase();
      if (!WRITE_TOOLS.has(toolName)) return;

      const targetPath = extractTargetPath(input, output);
      if (!isVaultPath(targetPath)) return;

      const res = runEngramHook("pre-write", {
        event: "pre-write",
        tool: toolName,
        cwd: directory || process.cwd(),
        args: output?.args || input?.args || {},
      });

      // Gracefully no-op if engram CLI is not installed on PATH.
      if (res.error && res.error.code === "ENOENT") return;
      if (res.status !== 0) {
        const msg = (res.stderr || res.stdout || "engram pre-write guard blocked edit").trim();
        throw new Error(msg);
      }
    },

    "tool.execute.after": async (input, output) => {
      const toolName = String(input?.tool || "").toLowerCase();
      if (!WRITE_TOOLS.has(toolName)) return;

      const targetPath = extractTargetPath(input, output);
      if (!isVaultPath(targetPath)) return;

      const res = runEngramHook("post-write", {
        event: "post-write",
        tool: toolName,
        cwd: directory || process.cwd(),
        args: output?.args || input?.args || {},
      });

      if (res.error && res.error.code === "ENOENT") return;
      if (res.stderr && res.stderr.trim()) {
        console.warn(res.stderr.trim());
      }
    },
  };
};
