let dashboard = null;
let tasks = [];
let courses = [];

const $ = id => document.getElementById(id);

const USER_ID = document.body.dataset.userId || "";
const USER_NAME = document.body.dataset.userName || "";
const FIRST_NAME = USER_NAME.split(" ")[0] || USER_NAME || "Mahasiswa";

const statusNames = [
    "Belum Dikerjakan",
    "Sedang Dikerjakan",
    "Selesai"
];

const fmt = value =>
    new Date(value + "T00:00:00").toLocaleDateString("id-ID", {
        day: "numeric",
        month: "short",
        year: "numeric"
    });

const esc = s =>
    String(s ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[c]));

const priorityClass = p =>
    p === "Tinggi" ? "high" : p === "Sedang" ? "medium" : "low";

const statusClass = s =>
    Number(s) === 2 ? "done" : Number(s) === 1 ? "doing" : "todo";

function toast(msg) {
    const el = $("toast");
    if (!el) {
        console.log(msg);
        return;
    }

    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 2500);
}

// =====================================================
// API
// =====================================================

async function api(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            ...(options.headers || {})
        }
    });

    if (response.status === 401) {
        window.location.href = "/login";
        throw new Error("Sesi berakhir. Silakan login kembali.");
    }

    const text = await response.text();
    let data = {};

    try {
        data = text ? JSON.parse(text) : {};
    } catch {
        throw new Error("Respons server bukan JSON yang valid.");
    }

    if (!response.ok) {
        throw new Error(data.error || data.message || "Terjadi kesalahan.");
    }

    return data;
}

// =====================================================
// LOAD DATA
// =====================================================

async function load() {
    try {
        dashboard = await api("/api/dashboard");
        tasks = dashboard.tasks || [];

        renderAll();

        try {
            const result = await api("/api/courses");

            courses = Array.isArray(result)
                ? result
                : result.courses || result.data || [];

            renderCourses();
            renderCourseDropdown();
        } catch (error) {
            console.error("Gagal mengambil mata kuliah:", error);
            toast("Gagal memuat mata kuliah: " + error.message);
        }

    } catch (error) {
        console.error(error);
        toast(error.message);
    }
}

function renderAll() {
    if (!dashboard) return;

    renderDashboard();
    renderTasks();
    renderPriority();
    renderStats();
    renderHistory();
    renderNotifs();
}

// =====================================================
// DASHBOARD
// =====================================================

function renderDashboard() {
    const d = dashboard;

    $("totalCount").textContent = d.total;
    $("doneCount").textContent = d.done;
    $("highCount").textContent = d.high;
    $("soonCount").textContent = d.soon;
    $("percent").textContent = d.percent + "%";

    const done = d.done;
    const doing = d.in_progress;
    const todo = d.todo;
    const total = d.total || 1;

    $("donut").style.background =
        `conic-gradient(
            #54bfc0 0 ${done / total * 100}%,
            #7566dc ${done / total * 100}% ${(done + doing) / total * 100}%,
            #ffd66b ${(done + doing) / total * 100}% 100%
        )`;

    $("progressLegend").innerHTML = [
        ["Selesai", done, "#54bfc0"],
        ["Sedang dikerjakan", doing, "#7566dc"],
        ["Belum dikerjakan", todo, "#ffd66b"]
    ].map(x => `
        <div class="legend-row">
            <i class="legend-dot" style="background:${x[2]}"></i>
            ${x[0]}
            <b>${x[1]}</b>
        </div>
    `).join("");

    $("priorityPreview").innerHTML =
        d.priorities.slice(0, 5).map(t => `
            <div class="priority-row">
                <button class="check-task"
                    title="Tandai selesai"
                    onclick="markDone(${t.id})">✓</button>

                <div class="task-main">
                    <b>${esc(t.nama)}</b>
                    <small>${esc(t.mata_kuliah)} · Deadline ${deadlineMark(t)}</small>
                </div>

                <span class="pill ${statusClass(t.status)}">
                    ${statusNames[t.status]}
                </span>

                <span class="pill ${priorityClass(t.kategori)}">
                    ${t.kategori}
                </span>
            </div>
        `).join("") || '<p class="empty">Belum ada tugas aktif.</p>';

    $("upcomingList").innerHTML =
        d.upcoming.map(t => `
            <div class="upcoming-item">
                <span class="calendar-icon">▦</span>
                <div>
                    <b>${esc(t.nama)}</b>
                    <small>${Math.max(0, t.sisa_hari)} hari lagi · ${deadlineMark(t)}</small>
                </div>
            </div>
        `).join("") || '<p class="empty">Tidak ada deadline mendatang.</p>';

    const now = new Date();
    const days = ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"];
    let strip = "";

    for (let i = 0; i < 7; i++) {
        const dt = new Date(now);
        dt.setDate(now.getDate() + i);

        strip += `
            <div class="day-chip ${i === 0 ? "selected" : ""}">
                ${days[dt.getDay()]}
                <b>${dt.getDate()}</b>
            </div>
        `;
    }

    $("weekStrip").innerHTML = strip;
}

// =====================================================
// DAFTAR TUGAS
// =====================================================

function renderTasks() {
    if (!dashboard) return;

    const q = ($("searchInput")?.value || "").toLowerCase();
    const s = $("statusFilter")?.value ?? "";

    $("taskTable").innerHTML = tasks
        .filter(t =>
            (!q || (t.nama + " " + t.mata_kuliah).toLowerCase().includes(q)) &&
            (s === "" || String(t.status) === s)
        )
        .map(t => {
            const p = dashboard.priorities.find(x => x.id === t.id)?.kategori || "—";

            return `
                <tr>
                    <td><b>${esc(t.nama)}</b></td>
                    <td>${esc(t.mata_kuliah)}</td>
                    <td>${deadlineMark(t)}</td>
                    <td>${t.kesulitan}/5</td>
                    <td>
                        ${p === "—" ? "—" : `
                            <span class="pill ${priorityClass(p)}">${p}</span>
                        `}
                    </td>
                    <td>
                        <span class="pill ${statusClass(t.status)}">
                            ${statusNames[t.status]}
                        </span>
                    </td>
                    <td>
                        <button class="table-action"
                            onclick="editTask(${t.id})">Ubah</button>
                        <button class="table-action delete"
                            onclick="deleteTask(${t.id})">Hapus</button>
                    </td>
                </tr>
            `;
        })
        .join("") || '<tr><td colspan="7">Tidak ada tugas yang cocok.</td></tr>';

    $("allCount").textContent = tasks.length;
    $("todoCount").textContent = tasks.filter(t => +t.status === 0).length;
    $("progressCount").textContent = tasks.filter(t => +t.status === 1).length;
    $("doneCount2").textContent = tasks.filter(t => +t.status === 2).length;
}

// =====================================================
// PRIORITAS
// =====================================================

function renderPriority() {
    if (!dashboard) return;

    let list = [...dashboard.priorities];

    if ($("sortPriority")?.value === "deadline") {
        list.sort((a, b) => a.deadline.localeCompare(b.deadline));
    }

    $("priorityFull").innerHTML = list.map((t, i) => `
        <article class="priority-card">
            <span class="rank">${i + 1}</span>
            <div class="priority-detail">
                <b>${esc(t.nama)}</b>
                <p>
                    ${esc(t.mata_kuliah)} · ${deadlineMark(t)}
                    · ${t.sisa_hari} hari lagi
                    · Kesulitan ${t.kesulitan}/5
                </p>
                <span class="pill ${priorityClass(t.kategori)}">
                    ${t.kategori}
                </span>
            </div>
            <div class="score">${t.skor}<small>/100</small></div>
        </article>
    `).join("") || '<article class="panel">Semua tugas sudah selesai.</article>';
}

// =====================================================
// STATISTIK
// =====================================================

function renderStats() {
    if (!dashboard) return;

    const active = dashboard.priorities;

    $("statsTotal").textContent = tasks.length;
    $("completionRate").textContent = dashboard.percent + "%";

    $("avgDifficulty").textContent =
        (tasks.length
            ? (tasks.reduce((a, t) => a + Number(t.kesulitan), 0) / tasks.length).toFixed(1)
            : "0") + "/5";

    $("avgDays").textContent =
        (active.length
            ? Math.round(active.reduce((a, t) => a + t.sisa_hari, 0) / active.length)
            : 0) + " hari";

    makeBars("statusBars",
        ["Selesai", "Sedang", "Belum"],
        [dashboard.done, dashboard.in_progress, dashboard.todo]
    );

    makeBars("difficultyBars",
        ["Mudah", "Sedang", "Sulit", "Sangat sulit"],
        [2, 3, 4, 5].map(n =>
            tasks.filter(t => Number(t.kesulitan) === n).length
        )
    );
}

function makeBars(id, labels, values) {
    const max = Math.max(...values, 1);

    $(id).innerHTML = labels.map((label, i) => `
        <div class="bar-item">
            <b>${values[i]}</b>
            <div class="bar-fill"
                style="height:${Math.max(4, values[i] / max * 125)}px">
            </div>
            <span>${label}</span>
        </div>
    `).join("");
}

// =====================================================
// RIWAYAT
// =====================================================

function renderHistory() {
    if (!dashboard) return;

    const q = ($("historySearch")?.value || "").toLowerCase();

    const done = tasks.filter(t =>
        +t.status === 2 &&
        t.nama.toLowerCase().includes(q)
    );

    $("historyTable").innerHTML = done.map(t => `
        <tr>
            <td>${esc(t.nama)}</td>
            <td>${esc(t.mata_kuliah)}</td>
            <td>${fmt(t.deadline)}</td>
            <td>${t.tanggal_selesai ? fmt(t.tanggal_selesai) : "—"}</td>
            <td><span class="pill done">Selesai</span></td>
        </tr>
    `).join("") || '<tr><td colspan="5">Belum ada riwayat tugas.</td></tr>';
}

// =====================================================
// NAVIGASI HALAMAN
// =====================================================

function showPage(name) {
    document.querySelectorAll(".page").forEach(p =>
        p.classList.add("hidden")
    );

    const page = $(name + "Page");

    if (!page) {
        console.error("Halaman tidak ditemukan:", name);
        return;
    }

    page.classList.remove("hidden");

    document.querySelectorAll(".nav-link").forEach(a =>
        a.classList.toggle("active", a.dataset.page === name)
    );

    const titles = {
        dashboard: `Halo, ${FIRST_NAME}! 👋`,
        tasks: "Daftar Tugas",
        priority: "Prioritas Tugas",
        stats: "Statistik & Analisis",
        history: "Riwayat Tugas",
        courses: "Kelola Mata Kuliah",
        settings: "Pengaturan Pengingat"
    };

    $("greeting").textContent = titles[name] || name;

    if (name === "courses") {
        loadCourses();
    }

    if (name === "settings") {
        loadSettings();
    }
}

// =====================================================
// FORM TUGAS
// =====================================================

function openModal(task = null) {
    $("taskModal").classList.remove("hidden");
    $("taskForm").reset();

    renderCourseDropdown(task?.mata_kuliah || "");

    $("taskId").value = task?.id || "";
    $("modalTitle").textContent = task ? "Ubah Tugas" : "Tambah Tugas Baru";

    $("givenDate").value =
        task?.tanggal_pemberian || new Date().toISOString().slice(0, 10);

    $("deadlineDate").value = task?.deadline || "";

    if (task) {
        $("taskName").value = task.nama;
        $("taskCourse").value = task.mata_kuliah;
        $("taskDescription").value = task.deskripsi || "";
        $("difficulty").value = task.kesulitan;
        $("taskStatus").value = task.status;
    }
}

function closeModal() {
    $("taskModal").classList.add("hidden");
}

async function markDone(id) {
    try {
        await api(`/api/tasks/${id}/done`, { method: "PATCH" });
        toast("Tugas ditandai selesai.");
        await load();
    } catch (e) {
        toast(e.message);
    }
}

function editTask(id) {
    openModal(tasks.find(t => t.id === id));
}

async function deleteTask(id) {
    if (!confirm("Yakin ingin menghapus tugas ini?")) return;

    try {
        await api(`/api/tasks/${id}`, { method: "DELETE" });
        toast("Tugas dihapus.");
        await load();
    } catch (e) {
        toast(e.message);
    }
}

// =====================================================
// KELOLA MATA KULIAH
// =====================================================

async function loadCourses() {
    try {
        const result = await api("/api/courses");

        courses = Array.isArray(result)
            ? result
            : result.courses || result.data || [];

        renderCourses();
        renderCourseDropdown();

    } catch (error) {
        console.error("Gagal memuat mata kuliah:", error);
        toast("Gagal memuat mata kuliah: " + error.message);
    }
}


function renderCourses() {
    const table = $("courseTable");

    if (!table) {
        console.warn("Elemen courseTable tidak ditemukan.");
        return;
    }

    table.innerHTML = courses.map((course, index) => `
        <tr>
            <td>${index + 1}</td>
            <td>${esc(course.nama)}</td>
            <td>
                <button class="table-action"
                    onclick="editCourse(${course.id})">
                    Ubah
                </button>

                <button class="table-action delete"
                    onclick="deleteCourse(${course.id})">
                    Hapus
                </button>
            </td>
        </tr>
    `).join("") || `
        <tr>
            <td colspan="3">Belum ada mata kuliah.</td>
        </tr>
    `;
}

function renderCourseDropdown(selected = "") {
    const select = $("taskCourse");

    if (!select) return;

    select.innerHTML = `
        <option value="">Pilih Mata Kuliah</option>
        ${courses.map(course => `
            <option value="${esc(course.nama)}">
                ${esc(course.nama)}
            </option>
        `).join("")}
    `;

    if (selected) {
        select.value = selected;
    }
}

function openCourseModal(course = null) {
    const modal = $("courseModal");
    const form = $("courseForm");

    if (!modal || !form) {
        console.error("Modal mata kuliah tidak ditemukan.");
        return;
    }

    form.reset();

    $("courseId").value = course?.id || "";
    $("courseName").value = course?.nama || "";

    $("courseModalTitle").textContent =
        course ? "Ubah Mata Kuliah" : "Tambah Mata Kuliah";

    modal.classList.remove("hidden");
}

function closeCourseModal() {
    $("courseModal")?.classList.add("hidden");
}

function editCourse(id) {
    const course = courses.find(c => Number(c.id) === Number(id));

    if (!course) {
        toast("Mata kuliah tidak ditemukan.");
        return;
    }

    openCourseModal(course);
}

async function deleteCourse(id) {
    const course = courses.find(c => Number(c.id) === Number(id));

    if (!course) return;

    if (!confirm(`Yakin ingin menghapus mata kuliah "${course.nama}"?`)) {
        return;
    }

    try {
        await api(`/api/courses/${id}`, {
            method: "DELETE"
        });

        toast("Mata kuliah berhasil dihapus.");

        await loadCourses();

    } catch (error) {
        toast(error.message);
    }
}

// Simpan tambah dan edit mata kuliah
$("courseForm")?.addEventListener("submit", async e => {
    e.preventDefault();

    const id = $("courseId").value;
    const nama = $("courseName").value.trim();

    if (!nama) {
        toast("Nama mata kuliah wajib diisi.");
        return;
    }

    try {
        await api(
            id ? `/api/courses/${id}` : "/api/courses",
            {
                method: id ? "PUT" : "POST",
                body: JSON.stringify({ nama })
            }
        );

        closeCourseModal();

        toast(
            id
                ? "Mata kuliah berhasil diperbarui."
                : "Mata kuliah berhasil ditambahkan."
        );

        await loadCourses();

        if (dashboard) {
            await load();
        }

    } catch (error) {
        toast(error.message);
    }
});

// =====================================================
// EVENT FORM TUGAS
// =====================================================

$("taskForm")?.addEventListener("submit", async e => {
    e.preventDefault();

    const id = $("taskId").value;

    const data = {
        nama: $("taskName").value.trim(),
        mata_kuliah: $("taskCourse").value,
        deskripsi: $("taskDescription").value,
        tanggal_pemberian: $("givenDate").value,
        deadline: $("deadlineDate").value,
        kesulitan: Number($("difficulty").value),
        status: Number($("taskStatus").value)
    };

    if (data.deadline < data.tanggal_pemberian) {
        toast("Deadline tidak boleh sebelum tanggal pemberian.");
        return;
    }

    try {
        await api(
            id ? `/api/tasks/${id}` : "/api/tasks",
            {
                method: id ? "PUT" : "POST",
                body: JSON.stringify(data)
            }
        );

        closeModal();
        toast("Data tugas berhasil disimpan.");

        await load();
        showPage("tasks");

    } catch (error) {
        toast(error.message);
    }
});

// =====================================================
// EVENT TOMBOL DAN NAVIGASI
// =====================================================

document.addEventListener("click", e => {
    const nav = e.target.closest("[data-page]");

    if (nav) {
        e.preventDefault();
        showPage(nav.dataset.page);
    }

    const add = e.target.closest('[data-action="add"]');

    if (add) {
        openModal();
    }
});

$("closeModal")?.addEventListener("click", closeModal);
$("cancelModal")?.addEventListener("click", closeModal);

$("taskModal")?.addEventListener("click", e => {
    if (e.target === $("taskModal")) closeModal();
});

$("closeCourseModal")?.addEventListener("click", closeCourseModal);
$("cancelCourseModal")?.addEventListener("click", closeCourseModal);

$("courseModal")?.addEventListener("click", e => {
    if (e.target === $("courseModal")) closeCourseModal();
});

$("searchInput")?.addEventListener("input", renderTasks);
$("statusFilter")?.addEventListener("change", renderTasks);
$("historySearch")?.addEventListener("input", renderHistory);
$("sortPriority")?.addEventListener("change", renderPriority);

// Agar fungsi bisa dipanggil dari onclick di HTML
window.openCourseModal = openCourseModal;
window.closeCourseModal = closeCourseModal;
window.editCourse = editCourse;
window.deleteCourse = deleteCourse;

window.openModal = openModal;
window.closeModal = closeModal;
window.editTask = editTask;
window.deleteTask = deleteTask;
window.markDone = markDone;
window.showPage = showPage;

// =====================================================
// WEB PUSH
// =====================================================

if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js")
        .catch(e => console.warn("SW gagal:", e));
}

function urlBase64ToUint8Array(b64) {
    const pad = "=".repeat((4 - b64.length % 4) % 4);

    const raw = atob(
        (b64 + pad).replace(/-/g, "+").replace(/_/g, "/")
    );

    return Uint8Array.from(
        [...raw].map(c => c.charCodeAt(0))
    );
}

async function enablePush() {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
        toast("Browser ini tidak mendukung Web Push.");
        return;
    }

    if (Notification.permission === "denied") {
        toast("Notifikasi diblokir. Aktifkan lewat ikon gembok di address bar.");
        return;
    }

    try {
        const perm = Notification.permission === "granted"
            ? "granted"
            : await Notification.requestPermission();

        if (perm !== "granted") {
            toast("Izin notifikasi ditolak.");
            return;
        }

        const reg = await navigator.serviceWorker.ready;
        const { key } = await api("/api/push/public-key");

        let sub = await reg.pushManager.getSubscription();

        if (!sub) {
            sub = await reg.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: urlBase64ToUint8Array(key)
            });
        }

        await api("/api/push/subscribe", {
            method: "POST",
            body: JSON.stringify(sub)
        });

        localStorage.setItem("pushOn", USER_ID);

        toast("Web Push aktif. Notifikasi deadline akan dikirim dari server.");

    } catch (e) {
        toast("Gagal mengaktifkan push: " + e.message);
    }
}

// =====================================================
// NOTIFIKASI
// =====================================================

function notifItems() {
    return (dashboard?.priorities || [])
        .filter(t => t.sisa_hari <= 3)
        .sort((a, b) => a.sisa_hari - b.sisa_hari);
}

function renderNotifs() {
    if (!$("notifBadge")) return;

    const items = notifItems();

    $("notifBadge").textContent = items.length;

    $("notifBadge").classList.toggle(
        "hidden",
        items.length === 0
    );

    $("notifList").innerHTML = items.map(t => {
        const label = t.sisa_hari < 0
            ? `Terlambat ${-t.sisa_hari} hari`
            : t.sisa_hari === 0
                ? "Deadline hari ini"
                : t.sisa_hari === 1
                    ? "Deadline besok"
                    : `${t.sisa_hari} hari lagi`;

        return `
            <div class="notif-item ${t.sisa_hari <= 0 ? "late" : "soon"}">
                <span class="notif-dot"></span>
                <div>
                    <b>${esc(t.nama)}</b>
                    <small>${esc(t.mata_kuliah)} &middot; ${label}</small>
                </div>
            </div>
        `;
    }).join("") || `
        <p class="notif-empty">
            Tidak ada deadline mendesak. 🎉
        </p>
    `;

    updatePushButton();
}

function updatePushButton() {
    if (!$("pushToggleBtn")) return;

    const on =
        ("Notification" in window) &&
        Notification.permission === "granted" &&
        localStorage.getItem("pushOn") === USER_ID;

    $("pushToggleBtn").textContent = on
        ? "Push aktif ✓"
        : "Aktifkan push";

    $("pushToggleBtn").disabled = on;
}

$("notifyBtn")?.addEventListener("click", e => {
    e.stopPropagation();

    const hidden = $("notifPanel").classList.toggle("hidden");

    $("notifyBtn").setAttribute(
        "aria-expanded",
        String(!hidden)
    );
});

document.addEventListener("click", e => {
    if (!e.target.closest(".notif-wrap")) {
        $("notifPanel")?.classList.add("hidden");
    }
});

$("pushToggleBtn")?.addEventListener("click", async () => {
    await enablePush();
    updatePushButton();
});

// =====================================================
// MULAI APLIKASI
// =====================================================

load();

// =====================================================
// PENGATURAN PENGINGAT
// =====================================================

async function loadSettings() {
    try {
        const cfg = await api("/api/settings");

        $("setEnabled").checked = !!cfg.enabled;
        $("setEmail").value = cfg.email || "";
        $("setDays").value = cfg.days_before;
        $("setEvery").value = cfg.every;
        $("setUnit").value = cfg.unit;
    } catch (error) {
        toast(error.message);
    }
}

$("settingsForm")?.addEventListener("submit", async e => {
    e.preventDefault();

    try {
        await api("/api/settings", {
            method: "PUT",
            body: JSON.stringify({
                enabled: $("setEnabled").checked,
                email: $("setEmail").value,
                days_before: Number($("setDays").value),
                every: Number($("setEvery").value),
                unit: $("setUnit").value
            })
        });

        toast("Pengaturan disimpan.");
    } catch (error) {
        toast(error.message);
    }
});

$("testEmail")?.addEventListener("click", async () => {
    try {
        await api("/api/email/test", { method: "POST" });
        toast("Email tes terkirim.");
    } catch (error) {
        toast(error.message);
    }
});

$("testPush")?.addEventListener("click", async () => {
    try {
        const result = await api("/api/push/test", { method: "POST" });

        toast(
            result.sent
                ? "Push tes dikirim."
                : "Belum ada perangkat yang aktif. Tekan \"Aktifkan push\" di ikon lonceng dulu."
        );
    } catch (error) {
        toast(error.message);
    }
});

// =====================================================
// LOGOUT
// =====================================================

$("logoutBtn")?.addEventListener("click", async () => {
    try {
        // Lepas langganan push perangkat ini dari akun, supaya
        // pengingat akun ini tidak muncul di browser orang berikutnya.
        if ("serviceWorker" in navigator) {
            const reg = await navigator.serviceWorker.getRegistration();
            const sub = await reg?.pushManager.getSubscription();

            if (sub) {
                await api("/api/push/unsubscribe", {
                    method: "POST",
                    body: JSON.stringify({ endpoint: sub.endpoint })
                });
                await sub.unsubscribe();
            }
        }
    } catch (error) {
        console.warn("Gagal melepas push:", error);
    }

    try {
        await api("/api/auth/logout", { method: "POST" });
    } catch (error) {
        console.warn(error);
    }

    localStorage.removeItem("pushOn");
    window.location.href = "/login";
});

// Highlight deadline: merah <=2 hari, kuning 3-5 hari, hijau 6+ hari (tugas selesai tanpa warna)
function deadlineMark(t) {
    const d = new Date(t.deadline + "T00:00:00");
    const now = new Date(); now.setHours(0, 0, 0, 0);
    const days = Math.round((d - now) / 86400000);
    const level = Number(t.status) === 2 ? "" : days <= 2 ? "dl-late" : days <= 5 ? "dl-soon" : "dl-ok";
    return `<mark class="dl ${level}">${fmt(t.deadline)}</mark>`;
}