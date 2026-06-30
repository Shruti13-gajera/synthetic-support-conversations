(() => {
  "use strict";

  const { conversations } = window.PREVIEW_DATA;
  const byId = (id) => document.getElementById(id);
  const messages = byId("messages");
  const jsonView = byId("json-view");
  const topics = [...new Set(conversations.map((chat) => chat.topic))];
  const moods = [...new Set(conversations.map((chat) => chat.mood))];
  let selected = conversations[0];
  let mode = "chat";
  let replayTimer = null;
  let copyTimer = null;
  let copyAttempt = 0;

  function title(text) {
    return text.replace(/\b\w/g, (letter) => letter.toUpperCase());
  }

  function span(className, text = "") {
    const element = document.createElement("span");
    element.className = className;
    element.textContent = text;
    return element;
  }

  function makeChoices(container, values, key) {
    values.forEach((value, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = key + "-btn";
      button.value = value;
      if (key === "topic") {
        button.dataset.topic = value;
        const number = span("topic-number", String(index + 1).padStart(2, "0"));
        const arrow = span("topic-arrow", "→");
        number.setAttribute("aria-hidden", "true");
        arrow.setAttribute("aria-hidden", "true");
        button.append(number, span("topic-name", title(value)), arrow);
      } else {
        button.textContent = title(value);
      }
      button.addEventListener("click", () => {
        const topic = key === "topic" ? value : selected.topic;
        const mood = key === "mood" ? value : selected.mood;
        selected = conversations.find((chat) => chat.topic === topic && chat.mood === mood);
        render();
      });
      container.append(button);
    });
  }

  function addMessage(message) {
    const row = document.createElement("li");
    row.className = "message " + message.role;
    const header = document.createElement("div");
    header.className = "message-header";
    const speaker = message.role === "customer" ? "Customer" : "Support agent";
    header.append(span("speaker-dot"), span("speaker-name", speaker));
    const bubble = document.createElement("p");
    bubble.className = "bubble";
    bubble.textContent = message.content;
    row.append(header, bubble);
    messages.append(row);
  }

  function updateStatus() {
    const shown = messages.childElementCount;
    const reasons = { resolved: "Resolved", max_turns: "Turn limit", farewell: "Farewell" };
    byId("status").textContent = replayTimer === null ? reasons[selected.stop_reason] : "Replaying";
    byId("replay-label").textContent = replayTimer === null ? "Replay" : "Show all";
    byId("turns").textContent = shown + (shown === 1 ? " message" : " messages");
  }

  function render() {
    clearInterval(replayTimer);
    replayTimer = null;
    clearTimeout(copyTimer);
    copyAttempt++;
    byId("copy-label").textContent = "Copy";
    byId("chat-title").textContent = title(selected.topic);
    byId("meta").textContent = title(selected.mood) + " customer";
    for (const button of byId("topics").children) {
      button.setAttribute("aria-pressed", button.value === selected.topic);
    }
    for (const button of byId("moods").children) {
      button.setAttribute("aria-pressed", button.value === selected.mood);
    }
    byId("mode-chat").setAttribute("aria-pressed", mode === "chat");
    byId("mode-json").setAttribute("aria-pressed", mode === "json");
    messages.hidden = mode !== "chat";
    jsonView.hidden = mode !== "json";
    jsonView.textContent = JSON.stringify(selected, null, 2);
    messages.replaceChildren();
    selected.messages.forEach(addMessage);
    messages.parentElement.scrollTop = 0;
    updateStatus();
  }

  function replay() {
    const showAll = replayTimer !== null || matchMedia("(prefers-reduced-motion: reduce)").matches;
    mode = "chat";
    render();
    if (showAll || selected.messages.length < 2) return;
    messages.replaceChildren();
    addMessage(selected.messages[0]);
    replayTimer = setInterval(() => {
      addMessage(selected.messages[messages.childElementCount]);
      const viewport = messages.parentElement;
      viewport.scrollTop = viewport.scrollHeight;
      if (messages.childElementCount === selected.messages.length) {
        clearInterval(replayTimer);
        replayTimer = null;
      }
      updateStatus();
    }, 650);
    updateStatus();
  }

  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {
        // Some browsers allow the selection-based copy only.
      }
    }
    const field = document.createElement("textarea");
    field.value = text;
    field.readOnly = true;
    field.style.cssText = "position:fixed;left:-9999px;top:0";
    document.body.append(field);
    const previousFocus = document.activeElement;
    field.select();
    try {
      return document.execCommand("copy");
    } catch {
      return false;
    } finally {
      field.remove();
      previousFocus?.focus({ preventScroll: true });
    }
  }

  byId("copy").addEventListener("click", async () => {
    const attempt = ++copyAttempt;
    clearTimeout(copyTimer);
    const transcript = selected.messages.map(({ role, content }) =>
      (role === "customer" ? "Customer" : "Support agent") + ": " + content
    ).join("\n\n");
    const copied = await copyText(mode === "json" ? jsonView.textContent : transcript);
    if (attempt !== copyAttempt) return;
    byId("copy-label").textContent = copied ? "Copied" : "Copy failed";
    copyTimer = setTimeout(() => { byId("copy-label").textContent = "Copy"; }, 2200);
  });
  for (const view of ["chat", "json"]) {
    byId("mode-" + view).addEventListener("click", () => {
      mode = view;
      render();
    });
  }
  byId("replay").addEventListener("click", replay);
  byId("count").textContent = conversations.length + " conversations";
  makeChoices(byId("topics"), topics, "topic");
  makeChoices(byId("moods"), moods, "mood");
  render();
})();
