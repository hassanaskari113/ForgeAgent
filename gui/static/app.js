const chat = document.getElementById("chat");
const form = document.getElementById("form");
const input = document.getElementById("q");
const send = document.getElementById("send");

let threadId = null; // one conversation = one thread

function renderMarkdown(container, markdown) {
  const lines = String(markdown ?? "")
    .replace(/\r\n?/g, "\n")
    .split("\n");

  function inline(parent, text) {
    const pattern =
      /(`[^`\n]+`|\*\*[^*\n]+\*\*|__[^_\n]+__|\*[^*\n]+\*|_[^_\n]+_|~~[^~\n]+~~|\[[^\]\n]+\]\(https?:\/\/[^)\s]+\))/g;

    let last = 0;

    for (const match of text.matchAll(pattern)) {
      parent.appendChild(
        document.createTextNode(text.slice(last, match.index)),
      );

      const token = match[0];
      let element = null;

      if (token.startsWith("`")) {
        element = document.createElement("code");
        element.textContent = token.slice(1, -1);
      } else if (token.startsWith("**") || token.startsWith("__")) {
        element = document.createElement("strong");
        element.textContent = token.slice(2, -2);
      } else if (token.startsWith("~~")) {
        element = document.createElement("del");
        element.textContent = token.slice(2, -2);
      } else if (token.startsWith("*") || token.startsWith("_")) {
        element = document.createElement("em");
        element.textContent = token.slice(1, -1);
      } else {
        const linkMatch = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);

        if (linkMatch) {
          try {
            const url = new URL(linkMatch[2]);

            if (url.protocol === "http:" || url.protocol === "https:") {
              element = document.createElement("a");
              element.textContent = linkMatch[1];
              element.href = url.href;
              element.target = "_blank";
              element.rel = "noopener noreferrer";
            }
          } catch {
            // Invalid links remain ordinary text.
          }
        }
      }

      parent.appendChild(element || document.createTextNode(token));
      last = match.index + token.length;
    }

    parent.appendChild(document.createTextNode(text.slice(last)));
  }

  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code blocks
    const fence = line.match(/^\s*(```+|~~~+)/);

    if (fence) {
      const closing = fence[1][0];
      const code = [];

      i++;

      while (
        i < lines.length &&
        !new RegExp("^\\s*" + closing + "{3,}\\s*$").test(lines[i])
      ) {
        code.push(lines[i]);
        i++;
      }

      if (i < lines.length) i++;

      const pre = document.createElement("pre");
      const codeElement = document.createElement("code");

      codeElement.textContent = code.join("\n");
      pre.appendChild(codeElement);
      container.appendChild(pre);
      continue;
    }

    // Headings
    const heading = line.match(/^(#{1,6})\s+(.+)$/);

    if (heading) {
      const el = document.createElement("h" + heading[1].length);
      inline(el, heading[2]);
      container.appendChild(el);
      i++;
      continue;
    }

    // Horizontal divider
    if (/^\s*(---+|\*\*\*+|___+)\s*$/.test(line)) {
      container.appendChild(document.createElement("hr"));
      i++;
      continue;
    }

    // Blockquotes
    if (/^\s*>\s?/.test(line)) {
      const quote = document.createElement("blockquote");

      while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
        const p = document.createElement("p");
        inline(p, lines[i].replace(/^\s*>\s?/, ""));
        quote.appendChild(p);
        i++;
      }

      container.appendChild(quote);
      continue;
    }

    // Ordered and unordered lists
    const listMatch = line.match(/^\s*(?:([-+*])|(\d+)\.)\s+(.+)$/);

    if (listMatch) {
      const ordered = Boolean(listMatch[2]);
      const list = document.createElement(ordered ? "ol" : "ul");

      while (i < lines.length) {
        const item = lines[i].match(/^\s*(?:([-+*])|(\d+)\.)\s+(.+)$/);

        if (!item || Boolean(item[2]) !== ordered) break;

        const li = document.createElement("li");
        inline(li, item[3]);
        list.appendChild(li);
        i++;
      }

      container.appendChild(list);
      continue;
    }

    // Normal paragraphs
    const paragraph = document.createElement("p");
    inline(paragraph, line);

    i++;

    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^\s*(#{1,6}\s|```|~~~|>|([-+*]|\d+\.)\s|---+$|\*\*\*+$|___+$)/.test(
        lines[i],
      )
    ) {
      paragraph.appendChild(document.createTextNode(" "));
      inline(paragraph, lines[i]);
      i++;
    }

    container.appendChild(paragraph);
  }
}

function add(text, cls) {
  const d = document.createElement("div");
  d.className = "msg " + cls;
  if (cls === "bot" && !d.classList.contains("thinking")) {
    renderMarkdown(d, text);
  } else {
    d.textContent = text;
  }

  chat.appendChild(d);
  chat.scrollTop = chat.scrollHeight;

  return d;
}

// Calls the streaming route (/ask/stream or /resume/stream).
// Returns the final event, so show() works the same as before.
async function post(url, body) {
  const r = await fetch(url + "/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!r.ok) {
    throw new Error("Server error " + r.status);
  }

  const wait = [...chat.querySelectorAll(".thinking")].pop();
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let live = null; // temporary bubble that fills up token by token

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n"); // a blank line ends each event
      buffer = parts.pop(); // keep the unfinished part for later

      for (const part of parts) {
        if (!part.startsWith("data: ")) continue;
        const event = JSON.parse(part.slice(6));

        if (event.type === "token") {
          if (!live) {
            live = add("", "bot");
            if (wait) wait.hidden = true;
          }
          live.appendChild(document.createTextNode(event.text));
          chat.scrollTop = chat.scrollHeight;
        } else if (event.type === "step") {
          live?.remove();
          live = null;
          if (wait) {
            wait.hidden = false;
            wait.textContent = event.label;
          }
        } else if (event.type === "error") {
          throw new Error(event.message);
        } else {
          return event; // "answer" or "approval"
        }
      }
    }
    throw new Error("Stream ended early");
  } finally {
    live?.remove(); // show() then adds the formatted answer
  }
}

let locked = false; // true while a card waits for an answer

function setLocked(v) {
  locked = v;
  send.disabled = v;
  input.disabled = v;

  if (!v) {
    input.focus();
  }
}

function show(result) {
  threadId = result.thread_id;

  if (result.type === "answer") {
    setLocked(false);
    add(result.text, "bot");
  } else {
    setLocked(true);
    showCard(result);
  }
}

function showCard(result) {
  const box = document.createElement("div");
  box.className = "msg bot card";

  const title = document.createElement("div");
  title.className = "card-title";

  title.textContent =
    result.kind === "approve_spec"
      ? "Approve building this new tool?"
      : "Approve saving this generated code?";

  const pre = document.createElement("pre");
  pre.textContent = result.card;

  const actions = document.createElement("div");
  actions.className = "actions";

  const yes = document.createElement("button");
  yes.type = "button";
  yes.textContent = "Approve";

  const no = document.createElement("button");
  no.type = "button";
  no.textContent = "Decline";
  no.className = "ghost";

  actions.append(yes, no);

  let note = null;

  if (result.kind === "approve_code") {
    // Note box only on approval 2

    note = document.createElement("input");
    note.type = "text";
    note.className = "note";
    note.placeholder = "Or type a change request...";

    const noteBtn = document.createElement("button");
    noteBtn.type = "button";
    noteBtn.textContent = "Send note";
    noteBtn.className = "note-btn";

    noteBtn.disabled = true; // empty text would count as "decline"

    note.oninput = () => {
      noteBtn.disabled = !note.value.trim();
    };

    noteBtn.onclick = () => {
      answer(note.value.trim(), "Note sent");
    };

    actions.append(note, noteBtn);
  }

  async function answer(a, label) {
    // Clear previous action buttons without using innerHTML
    actions.replaceChildren();

    const verdict = document.createElement("span");
    verdict.className = "verdict";
    verdict.textContent = label;

    actions.appendChild(verdict);

    const wait = add("working...", "bot thinking");

    try {
      show(
        await post("/resume", {
          thread_id: result.thread_id,
          answer: a,
        }),
      );
    } catch (err) {
      add("Error: " + err.message, "bot");
      setLocked(false);
    } finally {
      wait.remove();
    }
  }

  yes.onclick = () => answer("y", "Approved");
  no.onclick = () => answer("n", "Declined");

  box.append(title, pre, actions);

  chat.appendChild(box);
  chat.scrollTop = chat.scrollHeight;
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();

  const q = input.value.trim();

  if (!q) return;

  input.value = "";

  add(q, "user");

  const wait = add("thinking...", "bot thinking");

  send.disabled = true;

  try {
    show(
      await post("/ask", {
        question: q,
        thread_id: threadId,
      }),
    );
  } catch (err) {
    add("Error: " + err.message, "bot");
  } finally {
    wait.remove();

    if (!locked) {
      setLocked(false);
    }
  }
});

// ===== Chat history sidebar (uses the functions and threadId above) =====
(() => {
  const sidebar = document.getElementById("sidebar");
  const list = document.getElementById("conv-list");
  const errorLine = document.getElementById("side-error");
  const menu = document.getElementById("menu");

  let busy = false; // true while /ask or /resume is running
  let loadId = 0; // lets us ignore a slow, outdated history load

  // ---- Wrap post() and show() without editing them ----
  const basePost = post;
  post = async (url, body) => {
    busy = true;
    try {
      return await basePost(url, body);
    } finally {
      busy = false;
    }
  };

  const baseShow = show;
  show = (result) => {
    baseShow(result);
    // Answer OR approval: the server already created/updated the chat,
    // so refresh the list in both cases (loadConversations also highlights).
    loadConversations();
  };

  // ---- Helpers ----
  // GET, PATCH and DELETE (post() only does POST)
  async function api(method, url, body) {
    const options = { method };
    if (body) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    const r = await fetch(url, options);
    if (!r.ok) throw new Error("Server error " + r.status);
    return r.json();
  }

  const urlFor = (id) => "/conversations/" + encodeURIComponent(id);

  // Builds an SVG icon from one path, using DOM calls only (no innerHTML)
  function icon(d) {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    const attrs = {
      viewBox: "0 0 24 24",
      width: "17",
      height: "17",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.8",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
    };
    for (const [k, v] of Object.entries(attrs)) svg.setAttribute(k, v);
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d);
    svg.appendChild(path);
    return svg;
  }

  const PENCIL = "M12 20h9 M16.5 3.5a2.12 2.12 0 0 1 3 3L8 18l-4 1 1-4Z";
  const TRASH = "M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v5 M14 11v5";

  function button(text, label, onClick, className = "") {
    const b = document.createElement("button");
    b.type = "button";
    if (text === "✎") b.appendChild(icon(PENCIL));
    else if (text === "🗑") b.appendChild(icon(TRASH));
    else b.textContent = text;
    b.title = label;
    b.setAttribute("aria-label", label);
    b.className = className;
    b.onclick = onClick;
    return b;
  }

  function setMenu(open) {
    sidebar.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", String(open));
  }

  function highlight() {
    for (const row of list.children) {
      row.classList.toggle("active", row.dataset.id === String(threadId));
    }
  }

  // Switching chats mid-request would put the reply in the wrong chat
  function isBusy() {
    errorLine.textContent = busy ? "Please wait for the reply first." : "";
    return busy;
  }

  // ---- List ----
  async function loadConversations() {
    try {
      const items = await api("GET", "/conversations");
      // Don't wipe a row the user is renaming or deleting
      if (list.querySelector("input, .confirm")) return;
      list.replaceChildren(...items.map(makeRow));
      highlight();
      errorLine.textContent = "";
    } catch (err) {
      errorLine.textContent = "Could not load chats: " + err.message;
    }
  }

  function makeRow(conv) {
    const row = document.createElement("li");
    row.className = "conv";
    row.dataset.id = conv.id;
    if (conv.id === threadId) row.classList.add("active");

    const name = conv.title || "Untitled";
    const title = button(name, name, () => openChat(conv.id), "title");

    row.append(
      title,
      button("✎", "Rename chat", () => rename(conv, title)),
      button("🗑", "Delete chat", () => askDelete(conv, row)),
    );
    return row;
  }

  // ---- New / open ----
  function newChat() {
    if (isBusy()) return;
    loadId++;
    threadId = null;
    chat.replaceChildren();
    setLocked(false);
    highlight();
    setMenu(false);
  }

  async function openChat(id) {
    if (isBusy()) return;
    setMenu(false);
    // Already open: reloading would remove a pending approval card
    if (id === threadId && chat.childElementCount) return;

    const myLoad = ++loadId;
    threadId = id;
    chat.replaceChildren();
    highlight();
    setLocked(true); // no typing while history loads

    try {
      const messages = await api("GET", urlFor(id) + "/messages");
      if (myLoad !== loadId) return; // user clicked something else
      for (const m of messages) {
        add(m.content, m.role === "user" ? "user" : "bot"); // add() renders markdown
      }
      chat.scrollTop = chat.scrollHeight;
    } catch (err) {
      if (myLoad !== loadId) return;
      add("Error: " + err.message, "bot");
    }
    setLocked(false);
  }

  // ---- Rename ----
  function rename(conv, title) {
    const field = document.createElement("input");
    field.value = conv.title || "";
    field.setAttribute("aria-label", "Chat title");

    let done = false; // Enter/Escape also trigger blur, so run only once

    async function finish(save) {
      if (done) return;
      done = true;
      const value = field.value.trim();
      field.replaceWith(title);
      if (!save || !value || value === conv.title) return;

      try {
        await api("PATCH", urlFor(conv.id), { title: value });
        await loadConversations();
      } catch (err) {
        errorLine.textContent = "Rename failed: " + err.message;
      }
    }

    field.onkeydown = (e) => {
      if (e.key === "Enter") finish(true);
      if (e.key === "Escape") finish(false);
    };
    field.onblur = () => finish(true);

    title.replaceWith(field);
    field.focus();
    field.select();
  }

  // ---- Delete ----
  function askDelete(conv, row) {
    const question = document.createElement("span");
    question.className = "confirm";
    question.textContent = "Delete?";

    const restore = () => row.replaceWith(makeRow(conv));

    const yes = button("Yes", "Confirm delete", async () => {
      if (isBusy()) return;
      yes.disabled = true;
      try {
        await api("DELETE", urlFor(conv.id));
        row.remove();
        if (conv.id === threadId) newChat();
        await loadConversations();
      } catch (err) {
        restore();
        errorLine.textContent = "Delete failed: " + err.message;
      }
    });

    row.replaceChildren(question, yes, button("No", "Cancel delete", restore));
  }

  document.getElementById("new-chat").onclick = newChat;
  menu.onclick = () => setMenu(!sidebar.classList.contains("open"));

  loadConversations();
})();
