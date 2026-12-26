/* Runs the Python engine off the main thread. Requests and plans are processed here, on the
   visitor's device; the only network traffic is reading public data. */
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let engine;
let historyUrl;

const post = (message) => self.postMessage(message);

async function getJson(url) {
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const reply = await fetch(url, { signal: AbortSignal.timeout(12000), cache: "no-store" });
      if (reply.ok) return await reply.json();
    } catch {
      /* fall through to the retry, then report the source as unavailable */
    }
  }
  return null;
}

let feeds;
let lastSnapshot = "";
async function refresh() {
  const names = Object.keys(feeds);
  const [payloads, history] = await Promise.all([
    Promise.all(names.map((n) => getJson(feeds[n]))),
    lastSnapshot ? null : getJson(historyUrl),
  ]);
  if (history) lastSnapshot = JSON.stringify(history);
  const raw = Object.fromEntries(names.map((n, i) => [n, payloads[i]]));
  let sources;
  try {
    sources = engine.browser_load(JSON.stringify(raw), lastSnapshot);
  } catch (error) {
    if (!lastSnapshot) throw error;
    lastSnapshot = ""; // an incompatible stored snapshot must not block live data
    sources = engine.browser_load(JSON.stringify(raw), "");
  }
  return JSON.parse(sources);
}

async function start({ base, history }) {
  historyUrl = history;
  post({ type: "progress", text: "Loading the checker" });
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const [py, wheel] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE, packages: ["numpy", "pydantic", "tzdata"] }),
    fetch(`${base}/engine/accesspath.whl`).then((r) => r.arrayBuffer()),
  ]);
  py.unpackArchive(wheel, "wheel");
  engine = py.pyimport("accesspath.service");
  feeds = JSON.parse(engine.browser_feeds());
  post({ type: "progress", text: "Reading today's notices" });
  post({ type: "ready", sources: await refresh() });
}

self.onmessage = async ({ data }) => {
  const { id, method, payload } = data;
  try {
    if (method === "start") return await start(payload);
    const result =
      method === "refresh"
        ? await refresh()
        : JSON.parse(await engine.browser_call(method, JSON.stringify(payload)));
    post({ type: "result", id, result });
  } catch (error) {
    const text = String(error?.message ?? error);
    // Python ValueErrors raised for the user are written in plain language; pass the last line on.
    const line = text.trim().split("\n").pop() ?? "";
    const friendly = line.startsWith("ValueError: ") ? line.slice(12) : null;
    post(method === "start" ? { type: "failed", text } : { type: "error", id, friendly });
  }
};
