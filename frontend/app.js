/* rmbr — n8n-style Workflow Graph */

// --- Layout Config ---
const NODE_W = 180;
const NODE_H = 56;
const DOMAIN_W = 160;
const DOMAIN_H = 48;
const COL_GAP = 240;
const ROW_GAP = 68;
const GRID_COLS = 3;
const PAD_TOP = 80;
const PAD_LEFT = 120;
const TREE_PAD = 60; // vertical padding between trees in a column

// --- Colors ---
const DOMAIN_COLORS = [
  "#6366f1", "#8b5cf6", "#a855f7", "#ec4899",
  "#f43f5e", "#f97316", "#eab308", "#22c55e", "#06b6d4",
];

function confidenceTextColor(conf) {
  if (conf >= 0.85) return "#4ade80";
  if (conf >= 0.6) return "#facc15";
  return "#fb7185";
}

// --- State ---
let graphData = { nodes: [], links: [] };
let svg, g, zoom;
let connGroup, domGroup, taskGroup;
let domainColorMap = {};
let selectedNode = null;

const W = () => window.innerWidth;
const H = () => window.innerHeight;

// --- Compute Layout: stack trees vertically per column, no overlap ---
function computeLayout(data) {
  const domains = data.nodes.filter(n => n.type === "domain");
  const tasks = data.nodes.filter(n => n.type === "task");

  const tasksByDomain = {};
  tasks.forEach(t => {
    if (!tasksByDomain[t.domain]) tasksByDomain[t.domain] = [];
    tasksByDomain[t.domain].push(t);
  });

  // Split domains into columns
  const columns = [];
  for (let i = 0; i < GRID_COLS; i++) columns.push([]);
  domains.forEach((d, i) => columns[i % GRID_COLS].push(d));

  // For each column, stack trees vertically so they never overlap
  columns.forEach((col, colIdx) => {
    let yOffset = PAD_TOP;
    const xBase = PAD_LEFT + colIdx * (COL_GAP + NODE_W + 120);

    col.forEach(d => {
      const domTasks = tasksByDomain[d.label] || [];
      const treeHeight = domTasks.length * ROW_GAP;

      // Domain sits vertically centered next to its tasks
      d.x = xBase;
      d.y = yOffset + treeHeight / 2;

      // Tasks stacked vertically to the right
      domTasks.forEach((t, i) => {
        t.x = xBase + COL_GAP;
        t.y = yOffset + i * ROW_GAP;
      });

      yOffset += treeHeight + TREE_PAD;
    });
  });
}

// --- Bezier connector ---
function connectorPath(link) {
  const src = getNodeById(link.source);
  const tgt = getNodeById(link.target);
  if (!src || !tgt) return "";

  const x1 = src.x + DOMAIN_W / 2;
  const y1 = src.y;
  const x2 = tgt.x - NODE_W / 2;
  const y2 = tgt.y;
  const mx = (x1 + x2) / 2;

  return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`;
}

function getNodeById(idOrObj) {
  if (typeof idOrObj === "object") return idOrObj;
  return graphData.nodes.find(n => n.id === idOrObj);
}

// --- Drag behavior ---
function makeDrag(nodeType) {
  const nw = nodeType === "domain" ? DOMAIN_W : NODE_W;
  const nh = nodeType === "domain" ? DOMAIN_H : NODE_H;

  return d3.drag()
    .on("start", function(event) {
      d3.select(this).raise();
      event.sourceEvent.stopPropagation();
    })
    .on("drag", function(event, d) {
      d.x += event.dx;
      d.y += event.dy;
      d3.select(this).attr("transform", `translate(${d.x - nw / 2},${d.y - nh / 2})`);
      updateConnectors();
    });
}

function updateConnectors() {
  if (!connGroup) return;
  connGroup.selectAll("path.conn-line").attr("d", connectorPath);

}

// --- Init ---
async function initGraph() {
  const resp = await fetch("/api/graph");
  graphData = await resp.json();
  computeLayout(graphData);

  svg = d3.select("#graph-svg")
    .attr("width", W())
    .attr("height", H());

  zoom = d3.zoom()
    .scaleExtent([0.1, 3])
    .on("zoom", (e) => g.attr("transform", e.transform));
  svg.call(zoom);

  svg.on("click", (e) => {
    if (e.target === svg.node()) {
      document.getElementById("detail-panel").classList.remove("open");
      selectedNode = null;
    }
  });

  g = svg.append("g");
  connGroup = g.append("g").attr("class", "connectors");
  domGroup = g.append("g").attr("class", "domain-nodes");
  taskGroup = g.append("g").attr("class", "task-nodes");

  renderGraph();
  updateStats();
  fitView(800);
}

// --- Render ---
function renderGraph() {
  connGroup.selectAll("*").remove();
  domGroup.selectAll("*").remove();
  taskGroup.selectAll("*").remove();

  const domains = graphData.nodes.filter(n => n.type === "domain");
  const tasks = graphData.nodes.filter(n => n.type === "task");
  domainColorMap = {};
  domains.forEach((d, i) => { domainColorMap[d.label] = DOMAIN_COLORS[i % DOMAIN_COLORS.length]; });

  // --- Connectors ---
  connGroup.selectAll("path.conn-line")
    .data(graphData.links)
    .enter().append("path")
    .attr("class", "conn-line")
    .attr("d", connectorPath)
    .attr("fill", "none")
    .attr("stroke", d => {
      const src = getNodeById(d.source);
      return src ? (domainColorMap[src.label] || "#555") : "#555";
    })
    .attr("stroke-opacity", 0.18)
    .attr("stroke-width", 1.5);

  // --- Domain Cards ---
  const domCards = domGroup.selectAll("g.domain-card")
    .data(domains, d => d.id)
    .enter().append("g")
    .attr("class", "domain-card")
    .attr("transform", d => `translate(${d.x - DOMAIN_W / 2},${d.y - DOMAIN_H / 2})`)
    .style("cursor", "grab")
    .call(makeDrag("domain"))
    .on("click", (e, d) => { e.stopPropagation(); handleNodeClick(d); });

  domCards.append("rect")
    .attr("width", DOMAIN_W)
    .attr("height", DOMAIN_H)
    .attr("rx", 10)
    .attr("fill", (d, i) => DOMAIN_COLORS[i % DOMAIN_COLORS.length])
    .attr("fill-opacity", 0.12)
    .attr("stroke", (d, i) => DOMAIN_COLORS[i % DOMAIN_COLORS.length])
    .attr("stroke-opacity", 0.4)
    .attr("stroke-width", 1.5);

  domCards.append("rect")
    .attr("width", 4)
    .attr("height", DOMAIN_H)
    .attr("rx", 2)
    .attr("fill", (d, i) => DOMAIN_COLORS[i % DOMAIN_COLORS.length])
    .attr("fill-opacity", 0.7);

  domCards.append("text")
    .attr("x", 16).attr("y", 20)
    .attr("fill", "rgba(220,220,220,0.9)")
    .attr("font-family", "var(--font-display)")
    .attr("font-size", "11px")
    .attr("font-weight", "700")
    .attr("letter-spacing", "1.5px")
    .text(d => d.label.toUpperCase());

  domCards.append("text")
    .attr("x", 16).attr("y", 36)
    .attr("fill", "rgba(160,160,160,0.6)")
    .attr("font-family", "var(--font-mono)")
    .attr("font-size", "10px")
    .text(d => `${d.task_count} tasks / ${(d.total_runs || 0).toLocaleString()} runs`);

  // --- Task Cards ---
  const taskCards = taskGroup.selectAll("g.task-card")
    .data(tasks, d => d.id)
    .enter().append("g")
    .attr("class", "task-card")
    .attr("transform", d => `translate(${d.x - NODE_W / 2},${d.y - NODE_H / 2})`)
    .style("cursor", "grab")
    .call(makeDrag("task"))
    .on("click", (e, d) => { e.stopPropagation(); handleNodeClick(d); })
    .on("mouseenter", function() {
      d3.select(this).select("rect.card-bg")
        .transition().duration(150)
        .attr("stroke-opacity", 0.6)
        .attr("fill-opacity", 0.14);
    })
    .on("mouseleave", function() {
      d3.select(this).select("rect.card-bg")
        .transition().duration(200)
        .attr("stroke-opacity", 0.25)
        .attr("fill-opacity", 0.05);
    });

  taskCards.append("rect")
    .attr("class", "card-bg")
    .attr("width", NODE_W)
    .attr("height", NODE_H)
    .attr("rx", 8)
    .attr("fill", d => domainColorMap[d.domain] || "#888")
    .attr("fill-opacity", 0.05)
    .attr("stroke", d => domainColorMap[d.domain] || "#888")
    .attr("stroke-opacity", 0.25)
    .attr("stroke-width", 1);

  taskCards.append("text")
    .attr("x", 12).attr("y", 22)
    .attr("fill", "rgba(200,200,200,0.85)")
    .attr("font-family", "var(--font-mono)")
    .attr("font-size", "10px")
    .text(d => {
      let label = d.label.replace(/ on \S+$/, "");
      return label.length > 24 ? label.slice(0, 22) + "..." : label;
    });

  taskCards.append("text")
    .attr("x", 12).attr("y", 40)
    .attr("fill", d => confidenceTextColor(d.confidence || 0))
    .attr("font-family", "var(--font-mono)")
    .attr("font-size", "9px")
    .attr("font-weight", "500")
    .text(d => `${((d.confidence || 0) * 100).toFixed(0)}% conf`);

  taskCards.append("text")
    .attr("x", NODE_W - 12).attr("y", 40)
    .attr("text-anchor", "end")
    .attr("fill", "rgba(140,140,140,0.5)")
    .attr("font-family", "var(--font-mono)")
    .attr("font-size", "9px")
    .text(d => `${(d.run_count || 0).toLocaleString()} runs`);
}

// --- Click Detail Panel ---
function handleNodeClick(node) {
  if (!node) return;
  selectedNode = node;

  const panel = document.getElementById("detail-panel");
  document.getElementById("detail-title").textContent = node.label;
  document.getElementById("detail-domain").textContent = node.domain || node.label;

  const conf = node.confidence || node.avg_confidence || 0;
  document.getElementById("detail-confidence-bar").style.width = `${conf * 100}%`;
  document.getElementById("detail-confidence-text").textContent = `Confidence: ${(conf * 100).toFixed(0)}%`;
  document.getElementById("detail-runs").textContent = `Runs: ${(node.run_count || node.total_runs || 0).toLocaleString()}`;

  const actionsDiv = document.getElementById("detail-actions");
  const actions = node.optimal_actions || [];
  if (actions.length) {
    actionsDiv.innerHTML = "<h4>Optimal Path</h4><ol>" +
      actions.map(a => `<li class="action-item">${a}</li>`).join("") + "</ol>";
  } else {
    actionsDiv.innerHTML = node.type === "domain"
      ? `<p class="detail-meta">${node.task_count || 0} tasks tracked</p>`
      : "";
  }

  const tracesDiv = document.getElementById("detail-traces");
  const traces = node.step_traces || [];
  if (traces.length) {
    tracesDiv.innerHTML = "<h4>Step Traces</h4>" + traces.slice(0, 8).map(t =>
      `<div class="trace-item">
        <span class="trace-sig">${t.action_signature}</span>
        <span class="trace-rate" style="color:${t.success_rate >= 0.8 ? 'var(--green)' : 'var(--red)'}">
          ${(t.success_rate * 100).toFixed(0)}%
        </span>
        <span class="trace-count">${t.attempt_count} runs</span>
      </div>`
    ).join("");
  } else {
    tracesDiv.innerHTML = "";
  }

  panel.classList.add("open");

  const scale = 1.2;
  const t = d3.zoomIdentity
    .translate(W() / 2 - node.x * scale, H() / 2 - node.y * scale)
    .scale(scale);
  svg.transition().duration(500).call(zoom.transform, t);
}

document.getElementById("detail-close").addEventListener("click", () => {
  document.getElementById("detail-panel").classList.remove("open");
  selectedNode = null;
});

// --- Stats ---
function updateStats() {
  const domains = graphData.nodes.filter(n => n.type === "domain");
  const tasks = graphData.nodes.filter(n => n.type === "task");
  const totalRuns = tasks.reduce((s, n) => s + (n.run_count || 0), 0);
  const avgConf = tasks.length
    ? tasks.reduce((s, n) => s + (n.confidence || 0), 0) / tasks.length
    : 0;

  document.getElementById("stat-domains").textContent = domains.length;
  document.getElementById("stat-tasks").textContent = tasks.length;
  document.getElementById("stat-runs").textContent = totalRuns.toLocaleString();
  document.getElementById("stat-confidence").textContent = `${(avgConf * 100).toFixed(0)}%`;
}

// --- Fit View ---
function fitView(duration = 400) {
  if (!graphData.nodes.length) return;
  const xs = graphData.nodes.map(n => n.x || 0);
  const ys = graphData.nodes.map(n => n.y || 0);
  const minX = Math.min(...xs) - 160;
  const maxX = Math.max(...xs) + 160;
  const minY = Math.min(...ys) - 80;
  const maxY = Math.max(...ys) + 80;
  const dx = maxX - minX;
  const dy = maxY - minY;
  const scale = Math.min(W() / dx, H() / dy, 1) * 0.9;
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  const t = d3.zoomIdentity
    .translate(W() / 2 - cx * scale, H() / 2 - cy * scale)
    .scale(scale);
  svg.transition().duration(duration).call(zoom.transform, t);
}

// --- WebSocket ---
let ws;

function connectWS() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${location.host}/ws`);

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "trace_arrived" || data.type === "node_updated" || data.type === "step_recorded") {
      refreshGraph();
    }
  };

  ws.onclose = () => setTimeout(connectWS, 2000);
}

async function refreshGraph() {
  const resp = await fetch("/api/graph");
  const newData = await resp.json();

  // Preserve manually dragged positions
  const posMap = {};
  graphData.nodes.forEach(n => { posMap[n.id] = { x: n.x, y: n.y }; });

  graphData = newData;
  computeLayout(graphData);

  // Restore dragged positions
  graphData.nodes.forEach(n => {
    if (posMap[n.id]) {
      n.x = posMap[n.id].x;
      n.y = posMap[n.id].y;
    }
  });

  renderGraph();
  updateStats();
}

// --- Demo Controls ---
document.getElementById("btn-simulate").addEventListener("click", async () => {
  const btn = document.getElementById("btn-simulate");
  btn.textContent = "Simulating...";
  btn.style.borderColor = "var(--accent)";
  await fetch("/api/simulate", { method: "POST" });
  setTimeout(() => {
    btn.textContent = "Simulate Run";
    btn.style.borderColor = "";
  }, 500);
});

document.getElementById("btn-reset-zoom").addEventListener("click", () => fitView(600));

let autoInterval = null;
document.getElementById("chk-auto").addEventListener("change", (e) => {
  if (e.target.checked) {
    autoInterval = setInterval(() => {
      fetch("/api/simulate", { method: "POST" });
    }, 2000);
  } else {
    clearInterval(autoInterval);
    autoInterval = null;
  }
});

// --- Resize ---
window.addEventListener("resize", () => {
  svg.attr("width", W()).attr("height", H());
});

// --- Landing ---
document.getElementById("landing-cta").addEventListener("click", () => {
  const overlay = document.getElementById("landing-overlay");
  overlay.classList.add("fade-out");
  setTimeout(() => { overlay.style.display = "none"; }, 800);

  initGraph().then(() => {
    connectWS();
  });
});
