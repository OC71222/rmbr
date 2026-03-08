// ============================================================
// AI Browser Agent - Playwright + OpenAI gpt-4o vision + function caling
// run: npx tsx agent.ts
// ============================================================

import "dotenv/config";
import { chromium, type Browser, type BrowserContext, type Page } from "playwright";
import OpenAI from "openai";
import type { ChatCompletionMessageParam, ChatCompletionTool } from "openai/resources/chat/completions";
import * as fs from "fs";
import * as path from "path";

// task
const TASK =
  "Go to amazon.com, search for 'mechanical keyboard', filter results by 4+ stars and price under $50, then report the top 3 product names, prices, and ratings.";

// config
const MAX_STEPS = 50;
const VIEWPORT = { width: 1280, height: 720 };
const SCREENSHOT_HISTORY_KEEP = 3; // keep last N screesnhots as images

// colors for terminal output
const C = {
  cyan: "\x1b[36m",
  green: "\x1b[32m",
  red: "\x1b[31m",
  yellow: "\x1b[33m",
  dim: "\x1b[2m",
  reset: "\x1b[0m",
};

const log = {
  action: (msg: string) => console.log(`${C.cyan}▶ ${msg}${C.reset}`),
  success: (msg: string) => console.log(`${C.green}✓ ${msg}${C.reset}`),
  error: (msg: string) => console.log(`${C.red}✗ ${msg}${C.reset}`),
  think: (msg: string) => console.log(`${C.yellow}🧠 ${msg}${C.reset}`),
  dim: (msg: string) => console.log(`${C.dim}  ${msg}${C.reset}`),
};

// openai client
const openai = new OpenAI(); // uses OPENAI_API_KEY env var

// tool defintions for the model
const tools: ChatCompletionTool[] = [
  {
    type: "function",
    function: {
      name: "click",
      description: "Click the interactive element at the given index from the element list.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          elementIndex: { type: "number", description: "Index of the element to click" },
        },
        required: ["elementIndex"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "type_text",
      description:
        "Click an input element, clear it, type the given text. Optionally press Enter after.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          elementIndex: { type: "number", description: "Index of the element to type into" },
          text: { type: "string", description: "Text to type" },
          pressEnter: { type: "boolean", description: "Whether to press Enter after typing" },
        },
        required: ["elementIndex", "text", "pressEnter"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "scroll",
      description: "Scroll the page up or down by a given number of pixels.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          direction: { type: "string", enum: ["up", "down"], description: "Scroll direction" },
          amount: { type: "number", description: "Pixels to scroll" },
        },
        required: ["direction", "amount"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "navigate",
      description: "Navigate the browser to the given URL.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          url: { type: "string", description: "URL to navigate to" },
        },
        required: ["url"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "wait",
      description: "Wait for a number of seconds (max 10) for dynamic content to load.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          seconds: { type: "number", description: "Seconds to wait (max 10)" },
        },
        required: ["seconds"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "new_tab",
      description: "Open a new browser tab with the given URL and switch to it.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          url: { type: "string", description: "URL to open in the new tab" },
        },
        required: ["url"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "switch_tab",
      description: "Switch to a browser tab by its index (0-based) in the list of open tabs.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          tabIndex: { type: "number", description: "Index of the tab to switch to" },
        },
        required: ["tabIndex"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "go_back",
      description: "Navigate back in the browser history.",
      strict: true,
      parameters: { type: "object", properties: {}, required: [], additionalProperties: false },
    },
  },
  {
    type: "function",
    function: {
      name: "evaluate_js",
      description:
        "Execute arbitrary JavaScript in the page context and return the string result. Use for extracting text, reading values, etc.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          code: {
            type: "string",
            description: "JavaScript code to evaluate. Must return a string or be JSON.stringify-able.",
          },
        },
        required: ["code"],
        additionalProperties: false,
      },
    },
  },
  {
    type: "function",
    function: {
      name: "done",
      description: "Call this when the task is complete. Provide a summary of what was accomplished.",
      strict: true,
      parameters: {
        type: "object",
        properties: {
          result: { type: "string", description: "Summary of what was accomplished" },
        },
        required: ["result"],
        additionalProperties: false,
      },
    },
  },
];

// system prompt - built dynamically now (see buildSystemPrompt below)

// types
interface InteractiveElement {
  tag: string;
  text: string;
  id: string;
  role: string;
  href: string;
  placeholder: string;
  boundingBox: { x: number; y: number; width: number; height: number };
  index: number;
}

// memory related types
interface KeyElement {
  description: string;
  selector: string;
  location: string;
}

interface PageKnowledge {
  path: string;
  title: string;
  keyElements: KeyElement[];
  notes: string[];
}

interface SiteKBEntry {
  domain: string;
  lastUpdated: string;
  pages: Record<string, PageKnowledge>;
}

interface PlaybookStep {
  action: string;
  target: string;
  targetSelector: string;
  value?: string;
  url?: string;
  pageContext: string;
  note: string;
}

interface Playbook {
  id: string;
  domain: string;
  taskPattern: string;
  taskExample: string;
  lastUsed: string;
  steps: PlaybookStep[];
  totalStepsOriginal: number;
}

interface LoadedMemories {
  siteKBs: SiteKBEntry[];
  playbook: Playbook | null;
}

// memory dir path
const MEMORY_DIR = path.join(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1")), "memory");

// memory helpers
function normalizeDomain(domain: string): string {
  return domain.replace(/^www\./, "").toLowerCase();
}

function getDomainFromUrl(url: string): string {
  try {
    return normalizeDomain(new URL(url).hostname);
  } catch {
    return "";
  }
}

function getDomainHints(task: string): string[] {
  const domains: string[] = [];
  const keywordMap: Record<string, string> = {
    youtube: "youtube.com",
    google: "google.com",
    github: "github.com",
    twitter: "twitter.com",
    x: "x.com",
    reddit: "reddit.com",
    amazon: "amazon.com",
    wikipedia: "en.wikipedia.org",
    linkedin: "linkedin.com",
    stackoverflow: "stackoverflow.com",
    bing: "bing.com",
  };
  const lower = task.toLowerCase();
  for (const [keyword, domain] of Object.entries(keywordMap)) {
    if (lower.includes(keyword)) domains.push(domain);
  }
  // also try to grab domains from any URLs in the task string
  const urlRegex = /https?:\/\/([^\s/]+)/g;
  let match;
  while ((match = urlRegex.exec(task)) !== null) {
    domains.push(normalizeDomain(match[1]));
  }
  return [...new Set(domains)];
}

function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60);
}

function scorePlaybookMatch(playbook: Playbook, task: string): number {
  const taskWords = new Set(task.toLowerCase().split(/\W+/).filter((w) => w.length > 2));
  const patternWords = new Set(playbook.taskPattern.toLowerCase().split(/\W+/).filter((w) => w.length > 2));
  if (taskWords.size === 0 || patternWords.size === 0) return 0;
  let overlap = 0;
  for (const w of taskWords) {
    if (patternWords.has(w)) overlap++;
  }
  return overlap / Math.max(taskWords.size, patternWords.size);
}

function loadRelevantMemories(task: string): LoadedMemories {
  const result: LoadedMemories = { siteKBs: [], playbook: null };
  if (!fs.existsSync(MEMORY_DIR)) return result;

  const domainHints = getDomainHints(task);
  let bestPlaybookScore = 0.4; // min threshold for matching

  for (const domainDir of fs.readdirSync(MEMORY_DIR)) {
    const domainPath = path.join(MEMORY_DIR, domainDir);
    if (!fs.statSync(domainPath).isDirectory()) continue;
    if (domainHints.length > 0 && !domainHints.includes(normalizeDomain(domainDir))) continue;

    // load site knowlege base if it exists
    const kbPath = path.join(domainPath, "site-kb.json");
    if (fs.existsSync(kbPath)) {
      try {
        const kb: SiteKBEntry = JSON.parse(fs.readFileSync(kbPath, "utf-8"));
        result.siteKBs.push(kb);
      } catch {}
    }

    // check for matching playbooks
    const playbooksDir = path.join(domainPath, "playbooks");
    if (fs.existsSync(playbooksDir)) {
      for (const file of fs.readdirSync(playbooksDir)) {
        if (!file.endsWith(".json")) continue;
        try {
          const pb: Playbook = JSON.parse(fs.readFileSync(path.join(playbooksDir, file), "utf-8"));
          const score = scorePlaybookMatch(pb, task);
          if (score > bestPlaybookScore) {
            bestPlaybookScore = score;
            result.playbook = pb;
          }
        } catch {}
      }
    }
  }

  return result;
}

function mergeSiteKB(existing: SiteKBEntry, incoming: SiteKBEntry): SiteKBEntry {
  const merged = { ...existing, lastUpdated: incoming.lastUpdated };
  for (const [pagePath, pageKnowledge] of Object.entries(incoming.pages)) {
    if (!merged.pages[pagePath]) {
      merged.pages[pagePath] = pageKnowledge;
    } else {
      const ep = merged.pages[pagePath];
      // merge key elements (dedupe by desciption)
      const existingDescs = new Set(ep.keyElements.map((e) => e.description));
      for (const ke of pageKnowledge.keyElements) {
        if (!existingDescs.has(ke.description)) {
          ep.keyElements.push(ke);
        }
      }
      // dedupe notes too
      const existingNotes = new Set(ep.notes);
      for (const note of pageKnowledge.notes) {
        if (!existingNotes.has(note)) {
          ep.notes.push(note);
        }
      }
    }
  }
  return merged;
}

function buildRunSummary(messages: ChatCompletionMessageParam[]): string {
  const lines: string[] = [];
  for (const msg of messages) {
    if (msg.role === "system") continue;
    if (msg.role === "user") {
      if (Array.isArray(msg.content)) {
        for (const part of msg.content as any[]) {
          if (part.type === "text") lines.push(`[Page State] ${part.text.slice(0, 500)}`);
          // dont include images in the summary
        }
      } else if (typeof msg.content === "string") {
        lines.push(`[User] ${msg.content.slice(0, 300)}`);
      }
    } else if (msg.role === "assistant") {
      const am = msg as any;
      if (am.tool_calls) {
        for (const tc of am.tool_calls) {
          if (tc.type === "function") {
            lines.push(`[Action] ${tc.function.name}(${tc.function.arguments.slice(0, 150)})`);
          }
        }
      }
      if (am.content) lines.push(`[Assistant] ${String(am.content).slice(0, 200)}`);
    } else if (msg.role === "tool") {
      lines.push(`[Result] ${String((msg as any).content).slice(0, 200)}`);
    }
  }
  // cap at ~4000 chars so we dont blow up gpt-4o-mini's context
  const full = lines.join("\n");
  return full.length > 4000 ? full.slice(0, 4000) + "\n...(truncated)" : full;
}

async function extractMemories(
  messages: ChatCompletionMessageParam[],
  task: string
): Promise<{ siteKB: SiteKBEntry | null; playbook: Playbook | null }> {
  const summary = buildRunSummary(messages);
  const extractionPrompt = `You are analyzing a browser automation run. Extract structured memory for future reuse.

TASK: ${task}

RUN LOG:
${summary}

Return a JSON object with two keys:
1. "siteKB": Site knowledge for the domain(s) visited. Structure:
   { "domain": "hostname", "lastUpdated": "ISO date", "pages": { "/path": { "path": "/path", "title": "page title", "keyElements": [{ "description": "what it is", "selector": "CSS selector or description", "location": "where on page" }], "notes": ["useful observations"] } } }

2. "playbook": A reusable workflow. Structure:
   { "id": "slug-id", "domain": "hostname", "taskPattern": "generic description of task type", "taskExample": "${task}", "lastUsed": "ISO date", "steps": [{ "action": "action name", "target": "element description", "targetSelector": "selector if known", "value": "value if applicable", "url": "url if navigate", "pageContext": "what page you're on", "note": "why this step" }], "totalStepsOriginal": <number of steps in original run> }

Focus on the KEY elements and steps that would help skip exploration in future runs. Be concise.
If the run didn't complete successfully or visited no real pages, set both to null.`;

  const response = await openai.chat.completions.create({
    model: "gpt-4o-mini",
    messages: [{ role: "user", content: extractionPrompt }],
    response_format: { type: "json_object" },
    max_tokens: 1500,
  });

  const content = response.choices[0]?.message?.content;
  if (!content) return { siteKB: null, playbook: null };

  try {
    const parsed = JSON.parse(content);
    return { siteKB: parsed.siteKB || null, playbook: parsed.playbook || null };
  } catch {
    return { siteKB: null, playbook: null };
  }
}

function saveMemories(siteKB: SiteKBEntry | null, playbook: Playbook | null): void {
  if (siteKB && siteKB.domain) {
    siteKB.domain = normalizeDomain(siteKB.domain);
    const domainDir = path.join(MEMORY_DIR, siteKB.domain);
    fs.mkdirSync(domainDir, { recursive: true });
    const kbPath = path.join(domainDir, "site-kb.json");

    let finalKB = siteKB;
    if (fs.existsSync(kbPath)) {
      try {
        const existing: SiteKBEntry = JSON.parse(fs.readFileSync(kbPath, "utf-8"));
        finalKB = mergeSiteKB(existing, siteKB);
      } catch {}
    }
    fs.writeFileSync(kbPath, JSON.stringify(finalKB, null, 2));
    log.success(`Saved site KB for ${siteKB.domain}`);
  }

  if (playbook && playbook.domain) {
    playbook.domain = normalizeDomain(playbook.domain);
    const playbooksDir = path.join(MEMORY_DIR, playbook.domain, "playbooks");
    fs.mkdirSync(playbooksDir, { recursive: true });

    // see if theres already a simlar playbook we should overwrite
    let targetFile: string | null = null;
    if (fs.existsSync(playbooksDir)) {
      for (const file of fs.readdirSync(playbooksDir)) {
        if (!file.endsWith(".json")) continue;
        try {
          const existing: Playbook = JSON.parse(fs.readFileSync(path.join(playbooksDir, file), "utf-8"));
          if (scorePlaybookMatch(existing, playbook.taskPattern) > 0.7) {
            targetFile = file;
            break;
          }
        } catch {}
      }
    }

    if (!targetFile) {
      targetFile = `${slugify(playbook.taskPattern)}.json`;
    }
    fs.writeFileSync(path.join(playbooksDir, targetFile), JSON.stringify(playbook, null, 2));
    log.success(`Saved playbook: ${targetFile}`);
  }
}

function buildSystemPrompt(task: string, memories: LoadedMemories): string {
  let prompt = `You are a browser automation agent. You can see a screenshot of the current browser page and a list of interactive elements with their indices and bounding boxes.

Your goal is to complete the following task: ${task}

Available actions: click, type_text, scroll, navigate, wait, new_tab, switch_tab, go_back, evaluate_js, done.`;

  // add site knowledge if we have any
  if (memories.siteKBs.length > 0) {
    prompt += `\n\n== SITE KNOWLEDGE ==\nHere's what you already know about the sites you'll be visiting:\n`;
    for (const kb of memories.siteKBs) {
      prompt += `\n--- ${kb.domain} ---\n`;
      for (const [pagePath, page] of Object.entries(kb.pages)) {
        prompt += `Page: ${pagePath} ("${page.title}")\n`;
        if (page.keyElements.length > 0) {
          prompt += `Key elements:\n`;
          for (const el of page.keyElements) {
            prompt += `  - ${el.description} [${el.selector}] (${el.location})\n`;
          }
        }
        if (page.notes.length > 0) {
          prompt += `Notes: ${page.notes.join("; ")}\n`;
        }
      }
    }
  }

  // inject playbook if theres a matching one
  if (memories.playbook) {
    prompt += `\n\n== SUGGESTED WORKFLOW ==\nA similar task ("${memories.playbook.taskExample}") was completed before. Here's the workflow that worked:\n`;
    for (let i = 0; i < memories.playbook.steps.length; i++) {
      const s = memories.playbook.steps[i];
      prompt += `${i + 1}. ${s.action}: ${s.target}`;
      if (s.value) prompt += ` = "${s.value}"`;
      if (s.note) prompt += ` (${s.note})`;
      prompt += `\n`;
    }
    prompt += `\nYou can follow this workflow as a guide, but adapt if the page has changed.\n`;
  }

  // strategy tips for the model
  prompt += `
Strategy:
- Analyze the screenshot and element list to understand the current page state.
- Choose ONE action per turn. Be precise with element indices.
- After clicking links that open in new tabs, use switch_tab to focus the new tab.
- When scrolling, use 500-800px increments.
- If a page is loading or elements haven't appeared yet, use wait.
- If you need to extract specific text or data, use evaluate_js.
- When you have completed the task or gathered all needed info, call done with a summary.
- If stuck, try scrolling or navigating differently. Don't repeat the same failing action.
- Prefer clicking elements by their index from the element list rather than navigating to raw URLs when possible.`;

  return prompt;
}

// helpers
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function takeScreenshot(page: Page): Promise<string> {
  const buf = await page.screenshot({ type: "jpeg", quality: 80, fullPage: false });
  return buf.toString("base64");
}

async function extractInteractiveElements(page: Page): Promise<InteractiveElement[]> {
  return page.evaluate(() => {
    const selectors =
      'a, button, input, textarea, select, [role="button"], [role="link"], [role="tab"], [onclick]';
    const els = Array.from(document.querySelectorAll(selectors));
    const results: any[] = [];
    let idx = 0;

    for (const el of els) {
      const rect = el.getBoundingClientRect();
      // skip invisible or offscreen elements
      if (rect.width === 0 || rect.height === 0) continue;
      if (rect.bottom < 0 || rect.top > window.innerHeight) continue;
      if (rect.right < 0 || rect.left > window.innerWidth) continue;

      const style = window.getComputedStyle(el);
      if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0")
        continue;
      // offsetParent is null for hidden elemnts (but not fixed/sticky ones)
      if (
        (el as HTMLElement).offsetParent === null &&
        style.position !== "fixed" &&
        style.position !== "sticky"
      )
        continue;

      const text = (el.textContent || "").trim().slice(0, 80);
      results.push({
        tag: el.tagName.toLowerCase(),
        text,
        id: el.id || "",
        role: el.getAttribute("role") || "",
        href: (el as HTMLAnchorElement).href || "",
        placeholder: (el as HTMLInputElement).placeholder || "",
        boundingBox: {
          x: Math.round(rect.x),
          y: Math.round(rect.y),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
        },
        index: idx,
      });
      idx++;
    }
    return results;
  });
}

function formatElements(elements: InteractiveElement[]): string {
  return elements
    .map((e) => {
      const label = e.text || e.placeholder || e.id || e.href || "(no label)";
      const cx = e.boundingBox.x + Math.round(e.boundingBox.width / 2);
      const cy = e.boundingBox.y + Math.round(e.boundingBox.height / 2);
      return `[${e.index}] <${e.tag}> '${label.slice(0, 60)}' at (${cx}, ${cy})`;
    })
    .join("\n");
}

// trims old screenshots from message history so we dont waste tokens
// only keeps the last N screenshots, replaces older ones with placeholder
function trimScreenshotHistory(messages: ChatCompletionMessageParam[]): void {
  let screenshotCount = 0;
  // walk backwards thru messages
  for (let i = messages.length - 1; i >= 0; i--) {
    const msg = messages[i];
    if (msg.role !== "user") continue;
    if (!Array.isArray(msg.content)) continue;

    const hasImage = (msg.content as any[]).some(
      (part: any) => part.type === "image_url"
    );
    if (!hasImage) continue;

    screenshotCount++;
    if (screenshotCount > SCREENSHOT_HISTORY_KEEP) {
      // swap out image w/ placeholder text
      msg.content = (msg.content as any[]).map((part: any) => {
        if (part.type === "image_url") {
          return { type: "text" as const, text: "[Screenshot from earlier step omitted]" };
        }
        return part;
      });
    }
  }
}

// action execution - handles all the diffrent tool calls
async function executeAction(
  name: string,
  args: any,
  page: Page,
  context: BrowserContext,
  elements: InteractiveElement[]
): Promise<{ result: string; newPage?: Page }> {
  switch (name) {
    case "click": {
      const el = elements[args.elementIndex];
      if (!el) return { result: `Error: no element at index ${args.elementIndex}` };
      const cx = el.boundingBox.x + el.boundingBox.width / 2;
      const cy = el.boundingBox.y + el.boundingBox.height / 2;
      await page.mouse.click(cx, cy);
      try {
        await page.waitForLoadState("domcontentloaded", { timeout: 10000 });
      } catch {}
      return { result: `Clicked element [${args.elementIndex}] <${el.tag}> '${el.text.slice(0, 40)}'` };
    }

    case "type_text": {
      const el = elements[args.elementIndex];
      if (!el) return { result: `Error: no element at index ${args.elementIndex}` };
      const cx = el.boundingBox.x + el.boundingBox.width / 2;
      const cy = el.boundingBox.y + el.boundingBox.height / 2;
      await page.mouse.click(cx, cy);
      // triple click to select all then clear it
      await page.mouse.click(cx, cy, { clickCount: 3 });
      await page.keyboard.press("Backspace");
      await page.keyboard.type(args.text, { delay: 30 });
      if (args.pressEnter) {
        await page.keyboard.press("Enter");
        try {
          await page.waitForLoadState("domcontentloaded", { timeout: 10000 });
        } catch {}
      }
      return {
        result: `Typed '${args.text}' into [${args.elementIndex}]${args.pressEnter ? " and pressed Enter" : ""}`,
      };
    }

    case "scroll": {
      const dy = args.direction === "down" ? args.amount : -args.amount;
      await page.mouse.wheel(0, dy);
      await sleep(500);
      return { result: `Scrolled ${args.direction} by ${args.amount}px` };
    }

    case "navigate": {
      await page.goto(args.url, { waitUntil: "domcontentloaded", timeout: 15000 });
      return { result: `Navigated to ${args.url}` };
    }

    case "wait": {
      const secs = Math.min(args.seconds, 10);
      await sleep(secs * 1000);
      return { result: `Waited ${secs} seconds` };
    }

    case "new_tab": {
      const newPage = await context.newPage();
      await newPage.goto(args.url, { waitUntil: "domcontentloaded", timeout: 15000 });
      return { result: `Opened new tab: ${args.url}`, newPage };
    }

    case "switch_tab": {
      const pages = context.pages();
      if (args.tabIndex < 0 || args.tabIndex >= pages.length) {
        return { result: `Error: tab index ${args.tabIndex} out of range (${pages.length} tabs open)` };
      }
      const targetPage = pages[args.tabIndex];
      await targetPage.bringToFront();
      return { result: `Switched to tab ${args.tabIndex}: ${targetPage.url()}`, newPage: targetPage };
    }

    case "go_back": {
      await page.goBack({ waitUntil: "domcontentloaded", timeout: 10000 }).catch(() => {});
      return { result: `Navigated back` };
    }

    case "evaluate_js": {
      try {
        const raw = await page.evaluate(args.code);
        const result = typeof raw === "string" ? raw : JSON.stringify(raw, null, 2);
        return { result: `JS result:\n${result?.slice(0, 2000) ?? "undefined"}` };
      } catch (err: any) {
        return { result: `JS error: ${err.message}` };
      }
    }

    case "done": {
      return { result: args.result };
    }

    default:
      return { result: `Unknown action: ${name}` };
  }
}

// main loop
async function main() {
  console.log(`\n${C.green}═══════════════════════════════════════════════${C.reset}`);
  console.log(`${C.green}  AI Browser Agent${C.reset}`);
  console.log(`${C.green}═══════════════════════════════════════════════${C.reset}`);
  console.log(`${C.dim}  Task: ${TASK}${C.reset}\n`);

  // try to load any saved memeories for this task
  const memories = loadRelevantMemories(TASK);
  if (memories.siteKBs.length > 0) {
    log.success(`Loaded memories: ${memories.siteKBs.map((kb) => kb.domain).join(", ")}`);
  }
  if (memories.playbook) {
    log.success(`Loaded playbook: "${memories.playbook.taskPattern}" (${memories.playbook.steps.length} steps)`);
  }
  if (memories.siteKBs.length === 0 && !memories.playbook) {
    log.dim("No relevant memories found — starting fresh.");
  }

  const systemPrompt = buildSystemPrompt(TASK, memories);

  const browser: Browser = await chromium.launch({
    headless: false,
    args: [`--window-size=${VIEWPORT.width},${VIEWPORT.height + 100}`],
  });
  const context: BrowserContext = await browser.newContext({ viewport: VIEWPORT });
  let page: Page = await context.newPage();
  await page.goto("about:blank");

  const messages: ChatCompletionMessageParam[] = [{ role: "system", content: systemPrompt }];

  let step = 0;
  let done = false;

  while (step < MAX_STEPS && !done) {
    step++;
    console.log(`\n${C.cyan}── Step ${step} ──────────────────────────────────${C.reset}`);
    log.dim(`URL: ${page.url()}`);

    // take screenshot of current page
    let screenshotB64: string;
    try {
      screenshotB64 = await takeScreenshot(page);
    } catch (err: any) {
      log.error(`Screenshot failed: ${err.message}`);
      screenshotB64 = "";
    }

    // grab all the interactable elements on the page
    let elements: InteractiveElement[] = [];
    try {
      elements = await extractInteractiveElements(page);
    } catch (err: any) {
      log.error(`Element extraction failed: ${err.message}`);
    }

    const elementsText = formatElements(elements);
    log.dim(`Found ${elements.length} interactive elements`);

    // build the message to send to the model (screenshot + element list)
    const pageInfo = `Current URL: ${page.url()}\nPage title: ${await page.title().catch(() => "(unknown)")}\nOpen tabs: ${context.pages().map((p, i) => `[${i}] ${p.url()}`).join(", ")}\n\nInteractive elements:\n${elementsText || "(none found)"}`;

    const userContent: any[] = [{ type: "text", text: pageInfo }];
    if (screenshotB64) {
      userContent.push({
        type: "image_url",
        image_url: { url: `data:image/jpeg;base64,${screenshotB64}`, detail: "low" },
      });
    }

    messages.push({ role: "user", content: userContent });

    // trim old screenshots so we dont run out of context
    trimScreenshotHistory(messages);

    // call openai
    log.think("Thinking...");
    let response;
    try {
      response = await openai.chat.completions.create({
        model: "gpt-4o",
        messages,
        tools,
        tool_choice: "required",
        max_tokens: 1024,
      });
    } catch (err: any) {
      log.error(`OpenAI API error: ${err.message}`);
      await sleep(2000);
      continue;
    }

    const choice = response.choices[0];
    const assistantMsg = choice.message;

    // add to message histroy
    messages.push(assistantMsg as ChatCompletionMessageParam);

    // handle the response
    if (assistantMsg.tool_calls && assistantMsg.tool_calls.length > 0) {
      // process tool calls (usually just one at a time)
      for (const toolCall of assistantMsg.tool_calls) {
        if (toolCall.type !== "function") continue;
        const fnName = toolCall.function.name;
        let fnArgs: any;
        try {
          fnArgs = JSON.parse(toolCall.function.arguments);
        } catch {
          fnArgs = {};
        }

        log.action(`${fnName}(${JSON.stringify(fnArgs).slice(0, 100)})`);

        if (fnName === "done") {
          log.success(`Task complete!`);
          console.log(`\n${C.green}Result:${C.reset}\n${fnArgs.result}\n`);

          messages.push({
            role: "tool",
            tool_call_id: toolCall.id,
            content: fnArgs.result,
          });

          // save what we learned for next time
          try {
            log.dim("Extracting memories from this run...");
            const { siteKB, playbook } = await extractMemories(messages, TASK);
            saveMemories(siteKB, playbook);
          } catch (err: any) {
            log.error(`Memory extraction failed (non-fatal): ${err.message}`);
          }

          done = true;
          break;
        }

        // execute the action
        let actionResult: string;
        try {
          const { result, newPage } = await executeAction(fnName, fnArgs, page, context, elements);
          actionResult = result;
          if (newPage) page = newPage;
          log.success(actionResult.slice(0, 100));
        } catch (err: any) {
          actionResult = `Error executing ${fnName}: ${err.message}`;
          log.error(actionResult);
        }

        // append tool result
        messages.push({
          role: "tool",
          tool_call_id: toolCall.id,
          content: actionResult,
        });
      }
    } else if (assistantMsg.content) {
      // model just said something without calling a tool
      log.think(`Model says: ${assistantMsg.content.slice(0, 200)}`);
    } else {
      log.error("No tool calls and no content in response");
    }

    // small delay to avoid rate limitting
    await sleep(1000);
  }

  if (step >= MAX_STEPS) {
    log.error(`Reached maximum steps (${MAX_STEPS}). Stopping.`);
  }

  console.log(`\n${C.dim}Closing browser...${C.reset}`);
  await browser.close();
}

main().catch((err) => {
  console.error(`${C.red}Fatal error: ${err.message}${C.reset}`);
  process.exit(1);
});
