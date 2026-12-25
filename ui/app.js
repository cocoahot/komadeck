const state = {
  items: [],
  filtered: [],
  selectedIndex: -1,
  config: {},
  contextItemId: null,
  toastTimer: null,
  organizeMode: false,
  activeCategory: "__all__",
};

const searchInput = document.getElementById("searchInput");
const clearSearchBtn = document.getElementById("clearSearchBtn");
const categoryBar = document.getElementById("categoryBar");
const categorySuggestions = document.getElementById("categorySuggestions");
const organizeBtn = document.getElementById("organizeBtn");
const organizeBanner = document.getElementById("organizeBanner");
const organizeDoneBtn = document.getElementById("organizeDoneBtn");
const grid = document.getElementById("grid");
const emptyState = document.getElementById("emptyState");
const emptyText = document.getElementById("emptyText");
const contextMenu = document.getElementById("contextMenu");
const dropOverlay = document.getElementById("dropOverlay");
const toastEl = document.getElementById("toast");

const itemModal = document.getElementById("itemModal");
const itemModalTitle = document.getElementById("itemModalTitle");
const itemForm = document.getElementById("itemForm");
const editItemId = document.getElementById("editItemId");
const itemKind = document.getElementById("itemKind");
const itemName = document.getElementById("itemName");
const itemCategory = document.getElementById("itemCategory");
const itemTarget = document.getElementById("itemTarget");
const itemArgs = document.getElementById("itemArgs");
const itemCwd = document.getElementById("itemCwd");
const browseBtn = document.getElementById("browseBtn");
const argsField = document.getElementById("argsField");
const cwdField = document.getElementById("cwdField");

const settingsModal = document.getElementById("settingsModal");
const cfgCloseOnLaunch = document.getElementById("cfgCloseOnLaunch");
const cfgCloseOnBlur = document.getElementById("cfgCloseOnBlur");
const cfgHotkeyLabel = document.getElementById("cfgHotkeyLabel");
const hiddenSection = document.getElementById("hiddenSection");
const hiddenList = document.getElementById("hiddenList");

function api() {
  return window.pywebview && window.pywebview.api;
}

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 1900);
}

function fallbackIconSvg(kind) {
  if (kind === "url") {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M3 12h18"></path><path d="M12 3a15 15 0 0 1 0 18"></path><path d="M12 3a15 15 0 0 0 0 18"></path></svg>`;
  }
  if (kind === "folder") {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path></svg>`;
  }
  if (kind === "command") {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polyline points="5 8 10 12 5 16"></polyline><line x1="12" y1="16" x2="19" y2="16"></line></svg>`;
  }
  if (kind === "file") {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"></path><polyline points="14 3 14 8 19 8"></polyline></svg>`;
  }
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="4"></rect><circle cx="12" cy="12" r="2.5"></circle></svg>`;
}

function getColumnCount() {
  const styles = window.getComputedStyle(grid);
  const cols = styles.getPropertyValue("grid-template-columns");
  if (!cols || cols === "none") return 5;
  return Math.max(1, cols.trim().split(/\s+/).length);
}

function getCategories() {
  const counts = new Map();
  for (const item of state.items) {
    if (!state.organizeMode && item.hidden) continue;
    const cat = (item.category || "").trim();
    if (!cat) continue;
    counts.set(cat, (counts.get(cat) || 0) + 1);
  }
  return Array.from(counts.keys()).sort((a, b) => a.localeCompare(b, "ja"));
}

function renderCategoryBar() {
  const cats = getCategories();
  if (state.activeCategory !== "__all__" && !cats.includes(state.activeCategory)) {
    state.activeCategory = "__all__";
  }

  // Update datalist with existing categories + defaults
  const defaults = ["仕事", "開発", "ゲーム", "ツール", "Web", "メディア", "フォルダ", "その他"];
  const allCats = Array.from(new Set([...cats, ...defaults]));
  categorySuggestions.innerHTML = allCats
    .map((c) => `<option value="${c.replace(/"/g, "&quot;")}"></option>`)
    .join("");

  if (cats.length === 0) {
    categoryBar.classList.add("hidden");
    categoryBar.innerHTML = "";
    return;
  }

  categoryBar.classList.remove("hidden");
  categoryBar.innerHTML = "";

  const makeChip = (label, value) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "cat-chip" + (state.activeCategory === value ? " active" : "");
    btn.textContent = label;
    btn.addEventListener("click", () => {
      state.activeCategory = value;
      renderCategoryBar();
      applyFilter();
    });
    return btn;
  };

  categoryBar.appendChild(makeChip("すべて", "__all__"));
  cats.forEach((cat) => categoryBar.appendChild(makeChip(cat, cat)));
}

function applyFilter() {
  const q = searchInput.value.trim().toLowerCase();
  clearSearchBtn.classList.toggle("hidden", !q);

  const base =
    state.activeCategory === "__all__"
      ? state.items
      : state.items.filter((it) => (it.category || "").trim() === state.activeCategory);

  if (!q) {
    state.filtered = base.slice();
    state.selectedIndex = -1;
  } else {
    const terms = q.split(/\s+/).filter(Boolean);
    const scored = [];
    for (const item of base) {
      const name = (item.name || "").toLowerCase();
      const target = (item.target || "").toLowerCase();
      const kind = (item.kind || "").toLowerCase();
      const cat = (item.category || "").toLowerCase();
      const hay = `${name} ${target} ${kind} ${cat}`;
      if (!terms.every((t) => hay.includes(t))) continue;

      let score = 0;
      if (name === q) score += 1000;
      else if (name.startsWith(q)) score += 600;
      else if (name.includes(q)) score += 300;
      else score += 100;
      score += Math.min(200, (item.launch_count || 0) * 10);
      scored.push({ item, score });
    }
    scored.sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score;
      const diff = (b.item.launch_count || 0) - (a.item.launch_count || 0);
      if (diff !== 0) return diff;
      return (a.item.name || "").localeCompare(b.item.name || "");
    });
    state.filtered = scored.map((s) => s.item);
    state.selectedIndex = state.filtered.length > 0 ? 0 : -1;
  }

  renderGrid();
}

function renderGrid() {
  grid.innerHTML = "";
  const list = state.filtered;

  if (list.length === 0) {
    emptyState.classList.remove("hidden");
    emptyText.textContent = searchInput.value.trim()
      ? "該当するアイテムがありません"
      : "アイテムがありません。「＋」またはドロップで追加できます";
    return;
  }
  emptyState.classList.add("hidden");

  const frag = document.createDocumentFragment();
  list.forEach((item, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className =
      "app-tile" +
      (idx === state.selectedIndex ? " selected" : "") +
      (item.hidden ? " is-hidden" : "");
    btn.dataset.id = item.id;
    btn.dataset.index = String(idx);
    const count = item.launch_count || 0;
    if (state.organizeMode) {
      btn.title = item.hidden ? `${item.name}（非表示・クリックで再表示）` : `${item.name}（クリックで非表示）`;
    } else {
      btn.title = count > 0 ? `${item.name}（${count}回）` : item.name;
    }

    const iconWrap = document.createElement("div");
    iconWrap.className = `tile-icon kind-${item.kind || "app"}`;
    if (item.icon_data) {
      const img = document.createElement("img");
      img.src = item.icon_data;
      img.alt = "";
      img.draggable = false;
      iconWrap.appendChild(img);
    } else {
      iconWrap.innerHTML = fallbackIconSvg(item.kind);
    }

    if (state.organizeMode && item.hidden) {
      const badge = document.createElement("span");
      badge.className = "hidden-badge";
      badge.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><line x1="1" y1="1" x2="23" y2="23"></line><path d="M17.94 17.94A10.94 10.94 0 0 1 12 20c-7 0-11-8-11-8a21.77 21.77 0 0 1 5.06-5.94"></path></svg>`;
      iconWrap.appendChild(badge);
    }

    const label = document.createElement("div");
    label.className = "tile-label";
    label.textContent = item.name || "Untitled";

    btn.appendChild(iconWrap);
    btn.appendChild(label);

    btn.addEventListener("click", () => {
      if (state.organizeMode) {
        toggleHiddenById(item.id);
      } else {
        launchById(item.id);
      }
    });
    btn.addEventListener("contextmenu", (e) => openContextMenu(e, item.id));
    frag.appendChild(btn);
  });

  grid.appendChild(frag);
  scrollSelectedIntoView();
}

function updateSelectionVisual() {
  const tiles = grid.querySelectorAll(".app-tile");
  tiles.forEach((el, idx) => {
    el.classList.toggle("selected", idx === state.selectedIndex);
  });
  scrollSelectedIntoView();
}

function scrollSelectedIntoView() {
  if (state.selectedIndex < 0) return;
  const el = grid.querySelector(`.app-tile[data-index="${state.selectedIndex}"]`);
  if (el) {
    el.scrollIntoView({ block: "nearest" });
  }
}

async function loadItems() {
  if (!api()) return;
  const items = state.organizeMode && api().get_all_items
    ? await api().get_all_items()
    : await api().get_items();
  state.items = Array.isArray(items) ? items : [];
  renderCategoryBar();
  applyFilter();
}

async function setOrganizeMode(enabled) {
  state.organizeMode = Boolean(enabled);
  organizeBtn.classList.toggle("active", state.organizeMode);
  organizeBanner.classList.toggle("hidden", !state.organizeMode);
  hideContextMenu();
  await loadItems();
}

async function toggleHiddenById(itemId) {
  if (!api()) return;
  const item = state.items.find((x) => x.id === itemId);
  if (!item) return;
  const nextHidden = !item.hidden;
  const res = await api().set_hidden(itemId, nextHidden);
  if (res && res.ok) {
    item.hidden = nextHidden;
    renderCategoryBar();
    applyFilter();
  }
}

async function loadConfig() {
  if (!api()) return;
  const cfg = await api().get_config();
  state.config = cfg || {};
  cfgCloseOnLaunch.checked = state.config.close_on_launch !== false;
  cfgCloseOnBlur.checked = state.config.close_on_blur !== false;
  const hk = (state.config.hotkey || "alt+space")
    .split("+")
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join(" + ");
  cfgHotkeyLabel.textContent = hk;
}

async function launchById(itemId) {
  hideContextMenu();
  if (!api()) return;
  const res = await api().launch_item(itemId);
  if (!res || !res.ok) {
    showToast((res && res.error) || "起動に失敗しました");
    return;
  }
  await loadItems();
}

function onWindowShown() {
  hideContextMenu();
  if (state.organizeMode) {
    setOrganizeMode(false);
  }
  if (itemModal.classList.contains("hidden") && settingsModal.classList.contains("hidden")) {
    searchInput.value = "";
    applyFilter();
    setTimeout(() => searchInput.focus(), 20);
  }
  loadItems();
}

window.__launchDeckShown = onWindowShown;
window.__launchDeckItemsChanged = () => {
  loadItems();
  showToast("アイテムを追加しました");
};
window.__launchDeckDragState = (active) => {
  dropOverlay.classList.toggle("hidden", !active);
};

/* Context menu */
function openContextMenu(e, itemId) {
  e.preventDefault();
  e.stopPropagation();
  state.contextItemId = itemId;
  contextMenu.classList.remove("hidden");

  const menuW = 180;
  const menuH = 190;
  const x = Math.min(e.clientX, window.innerWidth - menuW - 8);
  const y = Math.min(e.clientY, window.innerHeight - menuH - 8);
  contextMenu.style.left = `${Math.max(8, x)}px`;
  contextMenu.style.top = `${Math.max(8, y)}px`;
}

function hideContextMenu() {
  contextMenu.classList.add("hidden");
  state.contextItemId = null;
}

contextMenu.addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn || !state.contextItemId) return;
  const action = btn.dataset.action;
  const itemId = state.contextItemId;
  hideContextMenu();

  if (action === "launch") {
    await launchById(itemId);
  } else if (action === "edit") {
    openEditModal(itemId);
  } else if (action === "location") {
    const res = await api().open_item_location(itemId);
    if (!res.ok) showToast(res.error || "開けませんでした");
  } else if (action === "reset") {
    await api().reset_count(itemId);
    await loadItems();
    showToast("起動回数をリセットしました");
  } else if (action === "remove") {
    await api().delete_item(itemId);
    await loadItems();
    showToast("一覧から外しました");
  }
});

document.addEventListener("click", (e) => {
  if (!contextMenu.contains(e.target)) {
    hideContextMenu();
  }
});

/* Modals */
function syncKindFields() {
  const k = itemKind.value;
  const showBrowse = k === "app" || k === "file" || k === "folder";
  const showExec = k === "app" || k === "command";
  browseBtn.classList.toggle("hidden", !showBrowse);
  argsField.classList.toggle("hidden", !showExec);
  cwdField.classList.toggle("hidden", !showExec);
}

function openAddModal() {
  hideContextMenu();
  editItemId.value = "";
  itemModalTitle.textContent = "アイテムを追加";
  itemKind.value = "app";
  itemName.value = "";
  itemCategory.value = state.activeCategory !== "__all__" ? state.activeCategory : "";
  itemTarget.value = "";
  itemArgs.value = "";
  itemCwd.value = "";
  syncKindFields();
  itemModal.classList.remove("hidden");
  setTimeout(() => itemTarget.focus(), 20);
}

function openEditModal(itemId) {
  const item = state.items.find((x) => x.id === itemId);
  if (!item) return;
  editItemId.value = item.id;
  itemModalTitle.textContent = "アイテムを編集";
  itemKind.value = item.kind || "app";
  itemName.value = item.name || "";
  itemCategory.value = item.category || "";
  itemTarget.value = item.target || "";
  itemArgs.value = item.args || "";
  itemCwd.value = item.working_dir || "";
  syncKindFields();
  itemModal.classList.remove("hidden");
  setTimeout(() => itemName.focus(), 20);
}

async function openSettingsModal() {
  hideContextMenu();
  await loadConfig();
  await renderHiddenList();
  settingsModal.classList.remove("hidden");
}

async function renderHiddenList() {
  if (!api()) return;
  const hidden = await api().get_hidden_items();
  hiddenList.innerHTML = "";
  if (!hidden || hidden.length === 0) {
    hiddenSection.classList.add("hidden");
    return;
  }
  hiddenSection.classList.remove("hidden");
  hidden.forEach((it) => {
    const row = document.createElement("div");
    row.className = "hidden-item";
    const span = document.createElement("span");
    span.textContent = it.name;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = "再表示";
    btn.addEventListener("click", async () => {
      await api().set_hidden(it.id, false);
      await loadItems();
      await renderHiddenList();
    });
    row.appendChild(span);
    row.appendChild(btn);
    hiddenList.appendChild(row);
  });
}

document.querySelectorAll("[data-close]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const id = btn.dataset.close;
    document.getElementById(id).classList.add("hidden");
    setTimeout(() => searchInput.focus(), 20);
  });
});

document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) {
      backdrop.classList.add("hidden");
      setTimeout(() => searchInput.focus(), 20);
    }
  });
});

itemKind.addEventListener("change", syncKindFields);

browseBtn.addEventListener("click", async () => {
  if (!api()) return;
  const kind = itemKind.value;
  const path = await api().pick_path(kind);
  if (path) {
    itemTarget.value = path;
    if (!itemName.value.trim()) {
      const base = path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "";
      itemName.value = base.replace(/\.(exe|lnk)$/i, "");
    }
  }
});

itemForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!api()) return;
  const payload = {
    kind: itemKind.value,
    name: itemName.value.trim(),
    category: itemCategory.value.trim(),
    target: itemTarget.value.trim(),
    args: itemArgs.value.trim(),
    working_dir: itemCwd.value.trim(),
  };
  let res;
  if (editItemId.value) {
    res = await api().update_item(editItemId.value, payload);
  } else {
    res = await api().add_item(payload);
  }
  if (!res || !res.ok) {
    showToast((res && res.error) || "保存に失敗しました");
    return;
  }
  itemModal.classList.add("hidden");
  await loadItems();
  showToast(editItemId.value ? "更新しました" : "追加しました");
  setTimeout(() => searchInput.focus(), 20);
});

cfgCloseOnLaunch.addEventListener("change", async () => {
  await api().update_config({ close_on_launch: cfgCloseOnLaunch.checked });
});

cfgCloseOnBlur.addEventListener("change", async () => {
  await api().update_config({ close_on_blur: cfgCloseOnBlur.checked });
});

document.getElementById("rescanBtn").addEventListener("click", async () => {
  showToast("PC内のアプリをスキャン中...");
  const res = api().scan_all_apps
    ? await api().scan_all_apps()
    : await api().scan_start_menu();
  await loadItems();
  showToast(`${res.added || 0} 件を追加しました`);
});

document.getElementById("classifyBtn").addEventListener("click", async () => {
  if (!api().auto_classify_uncategorized) return;
  const res = await api().auto_classify_uncategorized();
  await loadItems();
  showToast(`${res.updated || 0} 件にジャンルを反映しました`);
});

document.getElementById("shortcutBtn").addEventListener("click", async () => {
  const res = await api().create_startmenu_shortcut();
  if (res && res.ok) {
    showToast("スタートメニューに登録しました");
  } else {
    showToast((res && res.error) || "作成に失敗しました");
  }
});

document.getElementById("quitAppBtn").addEventListener("click", () => {
  api().quit_app();
});

document.getElementById("addBtn").addEventListener("click", openAddModal);
document.getElementById("settingsBtn").addEventListener("click", openSettingsModal);
organizeBtn.addEventListener("click", () => setOrganizeMode(!state.organizeMode));
organizeDoneBtn.addEventListener("click", () => setOrganizeMode(false));

searchInput.addEventListener("input", applyFilter);
clearSearchBtn.addEventListener("click", () => {
  searchInput.value = "";
  applyFilter();
  searchInput.focus();
});

/* Drag & Drop visual feedback inside browser */
let dragCounter = 0;
window.addEventListener("dragenter", (e) => {
  e.preventDefault();
  dragCounter++;
  dropOverlay.classList.remove("hidden");
});
window.addEventListener("dragleave", (e) => {
  e.preventDefault();
  dragCounter = Math.max(0, dragCounter - 1);
  if (dragCounter === 0) dropOverlay.classList.add("hidden");
});
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", () => {
  dragCounter = 0;
  dropOverlay.classList.add("hidden");
});

/* Keyboard navigation */
window.addEventListener("keydown", (e) => {
  const modalOpen =
    !itemModal.classList.contains("hidden") ||
    !settingsModal.classList.contains("hidden");

  if (e.key === "Escape") {
    if (!contextMenu.classList.contains("hidden")) {
      hideContextMenu();
      return;
    }
    if (!itemModal.classList.contains("hidden")) {
      itemModal.classList.add("hidden");
      searchInput.focus();
      return;
    }
    if (!settingsModal.classList.contains("hidden")) {
      settingsModal.classList.add("hidden");
      searchInput.focus();
      return;
    }
    if (searchInput.value) {
      searchInput.value = "";
      applyFilter();
      return;
    }
    if (state.organizeMode) {
      setOrganizeMode(false);
      return;
    }
    if (api()) api().hide_window();
    return;
  }

  if (modalOpen) return;

  const total = state.filtered.length;
  if (total === 0) return;
  const cols = getColumnCount();

  if (e.key === "ArrowRight") {
    e.preventDefault();
    state.selectedIndex = state.selectedIndex < 0 ? 0 : Math.min(total - 1, state.selectedIndex + 1);
    updateSelectionVisual();
  } else if (e.key === "ArrowLeft") {
    e.preventDefault();
    state.selectedIndex = state.selectedIndex <= 0 ? 0 : state.selectedIndex - 1;
    updateSelectionVisual();
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    state.selectedIndex = state.selectedIndex < 0 ? 0 : Math.min(total - 1, state.selectedIndex + cols);
    updateSelectionVisual();
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    state.selectedIndex = state.selectedIndex < 0 ? 0 : Math.max(0, state.selectedIndex - cols);
    updateSelectionVisual();
  } else if (e.key === "Enter") {
    if (state.selectedIndex >= 0 && state.selectedIndex < total) {
      e.preventDefault();
      const targetId = state.filtered[state.selectedIndex].id;
      if (state.organizeMode) {
        toggleHiddenById(targetId);
      } else {
        launchById(targetId);
      }
    }
  }
});

/* Boot */
window.addEventListener("pywebviewready", async () => {
  await loadConfig();
  await loadItems();
  searchInput.focus();
});
