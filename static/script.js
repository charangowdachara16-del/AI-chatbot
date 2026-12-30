const messagesEl = document.getElementById("messages");
const input = document.getElementById("input");
const sendButton = document.getElementById("sendButton");
const historyEl = document.getElementById("history");
const welcome = document.getElementById("welcome");
const fileInput = document.getElementById("fileInput");
const ragStatus = document.getElementById("ragStatus");
let conversation = [];

function addMessage(role, content) {
  if (welcome) welcome.remove();
  const row = document.createElement("div");
  row.className = `message ${role}`;
  row.innerHTML = `<div class="message-avatar">${role === "user" ? "U" : "S"}</div><div class="message-content"></div>`;
  row.querySelector(".message-content").textContent = content;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function typingMessage() {
  const row = document.createElement("div");
  row.className = "message assistant";
  row.innerHTML = '<div class="message-avatar">S</div><div class="message-content"><span class="typing"><i></i><i></i><i></i></span></div>';
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function detectImageIntent(prompt) {
  const text = prompt.toLowerCase();
  const imageWord = /\b(photo|photos|photograph|photographs|picture|pictures|image|images|diagram|diagrams|visual|visuals|visualization|visualizations|illustration|illustrations|art|drawing|drawings|sketch|sketches|chart|charts|graph|graphs)\b/.test(text);
  if (!imageWord) return null;
  const generate =
    /^(?:please\s+)?(?:create|generate|draw|paint|design|make)\b/i.test(prompt) ||
    /^(?:please\s+)?(?:can|could|would|will)\s+(?:you\s+)?(?:please\s+)?(?:create|generate|draw|paint|design|make)\b/i.test(prompt) ||
    /\b(?:ai[- ]?)?generated\b/i.test(text) ||
    /\bnew\s+(?:photo|picture|image|illustration|visual|diagram|drawing|art)\b/i.test(text);
  const vagueContextRequest =
    /^(?:please\s+)?(?:give|show|find|search|provide|display)\s+(?:me\s+)?(?:some\s+|a\s+few\s+|more\s+)?(?:photos?|pictures?|images?|visuals?)\s*[?.!]?\s*$/i.test(prompt) ||
    /^(?:please\s+)?(?:more\s+)(?:photos?|pictures?|images?|visuals?)\s*[?.!]?\s*$/i.test(prompt);
  let subject = prompt.trim();
  subject = subject
    .replace(/^(?:please\s+)?(?:can|could|would|will)\s+(?:you\s+)?(?:please\s+)?/i, "")
    .replace(/^(?:i\s+(?:want|need)\s+|i'd\s+like\s+)/i, "")
    .replace(/^(?:please\s+)?(?:show|find|search|give|provide|display|create|generate|draw|paint|design|make)\s+(?:me\s+)?/i, "")
    .replace(/^to\s+/i, "")
    .replace(/^me\s+/i, "")
    .replace(/^(?:a|an|the)\s+(?:new\s+)?/i, "")
    .replace(/^(?:ai[- ]?)?generated\s+/i, "")
    .replace(/^\s*(?:\d+|one|two|three|four|several|multiple)\s+(?:photo|photos|photograph|photographs|picture|pictures|image|images|diagram|diagrams|visual|visuals|visualization|visualizations|illustration|illustrations|art|drawing|drawings|sketch|sketches|chart|charts|graph|graphs)s?\s*(?:of|showing|for)?\s*/i, "")
    .replace(/^(?:real|real-world|existing)?\s*(?:new\s+)?(?:photo|photos|photograph|photographs|picture|pictures|image|images|diagram|diagrams|visual|visuals|visualization|visualizations|illustration|illustrations|art|drawing|drawings|sketch|sketches|chart|charts|graph|graphs)s?\s*(?:of|showing|for)?\s*/i, "")
    .replace(/^visual\s+(?:explanation|example)\s+(?:of|showing|for)?\s*/i, "")
    .replace(/^diagram\s+(?:of|showing|for)?\s*/i, "")
    .replace(/^(?:of|showing|for)\s+/i, "")
    .replace(/[?.!]+$/, "")
    .trim();
  const countMatch = text.match(/\b(\d+|one|two|three|four|several|multiple)\b(?=\s+(?:photo|photos|photograph|photographs|picture|pictures|image|images|visual|visuals|illustration|illustrations|diagram|diagrams|drawing|drawings))/);
  const words = { one: 1, two: 2, three: 3, four: 4 };
  let count = countMatch ? (words[countMatch[1]] || Number(countMatch[1]) || 4) : 1;
  if (/\b(several|multiple)\b/.test(text) || /\b(photos|pictures|images|visuals|illustrations)\b/.test(text)) count = count === 1 ? 4 : count;
  return {
    mode: generate ? "generate" : "search",
    subject: vagueContextRequest ? "" : subject,
    count: Math.max(1, Math.min(4, count)),
  };
}

function addImageMessage(images, mode) {
  if (welcome) welcome.remove();
  const row = document.createElement("div");
  row.className = "message assistant";
  const cards = images.map(image =>
    `<figure class="image-card"><img src="${escapeHtml(image.url)}" alt="${escapeHtml(image.title)}" data-large="${escapeHtml(image.url)}"><figcaption><strong>${escapeHtml(image.title)}</strong><span>${escapeHtml(image.description)}</span><a href="${escapeHtml(image.source_url)}" target="_blank" rel="noopener">${escapeHtml(image.source)}</a></figcaption></figure>`
  ).join("");
  row.innerHTML = `<div class="message-avatar">S</div><div class="message-content image-grid">${cards}</div>`;
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  row.querySelectorAll(".image-card img").forEach(img =>
    img.addEventListener("click", () => openImageModal(img.dataset.large, img.alt))
  );
}

function openImageModal(url, title) {
  const modal = document.getElementById("imageModal");
  document.getElementById("modalImage").src = url;
  document.getElementById("modalImage").alt = title;
  document.getElementById("modalTitle").textContent = title;
  modal.showModal();
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

async function send(text) {
  const prompt = (text || input.value).trim();
  if (!prompt || sendButton.disabled) return;
  input.value = "";
  input.style.height = "auto";
  sendButton.disabled = true;
  addMessage("user", prompt);
  conversation.push({ role: "user", content: prompt });
  if (conversation.length === 1) addHistoryItem(prompt.slice(0, 34));
  const imageIntent = detectImageIntent(prompt);
  if (imageIntent) {
    if (!imageIntent.subject && imageIntent.mode === "generate") {
      addMessage("assistant", imageIntent.mode === "generate"
        ? "What subject or scene should I generate for you?"
        : "What subject should I search for?");
      sendButton.disabled = false;
      input.focus();
      return;
    }
    const typing = typingMessage();
    try {
      const response = await fetch("/api/image", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: imageIntent.subject,
          request: prompt,
          mode: imageIntent.mode,
          count: imageIntent.count,
          history: conversation,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Image request failed");
      typing.remove();
      addImageMessage(data.images, data.mode);
      ragStatus.textContent = data.mode === "generate" ? "AI image generated" : "Photo search completed";
    } catch (error) {
      typing.remove();
      addMessage("assistant", `Image unavailable: ${error.message}`);
      ragStatus.textContent = "Image service unavailable";
    } finally {
      sendButton.disabled = false;
      input.focus();
    }
    return;
  }
  const typing = typingMessage();
  try {
    const response = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: conversation }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Request failed");
    typing.remove();
    addMessage("assistant", data.content);
    conversation.push({ role: "assistant", content: data.content });
    ragStatus.textContent = data.rag ? "RAG used — answer grounded in uploaded documents" : "RAG ready — no relevant document context found";
  } catch (error) {
    typing.remove();
    addMessage("assistant", `Sorry, I couldn't respond. ${error.message}`);
  } finally {
    sendButton.disabled = false;
    input.focus();
  }
}

function addHistoryItem(title) {
  const item = document.createElement("button");
  item.className = "history-item active";
  item.textContent = title;
  historyEl.querySelectorAll(".history-item").forEach(el => el.classList.remove("active"));
  historyEl.prepend(item);
}

function clearConversation() {
  conversation = [];
  messagesEl.innerHTML = "";
  location.reload();
}

async function uploadFile(file) {
  if (!file) return;
  ragStatus.textContent = `Indexing ${file.name}…`;
  try {
    const data = await file.arrayBuffer();
    let binary = "";
    const bytes = new Uint8Array(data);
    for (let i = 0; i < bytes.length; i += 8192)
      binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
    const response = await fetch("/api/upload", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name, data: btoa(binary) }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Upload failed");
    ragStatus.textContent = `Indexed ${file.name} — ${result.chunks} chunks`;
    addMessage("assistant", `Document "${file.name}" is indexed. Ask me anything about it.`);
  } catch (error) {
    ragStatus.textContent = "RAG upload failed";
    addMessage("assistant", `Upload failed: ${error.message}`);
  } finally {
    fileInput.value = "";
  }
}

sendButton.addEventListener("click", () => send());
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(); }
});
input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
});
document.querySelectorAll("[data-prompt]").forEach(button => button.addEventListener("click", () => send(button.dataset.prompt)));
document.getElementById("newChat").addEventListener("click", clearConversation);
document.getElementById("clearButton").addEventListener("click", clearConversation);
document.getElementById("themeButton").addEventListener("click", () => document.body.classList.toggle("dark"));
document.getElementById("menuButton").addEventListener("click", () => document.getElementById("sidebar").classList.toggle("open"));
document.getElementById("attachButton").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => uploadFile(fileInput.files[0]));
