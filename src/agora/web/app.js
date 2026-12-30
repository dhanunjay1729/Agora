const select = selector => document.querySelector(selector);
const error = select("#error");

async function api(route, body) {
  const response = await fetch("/api/" + route, body && {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  if (!response.ok) {
    const detail = (await response.json()).detail;
    throw new Error(typeof detail === "string" ? detail : "Check your question and try again.");
  }
  return response.json();
}

let chatMode = "standard";

async function init() {
  const {people, live, mode} = await api("people");
  chatMode = mode || "standard";
  gallery(people, live);
  select("#mode").textContent = live ? `Live · paid AI simulation · ${chatMode}` : "Offline · passage preview";
}

init().catch(() => { error.textContent = "Couldn’t load the collection. Refresh to try again."; });

function element(tag, text) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
}

function gallery(people, live) {
  const nav = select("nav");
  for (const domain of new Set(["All", ...people.map(person => person.domain)])) {
    const filter = element("button", domain);
    filter.onclick = () => {
      for (const item of nav.children) item.setAttribute("aria-pressed", item === filter);
      for (const card of select("#people").children) {
        card.hidden = domain !== "All" && domain !== card.dataset.domain;
      }
    };
    nav.append(filter);
  }
  people.forEach((person, index) => {
    const card = element("button");
    card.dataset.domain = person.domain;
    const portrait = element("span");
    portrait.className = "portrait";
    portrait.style.setProperty("--position", index * 25 + "%");
    card.append(portrait, element("strong", person.name), element("small", person.domain));
    card.onclick = () => openChat(person, live);
    select("#people").append(card);
  });
  nav.firstChild.click();
}

async function openChat(person, live, fresh = false) {
  const chat = select("#chat");
  const key = "agora." + person.id + (chatMode === "standard" ? "" : "." + chatMode);
  error.textContent = "";
  select("#gallery").hidden = true;
  chat.hidden = false;
  const back = element("button", "← Everyone");
  back.onclick = () => {
    chat.hidden = true;
    select("#gallery").hidden = false;
    error.textContent = "";
  };
  const reset = element("button", "New conversation");
  reset.onclick = () => openChat(person, live, true);
  const bar = element("div");
  bar.className = "bar";
  back.disabled = reset.disabled = true;
  bar.append(back, reset);
  const feed = element("div");
  feed.setAttribute("role", "log");
  const form = element("form");
  const input = element("textarea");
  input.required = true;
  input.maxLength = 2000;
  input.placeholder = "Ask a question…";
  input.setAttribute("aria-label", "Your question");
  const send = element("button", live ? "Ask" : "Find passages");
  const status = element("p", "Opening conversation…");
  status.setAttribute("role", "status");
  form.append(input, send);
  chat.replaceChildren(bar, element("h2", person.name), element("p", live ?
    "Paid AI simulation. Questions, recent context and passages go to GPT-6 Luna via Vercel. Conversations are saved locally." :
    "Free passage search. Matches may be unrelated. No AI answer is generated."), feed, status);
  if (chatMode !== "standard") {
    const note = chatMode === "voice"
      ? "First-person advice is simulated interpretation, never a direct quotation."
      : "Reasoning guidance draws on verified passages.";
    chat.insertBefore(element("p", note + " Standard replies apply when no profile matches."), feed);
  }
  let session, previous = "";
  function render(question, turn) {
    const article = element("article");
    article.append(element("b", question));
    if (turn.status === "preview") {
      const results = element("details");
      results.append(element("summary", `View unreviewed search results (${turn.sources.length})`));
      article.append(turn.sources.length ? results : element("p", "No passages found."));
      turn.sources.forEach((source, index) => {
        const paragraph = element("p", source.text.slice(0, 210) +
          (source.text.length > 210 ? "…" : ""));
        paragraph.append(reference(index, async () => source));
        results.append(paragraph);
      });
    } else if (turn.status === "clarify") {
      article.append(element("p", turn.message));
    } else {
      if (turn.status === "partial") article.append(element("small", "Partial answer"));
      if (!turn.claims.length) article.append(element("p", turn.status === "withheld" ?
        `I couldn’t verify an answer against the sources for ${person.name}.` :
        `I couldn’t find enough in the sources for ${person.name} to answer that question.`));
      let index = 0;
      for (const claim of turn.claims) {
        const paragraph = element("p", claim.text);
        for (const citation of claim.citations) {
          const current = index++;
          paragraph.append(reference(current, async () => {
            const sources = await api("sources", {session, number: turn.number});
            return sources[current];
          }, citation.attribution === "transcript"));
        }
        article.append(paragraph);
      }
    }
    feed.append(article);
  }
  try {
    session = live && !fresh && localStorage.getItem(key);
    if (!session) {
      ({session} = await api("start", {person: person.id}));
      if (live) localStorage.setItem(key, session);
    }
    const history = await api("history", {session});
    if (history.person !== person.id) throw new Error("Start a new conversation.");
    history.turns.forEach(turn => render(turn.user_message, turn));
    status.textContent = "";
    chat.append(form);
    input.focus();
  } catch {
    status.textContent = "Couldn’t open this session. Try New conversation.";
    return;
  } finally {
    back.disabled = reset.disabled = false;
  }
  form.onsubmit = async event => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message || send.disabled) return;
    send.disabled = input.disabled = reset.disabled = back.disabled = true;
    status.textContent = live ? "Searching and reviewing…" : "Searching…";
    const slow = setTimeout(() => {
      status.textContent = "Still working. You don’t need to resend your question.";
    }, 8000);
    try {
      const turn = await api("ask", {session, message, previous});
      render(message, turn);
      previous = message;
      input.value = "";
      status.textContent = "";
    } catch (err) {
      status.textContent = err.message;
    } finally {
      clearTimeout(slow);
      send.disabled = input.disabled = reset.disabled = back.disabled = false;
      input.focus();
      form.scrollIntoView({block: "nearest"});
    }
  };
}

function reference(index, load, transcript = false) {
  const button = element("button", transcript ? "Earlier reply" : "[" + (index + 1) + "]");
  button.className = "reference";
  button.onclick = async () => {
    const panel = element("dialog");
    panel.setAttribute("aria-label", "Source details");
    const close = element("button", "Close");
    close.onclick = () => panel.close();
    panel.onclose = () => panel.remove();
    const content = element("div", "Loading passage…");
    panel.append(close, content);
    document.body.append(panel);
    panel.showModal();
    try {
      const source = await load();
      const prior = source.attribution === "transcript";
      content.replaceChildren(
        element("h2", prior ? "Earlier AI reply" : source.title || source.source_id),
        element("small", prior ? "Conversation history only" : source.speaker || source.author),
        element("blockquote", source.text)
      );
      const url = source.original_url || source.url;
      if (!prior && /^https?:\/\//i.test(url)) {
        const link = element("a", "Open original source");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        content.append(link);
      }
    } catch {
      content.textContent = "The original passage couldn’t be verified.";
    }
  };
  return button;
}
