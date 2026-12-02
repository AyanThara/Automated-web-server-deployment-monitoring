const AUTO_REFRESH_MS = 10000;
const ALLOWED_STATES = new Set(["online", "offline", "error", "running", "stopped", "checking", "demo"]);
const $ = (id) => document.getElementById(id);

const IS_LOCAL_HOST =
  window.location.hostname === "127.0.0.1" ||
  window.location.hostname === "localhost";
const FORCE_DEMO = new URLSearchParams(window.location.search).get("demo") === "1";
const IS_PRESENTATION_MODE = !IS_LOCAL_HOST || FORCE_DEMO;

let demoCheckCount = 3;

function safeState(raw, fallback = "error") {
  return ALLOWED_STATES.has(raw) ? raw : fallback;
}

function setBadge(id, rawState, label) {
  const el = $(id);
  const state = safeState(rawState, "checking");
  el.className = "badge " + state;
  el.textContent = label || state.toUpperCase();
}

function formatEndpoint(ep) {
  if (!ep) return "-";
  if (ep.code !== null && ep.code !== undefined) {
    const bodyPart = ep.body ? " (" + ep.body + ")" : "";
    const errPart = ep.error ? " - " + ep.error : "";
    return "HTTP " + ep.code + bodyPart + errPart;
  }
  return "No response (" + (ep.error || "unreachable") + ")";
}

function updateServerCard(prefix, data) {
  const status = safeState(data.status);
  setBadge(prefix + "-badge", status, status.toUpperCase());
  $(prefix + "-home").textContent = formatEndpoint(data.home);
  $(prefix + "-health").textContent = formatEndpoint(data.health);
  $(prefix + "-ms").textContent =
    data.home && data.health
      ? data.home.ms + " ms (/) / " + data.health.ms + " ms (/health)"
      : "-";
  $(prefix + "-checks").textContent =
    data.successful_checks + " / " + data.total_checks + " checks";
  $(prefix + "-detail").textContent = data.detail || "-";
}

function makeCell(text, stateClass) {
  const td = document.createElement("td");
  if (stateClass) {
    td.className = "state-" + safeState(stateClass);
  }
  td.textContent = text;
  return td;
}

function clearDashboardOnError() {
  setBadge("overall-badge", "offline", "MONITOR UNREACHABLE");
  setBadge("nginx-badge", "checking", "UNKNOWN");
  setBadge("ansible-badge", "checking", "UNKNOWN");
  setBadge("puppet-badge", "checking", "UNKNOWN");

  for (const id of [
    "nginx-pid", "nginx-detail", "last-checked",
    "ansible-home", "ansible-health", "ansible-ms", "ansible-checks", "ansible-detail",
    "puppet-home", "puppet-health", "puppet-ms", "puppet-checks", "puppet-detail",
  ]) {
    $(id).textContent = "-";
  }
  $("history-body").replaceChildren();
}

function renderSnapshot(data, isDemo = false) {
  if (isDemo) {
    setBadge("overall-badge", "demo", "PRESENTATION DEMO");
  } else {
    const overall = safeState(data.overall_status);
    const overallLabel = overall === "online"
      ? "ALL HEALTHY"
      : overall === "offline"
        ? "ALL OFFLINE"
        : "DEGRADED / ERROR";
    setBadge("overall-badge", overall, overallLabel);
  }

  $("last-checked").textContent = data.checked_at || "-";

  const nginx = data.nginx || {};
  const nginxState = safeState(nginx.status);
  setBadge("nginx-badge", nginxState, nginxState.toUpperCase());
  $("nginx-pid").textContent = nginx.pid !== null && nginx.pid !== undefined ? String(nginx.pid) : "-";
  $("nginx-detail").textContent = nginx.detail || "-";

  if (data.ansible) updateServerCard("ansible", data.ansible);
  if (data.puppet) updateServerCard("puppet", data.puppet);

  const rows = (data.history || []).map((item) => {
    const tr = document.createElement("tr");
    const pidLabel = item.nginx_pid !== null && item.nginx_pid !== undefined
      ? item.nginx_status.toUpperCase() + " (PID " + item.nginx_pid + ")"
      : item.nginx_status.toUpperCase();

    tr.append(
      makeCell(item.time || "-"),
      makeCell(pidLabel, item.nginx_status),
      makeCell(item.ansible_status.toUpperCase(), item.ansible_status),
      makeCell(item.puppet_status.toUpperCase(), item.puppet_status),
      makeCell(item.ansible_ms + " ms / " + item.puppet_ms + " ms")
    );
    return tr;
  });
  $("history-body").replaceChildren(...rows);
}

function formatTimestamp(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    date.getFullYear() + "-" +
    pad(date.getMonth() + 1) + "-" +
    pad(date.getDate()) + " " +
    pad(date.getHours()) + ":" +
    pad(date.getMinutes()) + ":" +
    pad(date.getSeconds())
  );
}

function buildPresentationSnapshot(increment = false) {
  if (increment) {
    demoCheckCount += 1;
  }
  const now = new Date();
  const history = [];
  const sampleCount = Math.min(demoCheckCount, 20);
  for (let i = 0; i < sampleCount; i += 1) {
    const ts = new Date(now.getTime() - i * AUTO_REFRESH_MS);
    history.push({
      time: formatTimestamp(ts),
      nginx_status: "running",
      nginx_pid: "local-demo",
      ansible_status: "online",
      ansible_ms: 2.4,
      puppet_status: "online",
      puppet_ms: 1.9,
    });
  }

  return {
    checked_at: formatTimestamp(now) + " (Sample)",
    overall_status: "online",
    nginx: {
      status: "running",
      pid: "local-demo",
      detail: "Sample state (live process runs locally on macOS via sh.brew.nginx)",
    },
    ansible: {
      status: "online",
      detail: "Sample: Homepage 200 and /health OK (local :8080)",
      home: { code: 200, ms: 1.8, body: null, error: null },
      health: { code: 200, ms: 0.6, body: "OK", error: null },
      successful_checks: demoCheckCount,
      total_checks: demoCheckCount,
    },
    puppet: {
      status: "online",
      detail: "Sample: Homepage 200 and /health OK (local :8081)",
      home: { code: 200, ms: 1.4, body: null, error: null },
      health: { code: 200, ms: 0.5, body: "OK", error: null },
      successful_checks: demoCheckCount,
      total_checks: demoCheckCount,
    },
    history,
  };
}

async function fetchStatus(forceRefresh = false) {
  if (IS_PRESENTATION_MODE) {
    renderSnapshot(buildPresentationSnapshot(forceRefresh), true);
    return;
  }

  const btn = $("refresh-btn");
  if (forceRefresh) {
    btn.disabled = true;
    btn.textContent = "Refreshing...";
  }

  try {
    const endpoint = forceRefresh ? "/api/status?refresh=1" : "/api/status";
    const res = await fetch(endpoint, { cache: "no-store" });
    if (!res.ok) {
      throw new Error("HTTP " + res.status);
    }
    const data = await res.json();
    renderSnapshot(data, false);
  } catch (_err) {
    clearDashboardOnError();
  } finally {
    if (forceRefresh) {
      btn.disabled = false;
      btn.textContent = "Refresh Now";
    }
  }
}

if (IS_PRESENTATION_MODE) {
  $("header-subtitle").textContent =
    "Public Presentation Dashboard (Static Vercel Hosting) • Live monitoring runs locally on macOS";
  $("mode-banner").classList.remove("hidden");
}

$("refresh-btn").addEventListener("click", () => fetchStatus(true));

fetchStatus(false);
setInterval(() => fetchStatus(false), AUTO_REFRESH_MS);

