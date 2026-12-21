// Steward's Chrome helper. It asks Steward (a program on this same computer) "anything to do?",
// does that one thing on the page you're looking at, and reports back. It never talks to the internet.
const STEWARD = "http://127.0.0.1:47822";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function post(path, body) {
  const r = await fetch(STEWARD + path, { method: "POST", body: JSON.stringify(body) });
  if (!r.ok) throw new Error("Steward said " + r.status);
  return r.json();
}

let running = false;
async function talkToSteward() {
  if (running) return;
  running = true;
  try {
    while (true) {
      // Steward holds this open for up to 20 seconds until there's something to do.
      const job = await post("/next", { version: chrome.runtime.getManifest().version });
      await chrome.runtime.getPlatformInfo(); // any chrome.* call stops Chrome putting us to sleep
      if (job.op === "reload") return chrome.runtime.reload(); // Steward updated these files
      if (!job.op) continue;
      let answer;
      try {
        answer = await doJob(job);
      } catch (e) {
        answer = { error: String(e.message || e) };
      }
      await post("/result", { id: job.id, answer });
    }
  } catch (e) {
    // Steward isn't running. The alarm below tries again.
  } finally {
    running = false;
  }
}

async function doJob(job) {
  if (job.op === "scan") return scan();
  const [r] = await chrome.scripting.executeScript({
    target: { tabId: job.tab, documentIds: [job.doc] },
    func: (op, args) => globalThis.__steward ? globalThis.__steward[op](...args) : { gone: true },
    args: [job.op, job.args],
  });
  return r.result;
}

async function scan() {
  let [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab) return { error: "no Chrome tab is open" };
  for (let i = 0; i < 20 && tab.status !== "complete"; i++) {
    await sleep(400);
    tab = await chrome.tabs.get(tab.id);
  }
  const target = { tabId: tab.id, allFrames: true };
  await chrome.scripting.executeScript({ target, files: ["page.js"] });
  const frames = await chrome.scripting.executeScript({ target, func: () => globalThis.__steward?.scan() });
  return {
    tab: tab.id, url: tab.url, title: tab.title,
    frames: frames.filter((f) => f.result).sort((a, b) => a.frameId - b.frameId)
      .map((f) => ({ doc: f.documentId, ...f.result })),
  };
}

chrome.alarms.create("steward", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(talkToSteward);
chrome.runtime.onStartup.addListener(talkToSteward);
chrome.runtime.onInstalled.addListener(talkToSteward);
chrome.tabs.onActivated.addListener(talkToSteward);
chrome.tabs.onUpdated.addListener(talkToSteward);
talkToSteward();
