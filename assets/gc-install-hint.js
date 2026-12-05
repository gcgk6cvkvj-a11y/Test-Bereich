(() => {
  "use strict";
  const hint = document.getElementById("gcInstallHint");
  if (!hint) return;
  const dismiss = document.getElementById("gcInstallDismiss");
  const nativeButton = document.getElementById("gcInstallNative");
  const guide = document.getElementById("gcInstallGuide");
  const iosGuide = document.getElementById("gcInstallIOS");
  const androidGuide = document.getElementById("gcInstallAndroid");
  const agent = navigator.userAgent || "";
  const ios = /iPhone|iPad|iPod/i.test(agent)
    || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const android = navigator.userAgentData?.platform === "Android" || /Android/i.test(agent);
  const installed = () => navigator.standalone === true
    || ["standalone", "minimal-ui", "fullscreen", "window-controls-overlay"].some(mode =>
      window.matchMedia("(display-mode: " + mode + ")").matches
    );
  // Don't insert an unrelated banner into signup, reset or address-confirmation callbacks.
  if ((!ios && !android) || installed() || new URLSearchParams(location.search).has("auth")) return;

  // Separate same-origin Apps when they are served from different subdirectories.
  const appPath = new URL("./", location.href).pathname;
  const key = "gleiscampus:install-hint:v1:" + appPath;
  const readSeen = type => {
    try { return window[type].getItem(key) === "1"; }
    catch { return false; }
  };
  if (readSeen("localStorage") || readSeen("sessionStorage")) return;
  function rememberSeen() {
    for (const type of ["localStorage", "sessionStorage"]) {
      try { window[type].setItem(key, "1"); return; }
      catch { /* Continue without persistent storage if unavailable. */ }
    }
  }

  let pendingInstall = null;
  let closed = false;
  function closeHint(restoreFocus = false) {
    closed = true;
    pendingInstall = null;
    hint.hidden = true;
    if (restoreFocus) {
      // Return keyboard focus to the app, not to the start of the document.
      const next = Array.from(document.querySelectorAll("#authPanel :is(input, button), #appMain button"))
        .find(control => !control.disabled && control.getClientRects().length > 0);
      next?.focus({preventScroll: true});
    }
  }
  dismiss.addEventListener("click", () => closeHint(true));
  window.addEventListener("appinstalled", () => closeHint());
  if (android) {
    window.addEventListener("beforeinstallprompt", event => {
      if (closed || installed() || typeof event.prompt !== "function") return;
      event.preventDefault();
      pendingInstall = event;
      nativeButton.hidden = false;
    });
  }
  nativeButton.addEventListener("click", async () => {
    if (!pendingInstall || closed || installed()) return;
    const event = pendingInstall;
    pendingInstall = null;
    nativeButton.disabled = true;
    try {
      const result = await event.prompt();
      const choice = result?.outcome ? result : await event.userChoice;
      if (choice?.outcome === "accepted") closeHint();
      else if (!closed) guide.open = true;
    } catch {
      if (!closed) guide.open = true;
    } finally {
      nativeButton.hidden = !pendingInstall;
      nativeButton.disabled = false;
      if (!closed && nativeButton.hidden) guide.querySelector("summary")?.focus({preventScroll: true});
    }
  });
  // Recheck on restore so a second open tab doesn't keep showing an outdated hint.
  window.addEventListener("pageshow", event => {
    if (installed() || (event.persisted && (readSeen("localStorage") || readSeen("sessionStorage")))) closeHint();
  });
  window.addEventListener("storage", event => {
    if (event.key === key && event.newValue === "1") closeHint();
  });
  iosGuide.hidden = !ios;
  androidGuide.hidden = !android;
  hint.hidden = false;
  rememberSeen();
})();
