import { createHash } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { isAbsolute, resolve } from "node:path";

// No-progress guard for small local models. Keeps only in-memory hashes and short
// output excerpts for the current session; nothing is written to disk.
//
// A tool call that changes a file resets the repeat counts. Files are compared
// before and after: the edit/write target, plus project files a bash command names.
// The no-progress budget also resets on a result never seen before from a command
// not yet run.
// shortcut: a bash command that changes files without naming them (globs, build
// scripts) is not seen as progress; name-based detection covered every 2026-10-19 case.
export const LIMITS = {
  rerunBlockAfter: 2,   // identical call + identical result twice -> block a third run
  resultWarnAt: 3,      // same output from any spelling of a call -> annotate it
  resultStopAt: 4,      // same output again -> stop tools and force a written explanation
  producerWarnAt: 3,    // same command rerun only to view other parts of its output -> annotate
  producerBlockAt: 6,   // ...and again -> block; a retry after that stops
  editWarnAt: 3,        // edits in a row that left a check's output unchanged -> annotate
  editStopAt: 5,        // ...and more -> stop
  sideEffectBlockAt: 2, // runs that delete/overwrite paths outside the project -> block the next
  budgetCalls: [10, 20, 30], // calls with no progress -> steer, steer again, stop
  toolOnlyTurns: 6,     // assistant turns with tool calls and no prose -> notify the user
  shrinkRatio: 0.7,     // a file that drops below 70% of its size...
  shrinkBytes: 2000,    // ...and loses at least this much gets flagged
  snapshotFiles: 8,     // files compared per bash call
  snapshotBytes: 2_000_000,
  minResultChars: 20,   // shorter outputs ("", "OK") are too generic to compare across calls
  minProseChars: 8,     // "Tests pass." counts as a status line
};

const MUTATING = new Set(["edit", "write"]);
const QUESTION = /\?\s*$|^(what|why|how|are you|is it|did you)\b|what happened/i;
// Pipeline stages that only select or reshape output already produced upstream.
const VIEW = /^(sed|head|tail|grep|egrep|fgrep|rg|wc|less|more|cat|cut|sort|uniq|nl|awk|tr|column)\b/;
const SCRATCH = /^(\/tmp|\/private\/tmp|\/private\/var\/folders|\/var\/folders|\/dev)(\/|$)/;
const sha = (value) => createHash("sha256").update(value).digest("hex");
const normalize = (input) => JSON.stringify(input ?? {}).replace(/\\n|\\t|\s+/g, " ").replace(/ +/g, " ");
const squash = (text) => text.replace(/\s+/g, " ").trim();
const textOf = (content) => (content ?? []).filter((p) => p.type === "text").map((p) => p.text).join("\n");
const excerpt = (text) => (text.length > 600
  ? `${text.slice(0, 300).trimEnd()}\n…\n${text.slice(-300).trimStart()}` : text).trim();
const proseOf = (message) => (message?.role === "assistant" && Array.isArray(message.content) ? message.content : [])
  .filter((p) => p.type === "text").map((p) => p.text).join("").trim();
const EXPLAIN = "Answer the user in plain text: (1) what you were trying to learn, (2) what the repeated output already tells you, " +
  "(3) the concrete change or different check you would make next, or what blocks you, and (4) what you have not verified. " +
  "Do not claim a fix works unless a result above shows it. Do not ask to rerun the command.";
const STREAM_STOP = "No-progress guard stopped generation after repeated prose. Continue with a new check or a concrete change.";
const STREAM_SCAN_CHARS = 128;
const STREAM_WINDOW_WORDS = 512;
const STREAM_PASSAGE_WORDS = 48;

function repeatedProse(text) {
  // Exclude Markdown blockquotes and fenced code, including a fence still streaming.
  let fence = "";
  const prose = [];
  for (const line of text.split("\n")) {
    if (fence) {
      const closing = line.match(/^ {0,3}(`{3,}|~{3,})[ \t\r]*$/)?.[1];
      if (closing?.[0] === fence[0] && closing.length >= fence.length) fence = "";
      continue;
    }
    const opening = line.match(/^ {0,3}(`{3,}|~{3,})/)?.[1];
    if (opening) fence = opening;
    else if (!/^ {0,3}>/.test(line)) prose.push(line);
  }

  const words = (prose.join(" ").match(/[\p{L}\p{N}_.+-]+/gu) ?? []).slice(-STREAM_WINDOW_WORDS);
  const passages = new Map();
  for (let i = 0; i + STREAM_PASSAGE_WORDS <= words.length; i++) {
    const key = words.slice(i, i + STREAM_PASSAGE_WORDS).join(" ");
    const prior = passages.get(key);
    if (prior && i - prior.start < STREAM_PASSAGE_WORDS) continue;
    if (prior?.count === 2) return true;
    passages.set(key, { start: i, count: (prior?.count ?? 0) + 1 });
  }
  return false;
}

// Commands that write files; used only to word the note when a write changed nothing.
const WRITE_HINT = /writeFileSync|writeFile\(|\.write_text\(|open\([^)]*['"][wa]|\bsed\s+-i|\bperl\s+-[a-z]*i|\btee\b|[^0-9&>]>>?\s*[\w./]/;

// Removes per-run noise (process ids, timestamps, addresses) so reruns compare equal.
export function stable(text) {
  return text
    .replace(/\[\d+:\d+:\d{4}\/\d{6}\.\d+:/g, "[")             // Chromium log prefix pid:tid:date/time
    .replace(/\((?:node|pid):\d+\)/g, "(pid)")
    .replace(/\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?/g, "<time>")
    .replace(/\b0x[0-9a-f]{8,}\b/gi, "0x<addr>")
    .replace(/^((?:Actual dict value id|w\.facing id): )\d+$/gm, "$1<addr>");
}

// Project files a command or tool input names, resolved and limited to the working directory.
export function namedFiles(text, cwd) {
  if (!cwd) return [];
  const found = new Set();
  for (const m of text.matchAll(/(?:^|[\s'"`(=,])((?:\.{0,2}\/)?[\w@.\-/]+\.[A-Za-z0-9]{1,6})(?=$|[\s'"`),;:|&<>])/g)) {
    const path = isAbsolute(m[1]) ? m[1] : resolve(cwd, m[1]);
    if (path === cwd || !path.startsWith(`${cwd}/`)) continue;
    try { if (statSync(path).isFile()) found.add(path); } catch { /* not a file */ }
    if (found.size >= LIMITS.snapshotFiles) break;
  }
  return [...found];
}

function snapshot(paths) {
  const snap = new Map();
  for (const path of paths) {
    try {
      const st = statSync(path);
      snap.set(path, st.size > LIMITS.snapshotBytes
        ? { size: st.size, hash: `mtime:${st.mtimeMs}` }
        : { size: st.size, hash: sha(readFileSync(path)) });
    } catch {
      snap.set(path, null); // does not exist yet
    }
  }
  return snap;
}

// Files whose contents changed between two snapshots, with shrink warnings.
function compare(before) {
  const after = snapshot(before.keys());
  const changed = [], shrunk = [];
  for (const [path, was] of before) {
    const now = after.get(path);
    // Absent before and after: the guard cannot tell, so give the call the benefit of the doubt.
    if (was === null && now === null) { changed.push(path); continue; }
    if (was?.hash === now?.hash) continue;
    changed.push(path);
    if (was && now && now.size < was.size * LIMITS.shrinkRatio && was.size - now.size >= LIMITS.shrinkBytes) {
      shrunk.push(`${path.split("/").pop()} shrank from ${was.size} to ${now.size} bytes`);
    }
  }
  return { changed, shrunk };
}
const STATUS = "Pi is still working through tool calls.";
const note = (content, customType = "no-progress-guard") => ({ type: "custom_message", customType, content, display: true });

// Splits a shell command on top-level pipes, ignoring quoted text and `||`.
export function pipeline(command) {
  const parts = [];
  let quote = null, start = 0;
  for (let i = 0; i < command.length; i++) {
    const ch = command[i];
    if (ch === "\\" && quote !== "'") i++;
    else if (quote) { if (ch === quote) quote = null; }
    else if (ch === "'" || ch === '"') quote = ch;
    else if (ch === "|" && command[i + 1] !== "|" && command[i - 1] !== "|") {
      parts.push(command.slice(start, i));
      start = i + 1;
    }
  }
  parts.push(command.slice(start));
  return parts;
}

// The command that produces output, without trailing stages that only view it.
export function producerOf(command) {
  const parts = pipeline(command);
  let viewed = false;
  while (parts.length > 1 && VIEW.test(parts.at(-1).trim())) {
    parts.pop();
    viewed = true;
  }
  return { producer: squash(parts.join("|").replace(/\s*2>&1\s*$/, "")), viewed };
}

// Paths outside the working directory that a command deletes, moves or overwrites.
export function outsideTargets(command, cwd) {
  const home = homedir();
  const targets = [];
  for (const m of command.matchAll(/(?:^|[;&|(\s])(?:rm|mv)\s+([^;&|<>()\n]+)/g)) {
    targets.push(...m[1].trim().split(/\s+/).filter((t) => !t.startsWith("-")));
  }
  for (const m of command.matchAll(/(?:^|[^0-9&>])>>?\s*([^\s;&|<>()]+)/g)) targets.push(m[1]);
  return [...new Set(targets.map((t) => t.replace(/^["']|["']$/g, ""))
    .filter((t) => /^(~|\$HOME|\/)/.test(t))
    .map((t) => resolve(t.replace(/^(~|\$HOME)(?=\/|$)/, home)))
    .filter((t) => !SCRATCH.test(t) && !(cwd && (t === cwd || t.startsWith(`${cwd}/`)))))].sort();
}

export default function noProgressGuard(pi) {
  let calls;            // exact call hash -> { result, count, toolCallId, excerpt, blocked? }
  let results;          // result hash -> { count, excerpt }
  let producers;        // producing command hash -> { runs, views: Set, blocked }
  let sinceProgress, budgetLevel;
  const checks = new Map();      // exact bash call hash -> { result, epoch, ineffective }; survives edits
  const sideEffects = new Map(); // outside-target list -> runs
  let epoch = 0;                 // count of edits/writes that changed a file
  let toolOnlyStreak, statusAsked;
  let streamAborted = false;
  const scannedText = new Map();
  let pendingExplain;   // reason string once a hard stop fires
  let lastStop;         // evidence carried into the next user prompt
  let savedTools = null;
  let pausedBlocks = 0;
  const blockedIds = new Set(); // blocked calls never ran, so their results are not evidence
  const snapshots = new Map(); // toolCallId -> file contents before the call
  const sideEffectIds = new Map();

  const resetProgress = () => {
    calls = new Map();
    results = new Map();
    producers = new Map();
    sinceProgress = 0;
    budgetLevel = 0;
  };
  const resetSession = () => {
    resetProgress();
    checks.clear();
    sideEffects.clear();
    toolOnlyStreak = 0;
    statusAsked = false;
    pendingExplain = null;
    lastStop = null;
    streamAborted = false;
    scannedText.clear();
    restoreTools();
  };
  const disableTools = () => {
    if (savedTools === null) savedTools = pi.getActiveTools();
    pi.setActiveTools([]);
  };
  function restoreTools() {
    if (savedTools !== null) pi.setActiveTools(savedTools);
    savedTools = null;
    pausedBlocks = 0;
  }
  const evidence = () => [...results.values()]
    .filter((r) => r.count >= 2)
    .map((r) => `- seen ${r.count}x: ${r.excerpt}`)
    .join("\n");
  const stop = (why, details) => {
    pendingExplain = details ? `${why}\n${details}` : why;
    lastStop = details ? pendingExplain : `${why}\nOutputs you already have:\n${evidence() || "(none recorded)"}`;
  };
  const block = (event, reason, hard = false) => {
    blockedIds.add(event.toolCallId);
    return hard ? { block: true, terminate: true, reason } : { block: true, reason };
  };
  resetSession();
  // Deliberately no agent_start reset of repeat history. A follow-up must not re-arm reruns.
  pi.on("session_start", resetSession);

  pi.on("message_start", () => scannedText.clear());
  pi.on("message_update", (event, ctx) => {
    const update = event.assistantMessageEvent;
    if (streamAborted || typeof ctx?.abort !== "function" ||
        event.message?.role !== "assistant" || update?.type !== "text_delta") return;
    const block = event.message.content[update.contentIndex];
    if (block?.type !== "text" ||
        block.text.length - (scannedText.get(update.contentIndex) ?? 0) < STREAM_SCAN_CHARS) return;
    scannedText.set(update.contentIndex, block.text.length);
    if (!repeatedProse(block.text)) return;
    streamAborted = true;
    ctx.ui?.notify?.(STREAM_STOP, "warning");
    ctx.abort();
  });

  pi.on("tool_call", (event, ctx) => {
    // Paused: a stop is pending, or tools were switched off (older Pi may still offer them).
    if (pendingExplain || savedTools !== null) {
      // Pi releases without `terminate` cannot end the batch; abort rather than loop on blocked calls.
      if (++pausedBlocks > 2) ctx?.abort?.();
      return block(event, `Tools are paused by the no-progress guard. ${EXPLAIN}`, true);
    }
    const prior = calls.get(sha(`${event.toolName}:${normalize(event.input)}`));
    if (prior && prior.count >= LIMITS.rerunBlockAfter) {
      const details = `Last executed ${event.toolName} call (${prior.toolCallId}) returned the same output ${prior.count} times.\n` +
        (prior.excerpt || "(no text output)");
      if (prior.blocked) {
        stop(`You retried a blocked ${event.toolName} call.`, details);
        return block(event, `Blocked again. Tools are paused.\n${details}\n${EXPLAIN}`, true);
      }
      prior.blocked = true;
      return block(event, `Blocked without running. ${details}\n` +
        "Use the result you already have to make a code change, run a different check, or explain what blocks you.");
    }

    const command = event.toolName === "bash" ? event.input?.command : null;
    if (MUTATING.has(event.toolName) && typeof event.input?.path === "string") {
      const path = resolve(ctx?.cwd ?? process.cwd(), event.input.path.replace(/^~(?=\/|$)/, homedir()));
      snapshots.set(event.toolCallId, snapshot([path]));
      return;
    }
    if (typeof command !== "string") return;
    const files = namedFiles(command, ctx?.cwd);
    if (files.length) snapshots.set(event.toolCallId, snapshot(files));

    const { producer } = producerOf(command);
    const p = producers.get(sha(producer));
    if (p && p.runs >= LIMITS.producerBlockAt && p.views.size >= 2) {
      if (p.blocked) {
        stop("You kept rerunning one command to view different parts of its output.");
        return block(event, `Blocked again. Tools are paused. ${EXPLAIN}`, true);
      }
      p.blocked = true;
      return block(event, `Blocked without running: you have run this command ${p.runs} times only to view different parts of its output. ` +
        `Its output has not changed since your last edit. Save it once (\`${excerpt(producer).slice(0, 120)} > /tmp/pi-run.txt 2>&1\`) and read slices of that file, or act on what you already saw.`);
    }

    const targets = outsideTargets(command, ctx?.cwd);
    if (targets.length) {
      const key = targets.join(" ");
      const runs = sideEffects.get(key) ?? 0;
      if (runs >= LIMITS.sideEffectBlockAt) {
        return block(event, `Blocked: this command deletes or overwrites ${key} outside the project, and has already done so ${runs} times. ` +
          "Remove that part of the command, point it at a scratch path, or ask the user first.");
      }
      sideEffects.set(key, runs + 1);
      if (runs + 1 === LIMITS.sideEffectBlockAt) sideEffectIds.set(event.toolCallId, key);
    }
  });

  pi.on("tool_result", (event) => {
    if (blockedIds.delete(event.toolCallId)) return;
    const text = textOf(event.content);
    const notes = [];
    const annotate = () => (notes.length ? { content: [...event.content, ...notes.map((t) => ({ type: "text", text: `\n[no-progress guard] ${t}` }))] } : undefined);

    const before = snapshots.get(event.toolCallId);
    snapshots.delete(event.toolCallId);
    const { changed, shrunk } = before ? compare(before) : { changed: [], shrunk: [] };
    if (shrunk.length) {
      notes.push(`${shrunk.join("; ")}. Check that this did not delete code: scripted replace and splice edits fail silently. Read the file before going on.`);
    }
    if (MUTATING.has(event.toolName) && !event.isError) {
      if (before && !changed.length) {
        sinceProgress += 1;
        notes.push("This left the file unchanged, so it does not count as progress.");
        return annotate();
      }
      epoch += 1;
      resetProgress();
      return annotate();
    }
    const command = event.toolName === "bash" ? event.input?.command : null;
    if (changed.length) {
      // A bash command that changed project files is an edit, not a check.
      epoch += 1;
      resetProgress();
      return annotate();
    }
    if (before && typeof command === "string" && !event.isError && WRITE_HINT.test(command)) {
      notes.push(`This command looks like a file write, but ${[...before.keys()].map((f) => f.split("/").pop()).join(", ")} did not change. ` +
        "If it used a string replace, the pattern probably did not match. Prefer the edit tool, which reports a miss.");
    }

    const callKey = sha(`${event.toolName}:${normalize(event.input)}`);
    const resultKey = sha(JSON.stringify([event.toolName, Boolean(event.isError), stable(text)]));
    const call = calls.get(callKey);
    const shown = excerpt(text);
    calls.set(callKey, {
      result: resultKey, count: call?.result === resultKey ? call.count + 1 : 1,
      toolCallId: event.toolCallId, excerpt: shown,
    });

    let rerunProducer = false;
    if (typeof command === "string") {
      const { producer } = producerOf(command);
      const pk = sha(producer);
      const p = producers.get(pk) ?? { runs: 0, views: new Set(), blocked: false };
      p.runs += 1;
      p.views.add(sha(squash(command)));
      producers.set(pk, p);
      rerunProducer = p.runs > 1;
      if (p.runs === LIMITS.producerWarnAt && p.views.size >= 2) {
        notes.push(`You have run this same command ${p.runs} times only to view different parts of its output. ` +
          "Save it to a file once and read slices of the file instead of rerunning it.");
      }

      // Did the edits since this check last ran change what it reports?
      const c = checks.get(callKey);
      if (c && c.epoch < epoch) c.ineffective = c.result === resultKey ? c.ineffective + 1 : 0;
      const ineffective = c?.ineffective ?? 0;
      checks.set(callKey, { result: resultKey, epoch, ineffective });
      if (ineffective >= LIMITS.editStopAt) {
        stop(`${ineffective} edits in a row did not change the output of the same check.`);
        notes.push(`${ineffective} edits in a row left this check's output unchanged. Tools are paused. ${EXPLAIN}`);
        return annotate();
      }
      if (ineffective === LIMITS.editWarnAt) {
        notes.push(`Your last ${ineffective} edits did not change this check's output. Read the failing assertion and the code under test before editing again. ` +
          "If you are changing expected values to match the output, first confirm the output is actually correct.");
      }
      const key = sideEffectIds.get(event.toolCallId);
      if (key) {
        sideEffectIds.delete(event.toolCallId);
        notes.push(`This command has now deleted or overwritten ${key}, outside the project, ${LIMITS.sideEffectBlockAt} times. The next run that does so will be blocked.`);
      }
    }

    const seen = results.get(resultKey);
    // A new slice of output from a command already run is not new evidence.
    if (seen || rerunProducer) sinceProgress += 1;
    else {
      sinceProgress = 0;
      budgetLevel = 0;
    }
    if (text.length < LIMITS.minResultChars) {
      if (!seen) results.set(resultKey, { count: 1, excerpt: shown });
      return annotate();
    }
    const count = (seen?.count ?? 0) + 1;
    results.set(resultKey, { count, excerpt: shown });
    if (count >= LIMITS.resultStopAt) {
      stop(`The same ${event.toolName} output came back ${count} times, from differently worded calls.`);
      notes.push(`This output has now appeared ${count} times. Tools are paused. ${EXPLAIN}`);
    } else if (count === LIMITS.resultWarnAt) {
      notes.push(`You have now seen this exact output ${count} times, from differently worded calls. Rewording the call will not change it. Do not run it again: state what it means and act on it.`);
    }
    return annotate();
  });

  pi.on("turn_end", (event, ctx) => {
    if (streamAborted) return;
    const entries = [];
    const parts = event.message?.role === "assistant" && Array.isArray(event.message.content) ? event.message.content : [];
    const usedTools = parts.some((p) => p.type === "toolCall");
    const hasProse = proseOf(event.message).length >= LIMITS.minProseChars;
    toolOnlyStreak = usedTools && !hasProse ? toolOnlyStreak + 1 : 0;

    if (!pendingExplain && sinceProgress >= LIMITS.budgetCalls[budgetLevel]) {
      budgetLevel += 1;
      if (budgetLevel >= LIMITS.budgetCalls.length) stop(`${sinceProgress} tool calls without a file change or new evidence.`);
      else entries.push(note(`No-progress guard: ${sinceProgress} tool calls without a file change or new evidence. ` +
        "Stop gathering evidence. Write your current hypothesis in one sentence, then make the change it implies or tell the user what blocks you."));
    }
    if (pendingExplain) {
      const why = pendingExplain;
      pendingExplain = null;
      disableTools();
      return {
        entries: [note(`No-progress guard: ${why}\nTools are off for this reply.\n${EXPLAIN}`)],
        continue: true,
      };
    }
    if (!statusAsked && toolOnlyStreak >= LIMITS.toolOnlyTurns) {
      statusAsked = true;
      ctx?.ui?.notify?.(STATUS, "info");
    }
    if (entries.length) return { entries };
  });

  pi.on("before_agent_start", (event) => {
    // Older Pi has no messageType; any event with a prompt string is a user run.
    if (typeof event.prompt !== "string" || !lastStop) return;
    const evidenceText = lastStop;
    lastStop = null;
    // A question about the stop gets a text answer first; tools come back when the run settles.
    if (QUESTION.test(event.prompt.trim())) disableTools();
    return {
      systemPrompt: `${event.systemPrompt}\n\nNo-progress guard: your previous run was stopped. ${evidenceText}\n` +
        (savedTools !== null
          ? "Tools are off for this reply. Answer the user's question in plain text."
          : "Do not rerun calls that produced these outputs. Use them, or try a genuinely different approach."),
    };
  });

  // agent_end exists on every Pi release; agent_settled only on newer ones.
  const settle = () => {
    streamAborted = false;
    scannedText.clear();
    restoreTools();
    pendingExplain = null;
    toolOnlyStreak = 0;
    statusAsked = false;
  };
  pi.on("agent_end", settle);
  pi.on("agent_settled", settle);
}
