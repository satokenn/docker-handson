// 画面の描画と，自身のSNSのAPIへのリクエストだけを行う．
// 投稿内容は必ず textContent で挿入し，HTMLとして実行しない．

const MAX_LENGTH = 500;

const elements = {
  form: document.getElementById("post-form"),
  content: document.getElementById("content"),
  counter: document.getElementById("counter"),
  postButton: document.getElementById("post-button"),
  formMessage: document.getElementById("form-message"),
  refreshButton: document.getElementById("refresh-button"),
  timelineMessage: document.getElementById("timeline-message"),
  posts: document.getElementById("posts"),
  peerStatus: document.getElementById("peer-status"),
  dbError: document.getElementById("db-error"),
};

elements.content.addEventListener("input", () => {
  elements.counter.textContent = `${elements.content.value.length} / ${MAX_LENGTH}`;
});

elements.form.addEventListener("submit", (event) => {
  event.preventDefault();
  submitPost();
});

elements.refreshButton.addEventListener("click", () => {
  loadTimeline();
});

async function submitPost() {
  const content = elements.content.value;
  if (!content.trim()) {
    showMessage(elements.formMessage, "投稿内容を入力してください．", true);
    return;
  }
  elements.postButton.disabled = true;
  try {
    const response = await fetch("/api/posts", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ content }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      showMessage(elements.formMessage, `投稿できませんでした: ${errorText(data, response)}`, true);
      return;
    }
    elements.content.value = "";
    elements.counter.textContent = `0 / ${MAX_LENGTH}`;
    showMessage(elements.formMessage, "投稿しました．", false);
    await loadTimeline();
  } catch (error) {
    showMessage(elements.formMessage, `サーバに接続できません: ${error.message}`, true);
  } finally {
    elements.postButton.disabled = false;
  }
}

async function loadTimeline() {
  elements.refreshButton.disabled = true;
  showMessage(elements.timelineMessage, "読み込み中…", false);
  try {
    const response = await fetch("/api/timeline", { headers: { Accept: "application/json" } });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      showMessage(elements.timelineMessage, `タイムラインを取得できません: ${errorText(data, response)}`, true);
      return;
    }
    renderPosts(data.posts || []);
    renderPeers(data.peers || []);
    renderDbError(data.db_error);
  } catch (error) {
    showMessage(elements.timelineMessage, `サーバに接続できません: ${error.message}`, true);
  } finally {
    elements.refreshButton.disabled = false;
  }
}

function renderPosts(posts) {
  elements.posts.replaceChildren();
  if (posts.length === 0) {
    showMessage(elements.timelineMessage, "まだ投稿がありません．", false);
    return;
  }
  hideMessage(elements.timelineMessage);

  for (const post of posts) {
    const item = document.createElement("li");
    item.className = "post";

    const head = document.createElement("div");
    head.className = "post-head";

    const author = document.createElement("span");
    author.className = "author";
    author.textContent = post.author;

    const source = document.createElement("span");
    source.className = "source";
    source.textContent = post.source_url
      ? `投稿元: ${post.source}`
      : `投稿元: ${post.source}（このSNS）`;

    const time = document.createElement("time");
    time.className = "time";
    time.dateTime = post.created_at;
    time.textContent = formatTime(post.created_at);

    const body = document.createElement("p");
    body.className = "post-body";
    body.textContent = post.content;

    head.append(author, source, time);
    item.append(head, body);
    elements.posts.append(item);
  }
}

function renderPeers(peers) {
  elements.peerStatus.replaceChildren();
  if (peers.length === 0) {
    const item = document.createElement("li");
    item.className = "peer";
    item.textContent = "通信先は設定されていません（PEER_URLS が空です）．";
    elements.peerStatus.append(item);
    return;
  }
  for (const peer of peers) {
    const item = document.createElement("li");
    item.className = "peer";

    const url = document.createElement("span");
    url.className = "peer-url";
    url.textContent = peer.url;

    const state = document.createElement("span");
    state.className = peer.ok ? "peer-state ok" : "peer-state ng";
    state.textContent = peer.ok ? `接続OK（${peer.post_count}件）` : `接続エラー: ${peer.error}`;

    item.append(url, state);
    elements.peerStatus.append(item);
  }
}

function renderDbError(message) {
  if (!message) {
    elements.dbError.hidden = true;
    elements.dbError.textContent = "";
    return;
  }
  elements.dbError.textContent = `データベースに接続できません: ${message}`;
  elements.dbError.hidden = false;
}

function formatTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString("ja-JP", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function showMessage(element, text, isError) {
  element.textContent = text;
  element.hidden = false;
  element.classList.toggle("error", Boolean(isError));
}

function hideMessage(element) {
  element.textContent = "";
  element.hidden = true;
  element.classList.remove("error");
}

function errorText(data, response) {
  if (data && typeof data.error === "string") {
    return data.error;
  }
  return `HTTP ${response.status}`;
}

loadTimeline();
