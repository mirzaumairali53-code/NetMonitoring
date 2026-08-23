/* NetMonitor API client - token handling + consistent error surfacing. */
"use strict";

const API = (() => {
  const TOKEN_KEY = "nm_token";
  const USER_KEY = "nm_user";

  function token() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function saveSession(tokenStr, user) {
    localStorage.setItem(TOKEN_KEY, tokenStr);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }

  function currentUser() {
    try {
      return JSON.parse(localStorage.getItem(USER_KEY) || "null");
    } catch {
      return null;
    }
  }

  function clearSession() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function request(method, path, body, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (token()) headers["Authorization"] = `Bearer ${token()}`;
    if (body !== undefined && body !== null) headers["Content-Type"] = "application/json";

    let response;
    try {
      response = await fetch(path, {
        method,
        headers,
        body: body !== undefined && body !== null ? JSON.stringify(body) : undefined,
      });
    } catch (err) {
      throw new ApiError(0, "Cannot reach the NetMonitor server. Check your connection.");
    }

    if (response.status === 401 && !opts.skipAuthRedirect) {
      clearSession();
      window.location.href = "/index.html";
      throw new ApiError(401, "Session expired. Please sign in again.");
    }

    let data = null;
    const text = await response.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = { detail: text };
      }
    }

    if (!response.ok) {
      const message =
        (data && (data.detail || data.message)) ||
        `Request failed (${response.status})`;
      throw new ApiError(response.status, message);
    }
    return data;
  }

  class ApiError extends Error {
    constructor(status, message) {
      super(message);
      this.status = status;
    }
  }

  return {
    get: (path, opts) => request("GET", path, null, opts),
    post: (path, body, opts) => request("POST", path, body, opts),
    put: (path, body, opts) => request("PUT", path, body, opts),
    del: (path, opts) => request("DELETE", path, null, opts),
    token,
    saveSession,
    clearSession,
    currentUser,
    ApiError,
  };
})();
