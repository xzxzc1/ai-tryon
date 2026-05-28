// ═══════════════════════════════════════════════
// AI试衣间 v2.0 - Frontend Logic
// ═══════════════════════════════════════════════

const API = "";
const S = {
    token: localStorage.getItem("tryon_token") || "",
    userId: localStorage.getItem("tryon_uid") || "",
    user: null,
    activeTab: "tryon",
    personFile: null,
    garmentFile: null,
    category: "upper_body",
    currentSession: null,
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

// ═══════ INIT ═══════

function init() {
    if (S.token) checkAuth();
    setupLogin();
}

function checkAuth() {
    fetch(API + "/api/auth/me", { headers: { Authorization: "Bearer " + S.token } })
        .then((r) => r.json())
        .then((u) => {
            if (u.error) { logout(); return; }
            S.user = u;
            showMain();
        })
        .catch(() => logout());
}

// ═══════ AUTH ═══════

function setupLogin() {
    const tabs = $$(".login-tab");
    tabs.forEach((t) => t.addEventListener("click", () => {
        tabs.forEach((x) => x.classList.remove("active"));
        t.classList.add("active");
        const isLogin = t.dataset.tab === "login";
        $("#loginForm").style.display = isLogin ? "flex" : "none";
        $("#registerForm").style.display = isLogin ? "none" : "flex";
    }));

    $("#loginForm").addEventListener("submit", (e) => {
        e.preventDefault();
        doAuth("login", $("#loginUser").value, $("#loginPass").value);
    });
    $("#registerForm").addEventListener("submit", (e) => {
        e.preventDefault();
        doAuth("register", $("#regUser").value, $("#regPass").value);
    });
}

async function doAuth(type, username, password) {
    const errEl = $("#loginError");
    errEl.textContent = "";
    try {
        const r = await fetch(API + `/api/auth/${type}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        const d = await r.json();
        if (d.error) { errEl.textContent = d.error; return; }
        S.token = d.token;
        S.userId = d.user_id;
        localStorage.setItem("tryon_token", d.token);
        localStorage.setItem("tryon_uid", d.user_id);
        S.user = { id: d.user_id, username: d.username };
        showMain();
    } catch {
        errEl.textContent = "网络错误";
    }
}

function logout() {
    S.token = ""; S.userId = ""; S.user = null;
    localStorage.removeItem("tryon_token");
    localStorage.removeItem("tryon_uid");
    $("#loginScreen").style.display = "flex";
    $("#mainApp").style.display = "none";
}

function showMain() {
    $("#loginScreen").style.display = "none";
    $("#mainApp").style.display = "flex";
    if (!S.user) checkAuth();
    else setupTabs();
}

// ═══════ TABS ═══════

function setupTabs() {
    $$(".tab-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
    switchTab("tryon");
}

function switchTab(tab) {
    S.activeTab = tab;
    $$(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    renderTab(tab);
}

function renderTab(tab) {
    const c = $("#tabContent");
    switch (tab) {
        case "tryon": renderTryOn(c); break;
        case "avatar": renderAvatar(c); break;
        case "recommend": renderRecommend(c); break;
        case "scene": renderScene(c); break;
        case "feed": renderFeed(c); break;
    }
}

// ═══════ TOAST ═══════

function toast(msg) {
    let t = $(".toast");
    if (!t) { t = document.createElement("div"); t.className = "toast"; document.body.appendChild(t); }
    t.textContent = msg; t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 2000);
}

// ═══════ TRY-ON TAB ═══════

function renderTryOn(c) {
    c.innerHTML = `
    <div class="page-header"><h2>👗 AI试穿</h2><p>上传服装图片，粘贴商品链接，一键试穿</p></div>
    <div class="tryon-upload-row">
      <div class="tryon-upload-zone" id="personZone">
        <input type="file" id="personInput" accept="image/*" hidden>
        <div class="ph"><span class="ph-icon">👤</span><span class="ph-text">我的照片</span><span class="ph-hint">正面半身照</span></div>
        <img id="personPreview"><button class="clear-btn" id="personClear">&times;</button>
      </div>
      <div class="tryon-upload-zone" id="garmentZone">
        <input type="file" id="garmentInput" accept="image/*" hidden>
        <div class="ph"><span class="ph-icon">👚</span><span class="ph-text">服装图片</span><span class="ph-hint">点击上传</span></div>
        <img id="garmentPreview"><button class="clear-btn" id="garmentClear">&times;</button>
      </div>
    </div>
    <div class="product-link-row">
      <input type="text" id="productUrl" placeholder="粘贴淘宝/抖音/拼多多商品链接（可选）">
      <button class="btn-outline btn-small" id="parseLink">解析</button>
    </div>
    <div class="cat-row">
      <button class="cat-chip active" data-cat="upper_body">👔 上衣</button>
      <button class="cat-chip" data-cat="lower_body">👖 下装</button>
      <button class="cat-chip" data-cat="dresses">👗 连衣裙</button>
    </div>
    <button class="btn-primary full" id="tryonBtn" disabled>✨ 开始试穿</button>
    <p id="tryonHint" style="text-align:center;color:var(--text3);font-size:.82rem;margin-top:8px">请先上传我的照片和服装图片</p>
    <div class="tryon-result" id="tryonResult" style="display:none"></div>`;

    setupTryOnUpload("personZone", "personInput", "personPreview", "personClear", "person");
    setupTryOnUpload("garmentZone", "garmentInput", "garmentPreview", "garmentClear", "garment");
    setupCatChips();
    setupParseLink();
    $("#tryonBtn").addEventListener("click", startTryOn);
}

function setupTryOnUpload(zoneId, inputId, previewId, clearId, type) {
    const zone = $("#" + zoneId), input = $("#" + inputId),
          preview = $("#" + previewId), clear = $("#" + clearId);
    zone.addEventListener("click", (e) => { if (e.target !== clear) input.click(); });
    input.addEventListener("change", () => {
        const f = input.files[0];
        if (!f) return;
        if (type === "person") S.personFile = f; else S.garmentFile = f;
        const r = new FileReader();
        r.onload = (e) => { preview.src = e.target.result; zone.classList.add("has-img"); };
        r.readAsDataURL(f);
        updateTryonBtn();
    });
    clear.addEventListener("click", (e) => {
        e.stopPropagation(); input.value = ""; preview.src = "";
        zone.classList.remove("has-img");
        if (type === "person") S.personFile = null; else S.garmentFile = null;
        updateTryonBtn();
    });
}

function updateTryonBtn() {
    const ok = S.personFile && S.garmentFile;
    $("#tryonBtn").disabled = !ok;
    $("#tryonHint").textContent = ok ? "一切就绪，开始魔法吧 ✨" : "请先上传我的照片和服装图片";
}

function setupCatChips() {
    $$(".cat-chip").forEach((b) => b.addEventListener("click", () => {
        $$(".cat-chip").forEach((x) => x.classList.remove("active"));
        b.classList.add("active"); S.category = b.dataset.cat;
    }));
}

function setupParseLink() {
    $("#parseLink").addEventListener("click", async () => {
        const url = $("#productUrl").value.trim();
        if (!url) { toast("请输入商品链接"); return; }
        const r = await fetch(API + "/api/product/parse", {
            method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
            body: JSON.stringify({ url }),
        });
        const d = await r.json();
        toast(d.message || "解析失败");
    });
}

async function startTryOn() {
    if (!S.personFile || !S.garmentFile) return;
    $("#tryonResult").style.display = "block";
    $("#tryonResult").innerHTML = '<div class="loading"><div class="spinner"></div><p>AI 正在试穿...</p></div>';

    // First upload avatar if needed
    const fd1 = new FormData();
    fd1.append("front", S.personFile);
    await fetch(API + "/api/avatar/upload", { method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd1 });

    const fd2 = new FormData();
    fd2.append("garment", S.garmentFile);
    fd2.append("category", S.category);
    fd2.append("product_url", $("#productUrl").value.trim());
    const r = await fetch(API + "/api/tryon/start", { method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd2 });
    const d = await r.json();
    if (d.error) { $("#tryonResult").innerHTML = '<p style="color:var(--red);text-align:center">' + d.error + "</p>"; return; }
    S.currentSession = d.session_id;
    pollTryOn(d.session_id, d.ai_mode);
}

async function pollTryOn(sid, aiMode) {
    const start = Date.now();
    const check = async () => {
        if (Date.now() - start > 180000) { $("#tryonResult").innerHTML = '<p style="text-align:center;color:var(--red)">超时，请重试</p>'; return; }
        const r = await fetch(API + "/api/tryon/status/" + sid, { headers: { Authorization: "Bearer " + S.token } });
        const d = await r.json();
        if (d.status === "done") { showTryOnResult(sid, aiMode); return; }
        if (d.status === "error") { $("#tryonResult").innerHTML = '<p style="text-align:center;color:var(--red)">' + (d.error || "处理失败") + "</p>"; return; }
        setTimeout(check, 1500);
    };
    setTimeout(check, 1500);
}

function showTryOnResult(sid, aiMode) {
    const url = API + "/api/tryon/result/" + sid + "?t=" + Date.now();
    let html = '<img src="' + url + '" alt="试穿结果">';
    html += '<div class="result-actions">';
    html += '<button class="btn-secondary btn-small" onclick="switchTab(\'tryon\')">🔄 再试一次</button>';
    html += '<a class="btn-primary btn-small" href="' + url + '" download="tryon-result.png">⬇ 下载</a>';
    html += '<button class="btn-outline btn-small" id="shareResult">📤 分享</button>';
    html += '</div>';
    if (!aiMode) html += '<p style="text-align:center;color:var(--pri);font-size:.8rem;margin-top:8px">[演示模式] 配置API Key获得真实AI效果</p>';
    html += '<div id="sizeCheck" style="margin-top:12px;padding:12px;background:var(--surface);border-radius:var(--r);text-align:left"></div>';
    $("#tryonResult").innerHTML = html;

    // Run size check
    fetch(API + "/api/tryon/size-check", {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
      body: JSON.stringify({ garment_size: {} }),
    }).then((r) => r.json()).then((d) => {
      let sc = "";
      if (d.has_data) {
        sc += '<div style="font-size:.82rem;font-weight:600;margin-bottom:4px">📏 尺码分析 (身高' + d.height + 'cm)</div>';
        if (d.fits && d.fits.length) {
          sc += '<div style="font-size:.78rem">' + d.fits.map((f) => {
            const emoji = f.status === "fit" ? "✅" : f.status === "loose" ? "⚠️" : "❌";
            return emoji + " " + f.part + ": " + f.detail;
          }).join(" | ") + "</div>";
        }
        sc += '<div style="font-size:.78rem;color:var(--pri);margin-top:2px">👔 ' + (d.size_rec || "") + "</div>";
      } else {
        sc += '<div style="font-size:.78rem;color:var(--text2)">💡 ' + (d.message || "设置身材数据获得尺码建议") + "</div>";
      }
      const scEl = $("#sizeCheck");
      if (scEl) scEl.innerHTML = sc;
    });

    // Setup share button after render
    setTimeout(() => {
        const sb = $("#shareResult");
        if (sb) sb.addEventListener("click", () => shareTryOnResult());
    }, 100);
}

async function shareTryOnResult() {
    // Post to feed
    const fd = new FormData();
    fd.append("caption", "我的AI试穿搭配 ✨");
    const r = await fetch(API + "/api/feed/post", { method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd });
    const d = await r.json();
    if (d.ok) toast("已分享到社区！");
}

// ═══════ AVATAR TAB ═══════

function renderAvatar(c) {
    c.innerHTML = `
    <div class="page-header"><h2>👤 我的形象</h2><p>上传正面/侧面/背面照片，设置身材数据</p></div>
    <div class="avatar-grid" id="avatarGrid">
      ${["front","side","back"].map((v) => `
        <div class="avatar-slot" id="slot_${v}">
          <input type="file" id="input_${v}" accept="image/*" hidden>
          <div class="slot-hint"><span class="slot-icon">📷</span><br>${v==="front"?"正面":v==="side"?"侧面":"背面"}</div>
          <img id="preview_${v}">
        </div>`).join("")}
    </div>
    <div class="measure-form">
      <h3>📏 身材数据 (cm/kg)</h3>
      <div class="measure-grid">
        <div class="measure-field"><label>身高</label><input type="number" id="mHeight" placeholder="cm" step="0.1"></div>
        <div class="measure-field"><label>体重</label><input type="number" id="mWeight" placeholder="kg" step="0.1"></div>
        <div class="measure-field"><label>胸围</label><input type="number" id="mBust" placeholder="cm" step="0.1"></div>
        <div class="measure-field"><label>腰围</label><input type="number" id="mWaist" placeholder="cm" step="0.1"></div>
        <div class="measure-field"><label>臀围</label><input type="number" id="mHip" placeholder="cm" step="0.1"></div>
      </div>
      <button class="btn-primary full" id="saveMeasure" style="margin-top:14px">💾 保存数据</button>
    </div>
    <div class="measure-form" style="margin-top:14px">
      <h3>🎨 风格偏好</h3>
      <p style="font-size:.78rem;color:var(--text2);margin-bottom:8px">选择你喜欢的风格，推荐更精准</p>
      <div class="rec-card-tags" id="prefTags" style="flex-wrap:wrap;gap:6px">
        ${["清新","韩系","日系","通勤","优雅","街头","复古","运动","简约","法式","甜美","酷感","休闲","正式","学院"].map(t =>
          '<span class="rec-tag pref-tag" data-tag="' + t + '" style="cursor:pointer;padding:6px 12px;font-size:.78rem">' + t + '</span>'
        ).join("")}
      </div>
      <button class="btn-primary full" id="savePrefs" style="margin-top:10px">💾 保存偏好</button>
    </div>`;

    // Load current measurements
    if (S.user) {
        if (S.user.height) $("#mHeight").value = S.user.height;
        if (S.user.weight) $("#mWeight").value = S.user.weight;
        if (S.user.bust) $("#mBust").value = S.user.bust;
        if (S.user.waist) $("#mWaist").value = S.user.waist;
        if (S.user.hip) $("#mHip").value = S.user.hip;
    }

    // Load avatars
    loadAvatars();

    // Setup upload slots
    ["front","side","back"].forEach((v) => {
        const slot = $("#slot_" + v), input = $("#input_" + v), preview = $("#preview_" + v);
        slot.addEventListener("click", () => input.click());
        input.addEventListener("change", () => {
            const f = input.files[0];
            if (!f) return;
            const fd = new FormData();
            fd.append(v, f);
            fetch(API + "/api/avatar/upload", { method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd })
                .then((r) => r.json())
                .then((d) => {
                    if (!d.error) {
                        const fr = new FileReader();
                        fr.onload = (e) => { preview.src = e.target.result; slot.classList.add("filled"); };
                        fr.readAsDataURL(f);
                        // Also update personFile for try-on
                        if (v === "front") S.personFile = f;
                        toast(v === "front" ? "正面照已保存" : v === "side" ? "侧面照已保存" : "背面照已保存");
                    }
                });
        });
    });

    // Save measurements

    // Style preference tags
    let selectedPrefs = (S.user && S.user.style_prefs) ? [...S.user.style_prefs] : [];
    $$(".pref-tag").forEach((tag) => {
      if (selectedPrefs.includes(tag.dataset.tag)) tag.style.background = "var(--pri)";
      tag.addEventListener("click", () => {
        const t = tag.dataset.tag;
        if (selectedPrefs.includes(t)) {
          selectedPrefs = selectedPrefs.filter((x) => x !== t);
          tag.style.background = "";
        } else {
          selectedPrefs.push(t);
          tag.style.background = "var(--pri)";
        }
      });
    });
    $("#savePrefs").addEventListener("click", async () => {
      const r = await fetch(API + "/api/auth/preferences", {
        method: "PUT", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
        body: JSON.stringify({ style_prefs: selectedPrefs }),
      });
      if ((await r.json()).ok) toast("风格偏好已保存！");
    });

    $("#saveMeasure").addEventListener("click", async () => {
        const data = {
            height: parseFloat($("#mHeight").value) || 0,
            weight: parseFloat($("#mWeight").value) || 0,
            bust: parseFloat($("#mBust").value) || 0,
            waist: parseFloat($("#mWaist").value) || 0,
            hip: parseFloat($("#mHip").value) || 0,
        };
        const r = await fetch(API + "/api/auth/profile", {
            method: "PUT", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
            body: JSON.stringify(data),
        });
        const d = await r.json();
        if (d.ok) { toast("身材数据已保存！"); S.user = { ...S.user, ...data }; }
    });
}

async function loadAvatars() {
    try {
        const r = await fetch(API + "/api/avatar/views", { headers: { Authorization: "Bearer " + S.token } });
        const d = await r.json();
        Object.entries(d).forEach(([view, info]) => {
            const slot = $("#slot_" + view), preview = $("#preview_" + view);
            if (slot && preview) {
                preview.src = info.file_url + "?t=" + Date.now();
                slot.classList.add("filled");
            }
        });
    } catch {}
}

// ═══════ RECOMMEND TAB ═══════

function renderRecommend(c) {
    c.innerHTML = '<div class="page-header"><h2>🎯 今日推荐</h2><p>根据流行趋势为你精选搭配</p></div><div class="rec-grid" id="recGrid"><div class="loading"><div class="spinner"></div></div></div>';

    fetch(API + "/api/recommendations/daily", { headers: { Authorization: "Bearer " + S.token } })
        .then((r) => r.json())
        .then((d) => {
            if (!d.recommendations.length) { $("#recGrid").innerHTML = '<p style="text-align:center;color:var(--text3);padding:20px">暂无推荐</p>'; return; }
            let html = "";
            const icons = { dresses: "👗", upper_body: "👔", lower_body: "👖", sport: "🏃", shoes: "👟", jewelry: "💎", hats: "🎩", bags: "👜", makeup: "💄" };
            d.recommendations.forEach((rec) => {
                html += '<div class="rec-card"><div class="rec-card-img">' + (icons[rec.category] || "👚") + '</div>';
                html += '<div class="rec-card-info"><div class="rec-card-title">' + rec.title + '</div>';
                html += '<div class="rec-card-desc">' + rec.description + '</div>';
                html += '<div class="rec-card-tags">' + rec.tags.map((t) => '<span class="rec-tag">' + t + "</span>").join("") + "</div></div></div>";
            });
            $("#recGrid").innerHTML = html;
        })
        .catch(() => { $("#recGrid").innerHTML = '<p style="text-align:center;color:var(--text3);padding:20px">加载失败</p>'; });
}

// ═══════ SCENE TAB ═══════

function renderScene(c) {
    c.innerHTML = '<div class="page-header"><h2>🏞 场景切换</h2><p>看看你的穿搭在不同场景下的效果</p></div><div class="scene-grid" id="sceneGrid"><div class="loading"><div class="spinner"></div></div></div><div class="scene-preview" id="scenePreview" style="display:none"></div>';

    fetch(API + "/api/scenes")
        .then((r) => r.json())
        .then((d) => {
            let html = "";
            d.scenes.forEach((s) => {
                html += '<div class="scene-card" data-sid="' + s.id + '"><img src="' + s.file_url + '" alt="' + s.name + '"><div class="scene-label">' + s.name + "</div></div>";
            });
            $("#sceneGrid").innerHTML = html;
            $$(".scene-card").forEach((card) => {
                card.addEventListener("click", async () => {
                    const sid = card.dataset.sid;
                    $("#scenePreview").style.display = "block";
                    $("#scenePreview").innerHTML = '<div class="loading"><div class="spinner"></div><p>生成场景效果...</p></div>';
                    const r = await fetch(API + "/api/scene/tryon", {
                        method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
                        body: JSON.stringify({ scene_id: sid }),
                    });
                    const d2 = await r.json();
                    if (d2.error) { $("#scenePreview").innerHTML = '<p style="color:var(--red);text-align:center">' + d2.error + "</p>"; return; }
                    $("#scenePreview").innerHTML = '<h3 style="margin-bottom:8px">' + d2.scene_name + '</h3><img src="' + d2.file_url + '?t=' + Date.now() + '" alt="场景效果">';
                });
            });
        })
        .catch(() => { $("#sceneGrid").innerHTML = '<p style="text-align:center;color:var(--text3);padding:20px">加载失败</p>'; });
}

// ═══════ FEED TAB ═══════

function renderFeed(c) {
    c.innerHTML = `
    <div class="page-header" style="display:flex;justify-content:space-between;align-items:center">
      <div><h2>🏠 时尚社区</h2><p>看看大家的穿搭分享</p></div>
      <button class="btn-outline btn-small" id="newPost">+ 发布</button>
    </div>
    <div id="stylingSection" style="margin-bottom:14px"></div>
    <div id="feedList"><div class="loading"><div class="spinner"></div></div></div>`;

    loadFeed();
    loadStylingRequests();

    $("#newPost").addEventListener("click", () => showPostModal());
}

async function loadFeed() {
    try {
        const r = await fetch(API + "/api/feed?page=1");
        const d = await r.json();
        if (!d.posts.length) { $("#feedList").innerHTML = '<p style="text-align:center;color:var(--text3);padding:30px">还没有人分享穿搭，快来当第一个吧 ✨</p>'; return; }
        let html = "";
        d.posts.forEach((p) => {
            html += '<div class="feed-post">';
            html += '<div class="feed-post-header">';
            html += '<div class="feed-avatar">' + (p.user.avatar ? '<img src="' + p.user.avatar + '">' : "👤") + "</div>";
            html += '<div><div class="feed-nickname">' + p.user.nickname + '</div><div class="feed-time">' + p.created_at + "</div></div></div>";
            html += '<img class="feed-post-img" src="' + p.file_url + '" alt="">';
            if (p.caption) html += '<div class="feed-post-caption">' + p.caption + "</div>";
            html += '<div class="feed-post-actions">';
            html += '<button class="feed-action" data-pid="' + p.id + '" data-action="like">❤️ ' + p.likes_count + "</button>";
            html += '<button class="feed-action" data-pid="' + p.id + '" data-action="share">📤 分享</button></div>';
            html += "</div>";
        });
        $("#feedList").innerHTML = html;

        // Setup like buttons
        $$(".feed-action[data-action='like']").forEach((b) => {
            b.addEventListener("click", async () => {
                const pid = b.dataset.pid;
                const r = await fetch(API + "/api/feed/" + pid + "/like", {
                    method: "POST", headers: { Authorization: "Bearer " + S.token },
                });
                const d2 = await r.json();
                if (d2.liked !== undefined) {
                    b.classList.toggle("liked", d2.liked);
                    const cnt = parseInt(b.textContent.replace(/[^0-9]/g, "")) || 0;
                    b.textContent = "❤️ " + (d2.liked ? cnt + 1 : Math.max(0, cnt - 1));
                }
            });
        });

        // Setup share buttons
        $$(".feed-action[data-action='share']").forEach((b) => {
            b.addEventListener("click", async () => {
                const pid = b.dataset.pid;
                const r = await fetch(API + "/api/share/generate", {
                    method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token },
                    body: JSON.stringify({ post_id: pid }),
                });
                const d2 = await r.json();
                if (d2.file_url) showShareModal(d2.file_url);
                else toast("分享失败");
            });
        });
    } catch { $("#feedList").innerHTML = '<p style="text-align:center;color:var(--text3);padding:30px">加载失败</p>'; }
}

async function loadStylingRequests() {
    const ss = $("#stylingSection");
    if (!ss) return;
    try {
        const r = await fetch(API + "/api/styling/requests");
        const d = await r.json();
        if (!d.requests.length) { ss.innerHTML = ""; return; }
        let html = '<div class="card" style="padding:14px"><h3 style="font-size:.9rem;margin-bottom:8px">🎨 求帮搭</h3>';
        d.requests.slice(0, 3).forEach((req) => {
            html += '<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 0;border-bottom:1px solid var(--border)">';
            html += '<div style="flex:1"><div style="font-size:.82rem;font-weight:600">' + req.requester.nickname + '</div>';
            html += '<div style="font-size:.76rem;color:var(--text2)">' + (req.description || "求搭配建议") + "</div></div>";
            html += '<button class="btn-outline btn-small claim-styling" data-rid="' + req.id + '">帮TA搭</button>';
            html += "</div>";
        });
        html += "</div>";
        ss.innerHTML = html;

        $$(".claim-styling").forEach((b) => {
            b.addEventListener("click", async () => {
                const rid = b.dataset.rid;
                // Claim the request
                const cr = await fetch(API + "/api/styling/request/" + rid + "/claim", {
                    method: "POST", headers: { Authorization: "Bearer " + S.token },
                });
                const cd = await cr.json();
                if (cd.ok) {
                    toast("已认领！请上传你的搭配作品");
                    // Show upload modal
                    showStylingUploadModal(rid);
                } else {
                    toast(cd.error || "认领失败");
                }
            });
        });
    } catch {}
}

function showStylingUploadModal(rid) {
    let modal = $(".modal-overlay");
    if (!modal) { modal = document.createElement("div"); modal.className = "modal-overlay"; document.body.appendChild(modal); }
    modal.innerHTML = `
      <div class="modal-box">
        <h3>🎨 上传搭配作品</h3>
        <input type="file" id="stylingImage" accept="image/*" style="margin-bottom:12px;width:100%">
        <div style="display:flex;gap:8px;justify-content:flex-end">
          <button class="btn-secondary btn-small" onclick="this.closest('.modal-overlay').classList.remove('show')">取消</button>
          <button class="btn-primary btn-small" id="submitStyling">提交搭配</button>
        </div>
      </div>`;
    modal.classList.add("show");
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("show"); });
    $("#submitStyling").addEventListener("click", async () => {
        const file = $("#stylingImage").files[0];
        if (!file) { toast("请选择搭配图片"); return; }
        const fd = new FormData();
        fd.append("image", file);
        const r = await fetch(API + "/api/styling/request/" + rid + "/complete", {
            method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd,
        });
        const d = await r.json();
        if (d.ok) { toast("搭配已提交！"); modal.classList.remove("show"); loadStylingRequests(); }
        else toast(d.error || "提交失败");
    });
}


function showPostModal() {
    let modal = $(".modal-overlay");
    if (!modal) { modal = document.createElement("div"); modal.className = "modal-overlay"; document.body.appendChild(modal); }
    modal.innerHTML = `
      <div class="modal-box">
        <h3>发布穿搭</h3>
        <input type="file" id="postImage" accept="image/*" style="margin-bottom:12px;width:100%">
        <textarea id="postCaption" placeholder="说点什么..."></textarea>
        <div style="display:flex;gap:8px;justify-content:flex-end">
          <button class="btn-secondary btn-small" id="cancelPost">取消</button>
          <button class="btn-primary btn-small" id="confirmPost">发布</button>
        </div>
      </div>`;
    modal.classList.add("show");

    $("#cancelPost").addEventListener("click", () => modal.classList.remove("show"));
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("show"); });
    $("#confirmPost").addEventListener("click", async () => {
        const file = $("#postImage").files[0];
        const cap = $("#postCaption").value.trim();
        if (!file) { toast("请选择图片"); return; }
        const fd = new FormData();
        fd.append("image", file);
        fd.append("caption", cap);
        const r = await fetch(API + "/api/feed/post", { method: "POST", headers: { Authorization: "Bearer " + S.token }, body: fd });
        const d = await r.json();
        if (d.ok) { toast("发布成功！"); modal.classList.remove("show"); loadFeed(); }
        else toast(d.error || "发布失败");
    });
}

function showShareModal(url) {
    let modal = $(".modal-overlay");
    if (!modal) { modal = document.createElement("div"); modal.className = "modal-overlay"; document.body.appendChild(modal); }
    modal.innerHTML = '<div class="modal-box"><h3>📤 分享搭配</h3><img class="share-img" src="' + url + '" alt="分享图"><p style="font-size:.85rem;color:var(--text2);margin-bottom:12px">长按图片保存，分享到微信朋友圈</p><a class="btn-primary full" href="' + url + '" download="ai-tryon-share.png">⬇ 下载图片</a><button class="btn-secondary full" style="margin-top:8px" onclick="this.closest(\'.modal-overlay\').classList.remove(\'show\')">关闭</button></div>';
    modal.classList.add("show");
    modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("show"); });
}

// ═══════ BOOT ═══════

document.addEventListener("DOMContentLoaded", init);
