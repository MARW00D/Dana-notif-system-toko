(() => {
  const STORAGE_KEY = "qris_speaker_api_key";

  let apiKey = localStorage.getItem(STORAGE_KEY) || "";
  let ws = null;
  let reconnectDelay = 2000;
  let pingInterval = null;
  let browserAudioEnabled = false;
  let audioQueue = [];
  let isPlayingAudio = false;
  let bannerTimer = null;

  const els = {
    authModal: document.getElementById("authModal"),
    authForm: document.getElementById("authForm"),
    apiKeyInput: document.getElementById("apiKeyInput"),
    authError: document.getElementById("authError"),
    wsStatus: document.getElementById("wsStatus"),
    trayStatus: document.getElementById("trayStatus"),
    browserAudioBtn: document.getElementById("browserAudioBtn"),
    logoutBtn: document.getElementById("logoutBtn"),
    totalToday: document.getElementById("totalToday"),
    countToday: document.getElementById("countToday"),
    dateLabel: document.getElementById("dateLabel"),
    audioStatusText: document.getElementById("audioStatusText"),
    connectedList: document.getElementById("connectedList"),
    txTableBody: document.getElementById("txTableBody"),
    rawTableBody: document.getElementById("rawTableBody"),
    dateFilter: document.getElementById("dateFilter"),
    refreshBtn: document.getElementById("refreshBtn"),
    exportBtn: document.getElementById("exportBtn"),
    clearTestBtn: document.getElementById("clearTestBtn"),
    clearAllBtn: document.getElementById("clearAllBtn"),
    customTestForm: document.getElementById("customTestForm"),
    testAmount: document.getElementById("testAmount"),
    testSender: document.getElementById("testSender"),
    liveBanner: document.getElementById("liveBanner"),
    liveBannerAmount: document.getElementById("liveBannerAmount"),
    liveBannerMeta: document.getElementById("liveBannerMeta"),
  };

  function formatRp(n) {
    return "Rp " + Number(n || 0).toLocaleString("id-ID");
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatTime(iso) {
    if (!iso) return "-";
    const parts = iso.split("T");
    if (parts.length < 2) return iso;
    const timePart = parts[1].split("+")[0].split("-")[0];
    return `${parts[0]} ${timePart}`;
  }

  async function apiFetch(path, options = {}) {
    const headers = Object.assign({}, options.headers || {}, {
      "X-API-Key": apiKey,
    });
    const res = await fetch(path, Object.assign({}, options, { headers }));
    if (res.status === 401) {
      showAuthModal("API Key tidak valid. Silakan masukkan ulang.");
      throw new Error("Unauthorized");
    }
    return res;
  }

  function showAuthModal(msg = "") {
    els.authModal.classList.remove("hidden");
    if (msg) {
      els.authError.textContent = msg;
      els.authError.classList.remove("hidden");
    } else {
      els.authError.classList.add("hidden");
    }
    els.apiKeyInput.focus();
  }

  function hideAuthModal() {
    els.authModal.classList.add("hidden");
    els.authError.classList.add("hidden");
  }

  function showLiveBanner(eventData) {
    els.liveBannerAmount.textContent = eventData.amount_formatted || formatRp(eventData.amount);
    const senderText = eventData.sender ? `Dari: ${eventData.sender}` : "Pembayaran QRIS DANA";
    const replayTag = eventData.replay ? " (Putar Ulang)" : "";
    els.liveBannerMeta.textContent = senderText + replayTag;
    els.liveBanner.classList.remove("hidden");

    if (bannerTimer) clearTimeout(bannerTimer);
    bannerTimer = setTimeout(() => {
      els.liveBanner.classList.add("hidden");
    }, 6500);
  }

  function updateSummary(summary) {
    if (!summary) return;
    els.totalToday.textContent = formatRp(summary.total_today);
    els.countToday.textContent = String(summary.count_today || 0);
    els.dateLabel.textContent = `Tanggal: ${summary.date || "-"}`;
  }

  function updateClients(clients) {
    const list = clients || [];
    const trays = list.filter((c) => c.type === "tray");
    els.trayStatus.textContent = `💻 ${trays.length} Laptop Online`;
    els.trayStatus.className = "pill " + (trays.length > 0 ? "pill-online" : "pill-neutral");

    if (list.length === 0) {
      els.connectedList.textContent = "Belum ada perangkat terhubung";
    } else {
      const names = list.map((c) => `${c.type === "tray" ? "💻" : "🌐"} ${c.name}`);
      els.connectedList.textContent = names.join(" • ");
    }
  }

  function updateAudioStatus(audio) {
    if (!audio) return;
    if (audio.ready) {
      els.audioStatusText.textContent = `Siap (${audio.clips_count}/${audio.total_clips} klip)`;
    } else if (audio.generating) {
      els.audioStatusText.textContent = `Menyiapkan (${audio.clips_count}/${audio.total_clips})...`;
    } else {
      els.audioStatusText.textContent = `Sebagian (${audio.clips_count}/${audio.total_clips})`;
    }
  }

  function renderTransactions(txs) {
    if (!txs || txs.length === 0) {
      els.txTableBody.innerHTML = '<tr><td colspan="6" class="empty">Belum ada transaksi.</td></tr>';
      return;
    }

    els.txTableBody.innerHTML = txs
      .map((tx) => {
        const badge =
          tx.source === "test"
            ? '<span class="tag tag-test">Simulasi</span>'
            : '<span class="tag tag-ok">DANA</span>';
        return `
          <tr>
            <td>${escapeHtml(formatTime(tx.created_at))}</td>
            <td class="amount-cell">${escapeHtml(formatRp(tx.amount))}</td>
            <td>${escapeHtml(tx.sender || "-")}</td>
            <td>${badge}</td>
            <td class="muted">${escapeHtml(tx.raw_text || "-")}</td>
            <td>
              <div class="action-group">
                <button class="btn btn-outline btn-sm replay-btn" data-id="${tx.id}">🔊 Putar</button>
                <button class="btn btn-danger btn-sm delete-btn" data-id="${tx.id}" title="Hapus transaksi ini">🗑️</button>
              </div>
            </td>
          </tr>
        `;
      })
      .join("");

    els.txTableBody.querySelectorAll(".replay-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        btn.disabled = true;
        try {
          await apiFetch(`/api/replay/${id}`, { method: "POST" });
        } finally {
          setTimeout(() => { btn.disabled = false; }, 600);
        }
      });
    });

    els.txTableBody.querySelectorAll(".delete-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-id");
        if (!confirm("Hapus transaksi ini dari riwayat?")) return;
        btn.disabled = true;
        try {
          await apiFetch(`/api/transactions/${id}`, { method: "DELETE" });
          await loadDashboardData();
        } finally {
          btn.disabled = false;
        }
      });
    });
  }

  function renderRawLogs(logs) {
    if (!logs || logs.length === 0) {
      els.rawTableBody.innerHTML = '<tr><td colspan="5" class="empty">Belum ada log notifikasi.</td></tr>';
      return;
    }

    els.rawTableBody.innerHTML = logs
      .map((row) => {
        const tag = row.matched
          ? '<span class="tag tag-ok">Cocok</span>'
          : '<span class="tag tag-skip">Diabaikan</span>';
        return `
          <tr>
            <td>${escapeHtml(formatTime(row.created_at))}</td>
            <td>${tag}</td>
            <td class="muted">${escapeHtml(row.reason || "-")}</td>
            <td class="muted">${escapeHtml(row.app_package || "-")}</td>
            <td>
              <strong>${escapeHtml(row.title || "")}</strong><br />
              <span class="muted">${escapeHtml(row.text || "")}</span>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  async function loadDashboardData() {
    const dateVal = els.dateFilter.value;
    const qs = dateVal ? `?date=${encodeURIComponent(dateVal)}` : "";
    const [txRes, rawRes] = await Promise.all([
      apiFetch(`/api/transactions${qs}`),
      apiFetch("/api/raw-logs?limit=50"),
    ]);
    const txData = await txRes.json();
    const rawData = await rawRes.json();

    updateSummary(txData.summary);
    updateClients(txData.clients);
    updateAudioStatus(txData.audio);
    renderTransactions(txData.transactions);
    renderRawLogs(rawData.logs);
  }

  // Browser audio playback queue (opsional)
  function enqueueClips(clips) {
    if (!browserAudioEnabled || !clips || clips.length === 0) return;
    audioQueue.push(clips);
    if (!isPlayingAudio) processAudioQueue();
  }

  function playSingleUrl(url) {
    return new Promise((resolve) => {
      const audio = new Audio(url);
      audio.onended = () => resolve();
      audio.onerror = () => resolve();
      audio.play().catch(() => resolve());
    });
  }

  async function processAudioQueue() {
    isPlayingAudio = true;
    while (audioQueue.length > 0) {
      const clips = audioQueue.shift();
      for (const file of clips) {
        const url = file === "chime.wav" ? "/audio/chime.wav" : `/audio/clips/${file}`;
        await playSingleUrl(url);
      }
    }
    isPlayingAudio = false;
  }

  function connectWebSocket() {
    if (!apiKey) return;
    if (ws) {
      try { ws.close(); } catch (_) {}
    }

    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${proto}//${location.host}/ws?key=${encodeURIComponent(apiKey)}&type=web&name=Dashboard`;
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      reconnectDelay = 2000;
      els.wsStatus.textContent = "● Terhubung";
      els.wsStatus.className = "pill pill-online";

      if (pingInterval) clearInterval(pingInterval);
      pingInterval = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send("ping");
        }
      }, 25000);
    };

    ws.onmessage = (evt) => {
      if (evt.data === "pong") return;
      let data;
      try {
        data = JSON.parse(evt.data);
      } catch (_) {
        return;
      }

      if (data.event === "welcome") {
        updateSummary(data.summary);
        updateClients(data.clients);
        updateAudioStatus(data.audio);
      } else if (data.event === "clients_update") {
        updateClients(data.clients);
      } else if (data.event === "qris_payment") {
        showLiveBanner(data);
        updateSummary(data.summary);
        enqueueClips(data.clips);
        loadDashboardData().catch(() => {});
      }
    };

    ws.onclose = (evt) => {
      if (pingInterval) clearInterval(pingInterval);
      els.wsStatus.textContent = "● Terputus";
      els.wsStatus.className = "pill pill-offline";
      if (evt.code === 4401) {
        showAuthModal("API Key ditolak server.");
        return;
      }
      setTimeout(connectWebSocket, reconnectDelay);
      reconnectDelay = Math.min(reconnectDelay * 1.5, 15000);
    };
  }

  // Event listeners
  els.authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    apiKey = els.apiKeyInput.value.trim();
    if (!apiKey) return;
    try {
      await loadDashboardData();
      localStorage.setItem(STORAGE_KEY, apiKey);
      hideAuthModal();
      connectWebSocket();
    } catch (_) {
      // auth modal error already shown
    }
  });

  els.logoutBtn.addEventListener("click", () => {
    localStorage.removeItem(STORAGE_KEY);
    apiKey = "";
    if (ws) ws.close();
    showAuthModal();
  });

  els.browserAudioBtn.addEventListener("click", async () => {
    browserAudioEnabled = !browserAudioEnabled;
    if (browserAudioEnabled) {
      els.browserAudioBtn.textContent = "🔊 Speaker Browser: Aktif";
      els.browserAudioBtn.classList.add("btn-primary");
      els.browserAudioBtn.classList.remove("btn-outline");
      await playSingleUrl("/audio/chime.wav");
    } else {
      els.browserAudioBtn.textContent = "🔇 Speaker Browser: Mati";
      els.browserAudioBtn.classList.remove("btn-primary");
      els.browserAudioBtn.classList.add("btn-outline");
    }
  });

  document.querySelectorAll(".btn-chip").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const amount = Number(btn.getAttribute("data-amount"));
      await apiFetch("/api/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ amount, sender: "Tes Cepat" }),
      });
    });
  });

  els.customTestForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const amount = Number(els.testAmount.value);
    const sender = els.testSender.value.trim() || "Simulasi Pelanggan";
    if (!amount || amount <= 0) return;
    await apiFetch("/api/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ amount, sender }),
    });
  });

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.getAttribute("data-tab");
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".tab-content").forEach((c) => c.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`tab-${target}`).classList.add("active");
    });
  });

  els.refreshBtn.addEventListener("click", () => loadDashboardData().catch(() => {}));
  els.dateFilter.addEventListener("change", () => loadDashboardData().catch(() => {}));

  els.exportBtn.addEventListener("click", () => {
    const dateVal = els.dateFilter.value;
    const qs = new URLSearchParams({ key: apiKey });
    if (dateVal) qs.set("date", dateVal);
    window.open(`/api/export.csv?${qs.toString()}`, "_blank");
  });

  els.clearTestBtn.addEventListener("click", async () => {
    if (!confirm("Hapus semua transaksi simulasi (tes)? Transaksi asli DANA tidak akan terhapus.")) return;
    await apiFetch("/api/transactions?only_test=true", { method: "DELETE" });
    await loadDashboardData();
  });

  els.clearAllBtn.addEventListener("click", async () => {
    const activeTab = document.querySelector(".tab.active")?.getAttribute("data-tab");
    if (activeTab === "rawlogs") {
      if (!confirm("Bersihkan semua log di tab Raw Notifikasi DANA?")) return;
      await apiFetch("/api/raw-logs", { method: "DELETE" });
    } else {
      if (!confirm("Hapus SEMUA riwayat transaksi (termasuk transaksi asli)? Tindakan ini tidak bisa dibatalkan.")) return;
      await apiFetch("/api/transactions", { method: "DELETE" });
    }
    await loadDashboardData();
  });

  // Init
  if (!apiKey) {
    showAuthModal();
  } else {
    loadDashboardData()
      .then(() => connectWebSocket())
      .catch(() => {});
  }
})();
