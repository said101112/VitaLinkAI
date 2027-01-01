"use strict";
const form = document.getElementById("login-form");
const username = document.getElementById("username");
const password = document.getElementById("password");
const toggle = document.getElementById("toggle-password");
const status = document.getElementById("login-status");
const submit = document.getElementById("submit");

toggle.addEventListener("click", () => {
  const visible = password.type === "password";
  password.type = visible ? "text" : "password";
  toggle.textContent = visible ? "Masquer" : "Afficher";
  toggle.setAttribute("aria-pressed", String(visible));
  toggle.setAttribute("aria-label", visible ? "Masquer la clé d’accès" : "Afficher la clé d’accès");
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  submit.disabled = true;
  status.hidden = true;
  status.textContent = "";
  try {
    const response = await fetch("/auth/login", {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({username: username.value.trim(), password: password.value}),
    });
    if (response.status === 204) {
      password.value = "";
      location.replace("/");
      return;
    }
    status.textContent = response.status === 429
      ? "Trop de tentatives. Patientez quelques instants."
      : response.status === 401 || response.status === 403
        ? "Identifiant ou clé d’accès incorrect."
        : "Le service local est indisponible. Réessayez.";
  } catch {
    status.textContent = "Connexion au serveur local impossible.";
  } finally {
    password.value = "";
    password.type = "password";
    toggle.textContent = "Afficher";
    toggle.setAttribute("aria-pressed", "false");
    toggle.setAttribute("aria-label", "Afficher la clé d’accès");
    status.hidden = !status.textContent;
    submit.disabled = false;
  }
});
