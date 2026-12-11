const $ = id => document.getElementById(id);

function showTab(name) {
    const isLogin = name === "login";

    $("loginForm").classList.toggle("hidden", !isLogin);
    $("registerForm").classList.toggle("hidden", isLogin);
    $("tabLogin").classList.toggle("active", isLogin);
    $("tabRegister").classList.toggle("active", !isLogin);

    showError("");
    (isLogin ? $("loginEmail") : $("regName")).focus();
}

function showError(message) {
    const el = $("authError");
    el.textContent = message;
    el.classList.toggle("hidden", !message);
}

async function submitAuth(url, payload, button) {
    showError("");
    button.disabled = true;

    try {
        const response = await fetch(url, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-Requested-With": "XMLHttpRequest"
            },
            body: JSON.stringify(payload)
        });

        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            throw new Error(data.error || "Terjadi kesalahan. Coba lagi.");
        }

        window.location.href = "/";
    } catch (error) {
        showError(error.message);
        button.disabled = false;
    }
}

$("tabLogin").addEventListener("click", () => showTab("login"));
$("tabRegister").addEventListener("click", () => showTab("register"));

$("loginForm").addEventListener("submit", e => {
    e.preventDefault();

    submitAuth("/api/auth/login", {
        email: $("loginEmail").value,
        password: $("loginPassword").value
    }, e.submitter || e.target.querySelector("button[type=submit]"));
});

$("registerForm").addEventListener("submit", e => {
    e.preventDefault();

    submitAuth("/api/auth/register", {
        nama: $("regName").value,
        email: $("regEmail").value,
        password: $("regPassword").value
    }, e.submitter || e.target.querySelector("button[type=submit]"));
});
