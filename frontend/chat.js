/* rmbr — Chat Modal with Warp Animation */

const STAR_COUNT = 600;
const warpCanvas = document.getElementById("warp-canvas");
const warpCtx = warpCanvas ? warpCanvas.getContext("2d") : null;
let warpStars = [];

function initWarpStars() {
  warpStars = [];
  const w = window.innerWidth;
  const h = window.innerHeight;
  if (warpCanvas) {
    warpCanvas.width = w;
    warpCanvas.height = h;
  }
  for (let i = 0; i < STAR_COUNT; i++) {
    warpStars.push({
      x: Math.random() * w - w / 2,
      y: Math.random() * h - h / 2,
      z: Math.random() * w,
      pz: 0,
    });
  }
}

function drawWarp(speed) {
  if (!warpCtx || !warpCanvas) return;
  const w = warpCanvas.width;
  const h = warpCanvas.height;
  const cx = w / 2;
  const cy = h / 2;

  warpCtx.fillStyle = "rgba(0,0,0,0.15)";
  warpCtx.fillRect(0, 0, w, h);

  for (const s of warpStars) {
    s.pz = s.z;
    s.z -= speed;
    if (s.z <= 0) {
      s.x = Math.random() * w - cx;
      s.y = Math.random() * h - cy;
      s.z = w;
      s.pz = w;
    }

    const sx = (s.x / s.z) * w + cx;
    const sy = (s.y / s.z) * h + cy;
    const px = (s.x / s.pz) * w + cx;
    const py = (s.y / s.pz) * h + cy;

    const brightness = Math.min(1, (1 - s.z / w) * 1.5);
    const r = 180 + Math.round(brightness * 75);
    const g = 185 + Math.round(brightness * 50);
    const b = 200 + Math.round(brightness * 55);

    warpCtx.strokeStyle = `rgba(${r},${g},${b},${brightness * 0.8})`;
    warpCtx.lineWidth = brightness * 2;
    warpCtx.beginPath();
    warpCtx.moveTo(px, py);
    warpCtx.lineTo(sx, sy);
    warpCtx.stroke();
  }
}

function playWarpEntrance(callback) {
  initWarpStars();
  let frame = 0;
  const totalFrames = 45;
  const startSpeed = 20;
  const endSpeed = 80;

  function tick() {
    const t = frame / totalFrames;
    const speed = startSpeed + (endSpeed - startSpeed) * t * t;
    drawWarp(speed);
    frame++;
    if (frame < totalFrames) {
      requestAnimationFrame(tick);
    } else {
      if (callback) callback();
    }
  }
  tick();
}

function fadeOutWarp() {
  if (warpCanvas) {
    warpCanvas.style.transition = "opacity 0.5s";
    warpCanvas.style.opacity = "0";
  }
}

// --- Chat Modal Controls ---

const chatBackdrop = document.getElementById("chat-backdrop");
const chatModal = document.getElementById("chat-modal");
const chatMessages = document.getElementById("chat-messages");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const chatClose = document.getElementById("chat-close");
const askInput = document.getElementById("ask-input");

function openChat(initialQuery) {
  chatBackdrop.classList.remove("hidden");
  chatModal.style.opacity = "0";
  chatModal.style.transform = "scale(0.95)";
  if (warpCanvas) warpCanvas.style.opacity = "1";

  playWarpEntrance(() => {
    fadeOutWarp();
    chatModal.style.transition = "opacity 0.4s, transform 0.4s";
    chatModal.style.opacity = "1";
    chatModal.style.transform = "scale(1)";
    chatInput.focus();
  });

  if (initialQuery && initialQuery.trim()) {
    setTimeout(() => sendMessage(initialQuery.trim()), 800);
  }
}

function closeChat() {
  chatModal.style.opacity = "0";
  chatModal.style.transform = "scale(0.95)";
  setTimeout(() => {
    chatBackdrop.classList.add("hidden");
  }, 300);
}

chatClose.addEventListener("click", closeChat);
chatBackdrop.addEventListener("click", (e) => {
  if (e.target === chatBackdrop || e.target === warpCanvas) closeChat();
});

// --- Messages ---

async function sendMessage(text) {
  if (!text.trim()) return;

  addMessage("user", text);
  chatInput.value = "";

  const loadingEl = addMessage("assistant", "Thinking...");

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, source: "auto" }),
    });

    const data = await resp.json();
    loadingEl.textContent = data.reply || "No response.";
  } catch (err) {
    loadingEl.textContent = "Error connecting to server.";
  }
}

function addMessage(role, text) {
  const div = document.createElement("div");
  div.className = `chat-msg chat-msg-${role}`;
  div.textContent = text;
  chatMessages.appendChild(div);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return div;
}

// --- Event Bindings ---

chatSend.addEventListener("click", () => sendMessage(chatInput.value));

chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendMessage(chatInput.value);
});

askInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    const query = askInput.value;
    askInput.value = "";
    openChat(query);
  }
});

// Remove the duplicate focus handler from app.js by overriding
askInput.addEventListener("focus", (e) => {
  // Don't auto-open on focus, only on Enter
});
