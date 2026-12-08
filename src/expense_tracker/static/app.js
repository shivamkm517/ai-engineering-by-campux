const TOKEN_STORAGE_KEY = "expense_tracker_access_token";

const apiStatusEl = document.getElementById("api-status");
const authSectionEl = document.getElementById("auth-section");
const dashboardSectionEl = document.getElementById("dashboard-section");
const authFeedbackEl = document.getElementById("auth-feedback");

const tabLoginEl = document.getElementById("tab-login");
const tabRegisterEl = document.getElementById("tab-register");
const loginFormEl = document.getElementById("login-form");
const registerFormEl = document.getElementById("register-form");
const loginSubmitEl = document.getElementById("login-submit");
const registerSubmitEl = document.getElementById("register-submit");
const logoutBtnEl = document.getElementById("logout-btn");

const profileUsernameEl = document.getElementById("profile-username");
const profileEmailEl = document.getElementById("profile-email");
const profileIdEl = document.getElementById("profile-id");
const profileStatusEl = document.getElementById("profile-status");
const profileCreatedEl = document.getElementById("profile-created");

function getToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

function setToken(token) {
  localStorage.setItem(TOKEN_STORAGE_KEY, token);
}

function clearToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

function showFeedback(message, type) {
  authFeedbackEl.textContent = message;
  authFeedbackEl.className = `feedback ${type}`;
}

function clearFeedback() {
  authFeedbackEl.textContent = "";
  authFeedbackEl.className = "feedback hidden";
}

function switchTab(mode) {
  const isLogin = mode === "login";
  tabLoginEl.classList.toggle("active", isLogin);
  tabLoginEl.setAttribute("aria-selected", String(isLogin));
  tabRegisterEl.classList.toggle("active", !isLogin);
  tabRegisterEl.setAttribute("aria-selected", String(!isLogin));
  loginFormEl.classList.toggle("hidden", !isLogin);
  registerFormEl.classList.toggle("hidden", isLogin);
}

function extractErrorMessage(payload, fallback) {
  if (!payload || typeof payload !== "object") {
    return fallback;
  }
  if (typeof payload.detail === "string") {
    return payload.detail;
  }
  if (Array.isArray(payload.detail) && payload.detail.length > 0) {
    const first = payload.detail[0];
    if (first && typeof first.msg === "string") {
      return first.msg;
    }
  }
  return fallback;
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const message = extractErrorMessage(
      data,
      `Request failed with status ${response.status}`,
    );
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return data;
}

function renderDashboard(user) {
  profileUsernameEl.textContent = user.username;
  profileEmailEl.textContent = user.email;
  profileIdEl.textContent = String(user.id);
  profileStatusEl.textContent = user.is_active ? "Active" : "Inactive";
  profileCreatedEl.textContent = new Date(user.created_at).toLocaleString();

  authSectionEl.classList.add("hidden");
  dashboardSectionEl.classList.remove("hidden");
}

function renderAuthView() {
  dashboardSectionEl.classList.add("hidden");
  authSectionEl.classList.remove("hidden");
}

async function fetchCurrentUser(token) {
  return requestJson("/auth/me", {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
}

async function checkApiHealth() {
  try {
    const data = await requestJson("/health");
    if (data && data.status === "ok") {
      apiStatusEl.textContent = "API Online";
      apiStatusEl.className = "status-pill online";
      return;
    }
  } catch {
    // Handled below
  }
  apiStatusEl.textContent = "API Offline";
  apiStatusEl.className = "status-pill offline";
}

async function restoreSession() {
  const token = getToken();
  if (!token) {
    renderAuthView();
    return;
  }

  try {
    const user = await fetchCurrentUser(token);
    renderDashboard(user);
  } catch {
    clearToken();
    renderAuthView();
  }
}

tabLoginEl.addEventListener("click", () => {
  clearFeedback();
  switchTab("login");
});

tabRegisterEl.addEventListener("click", () => {
  clearFeedback();
  switchTab("register");
});

loginFormEl.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFeedback();

  if (!loginFormEl.reportValidity()) {
    return;
  }

  const formData = new FormData(loginFormEl);
  const payload = {
    email: String(formData.get("email") || "").trim(),
    password: String(formData.get("password") || ""),
  };

  loginSubmitEl.disabled = true;
  loginSubmitEl.textContent = "Signing in...";

  try {
    const tokenData = await requestJson("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    setToken(tokenData.access_token);
    const user = await fetchCurrentUser(tokenData.access_token);
    loginFormEl.reset();
    renderDashboard(user);
  } catch (error) {
    clearToken();
    showFeedback(error.message || "Failed to sign in.", "error");
  } finally {
    loginSubmitEl.disabled = false;
    loginSubmitEl.textContent = "Sign In";
  }
});

registerFormEl.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearFeedback();

  if (!registerFormEl.reportValidity()) {
    return;
  }

  const formData = new FormData(registerFormEl);
  const payload = {
    username: String(formData.get("username") || "").trim(),
    email: String(formData.get("email") || "").trim(),
    password: String(formData.get("password") || ""),
  };

  registerSubmitEl.disabled = true;
  registerSubmitEl.textContent = "Creating account...";

  try {
    const createdUser = await requestJson("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    registerFormEl.reset();
    switchTab("login");
    document.getElementById("login-email").value = createdUser.email;
    showFeedback(
      `Account created for ${createdUser.username}. Sign in to continue.`,
      "success",
    );
  } catch (error) {
    showFeedback(error.message || "Failed to create account.", "error");
  } finally {
    registerSubmitEl.disabled = false;
    registerSubmitEl.textContent = "Create Account";
  }
});

logoutBtnEl.addEventListener("click", () => {
  clearToken();
  renderAuthView();
  switchTab("login");
  showFeedback("You have been signed out.", "success");
});

document.addEventListener("DOMContentLoaded", () => {
  checkApiHealth();
  restoreSession();
});
