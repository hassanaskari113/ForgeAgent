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
        const linkMatch = token.match(
          /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/,
        );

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

async function post(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!r.ok) {
    throw new Error("Server error " + r.status);
  }

  return r.json();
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
