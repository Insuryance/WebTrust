// WebTrust popup: sends the current tab's address to WebTrust running on this computer and shows the verdict.
const $ = (id) => document.getElementById(id);
const DEFAULT = "http://127.0.0.1:8000";
let tabUrl = "";

async function server() {
  const { server } = await chrome.storage.local.get("server");
  return (server || DEFAULT).replace(/\/+$/, "");
}

function say(text) { $("msg").textContent = text; }

function reasons(v) {
  const items = [...(v.gates || []), ...(v.red_flags || [])].slice(0, 4);
  if (!items.length && (v.green_flags || []).length) return v.green_flags.slice(0, 3);
  return items;
}

function show(v, base) {
  $("band").textContent = v.verdict || v.band;
  $("band").dataset.band = v.band;
  $("score").textContent = `Risk score ${v.risk_score} of 100 · ${v.state === "agreed" ? "both scans agree" : "scans disagree, treat with care"}`;
  const ul = $("why");
  ul.replaceChildren();
  for (const r of reasons(v)) {
    const li = document.createElement("li");
    li.append(r.check + " ");
    const ev = document.createElement("span");
    ev.textContent = r.evidence || "";
    li.append(ev);
    ul.append(li);
  }
  $("why-h").hidden = !ul.children.length;
  $("full").href = `${base}/#check`;
  $("result").hidden = false;
}

async function check() {
  const base = await server();
  $("check").disabled = true;
  $("result").hidden = true;
  say("Checking… this takes about a minute.");
  try {
    const res = await fetch(`${base}/api/scan`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: tabUrl, checker: true }),
    });
    if (!res.ok) throw new Error(`WebTrust answered ${res.status}: ${(await res.text()).slice(0, 120)}`);
    show(await res.json(), base);
    say("");
  } catch (e) {
    say(e instanceof TypeError
      ? `WebTrust isn't running at ${base}. Start it with "webtrust serve" and try again.`
      : e.message);
  } finally {
    $("check").disabled = false;
  }
}

(async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  tabUrl = tab && tab.url || "";
  const ok = /^https?:\/\//.test(tabUrl);
  $("site").textContent = ok ? new URL(tabUrl).hostname : "This page can't be checked";
  $("check").disabled = !ok;
  $("server").value = await server();
  $("server").addEventListener("change", (e) => chrome.storage.local.set({ server: e.target.value || DEFAULT }));
  $("check").addEventListener("click", check);
})();
