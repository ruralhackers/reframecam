/* Host form — time trap. The server signs the moment it hands out a token and
   accepts it from 3 seconds to 2 hours old, so:
   - fetch one on load and keep it in the hidden field
   - renew it hourly, and on return to a tab that slept past that
   - if the visitor submits before the token is 3 seconds old, wait it out */

(function () {
  const field = document.getElementById("host-token");
  if (!field) return;
  const form = field.form;
  const button = form.querySelector('[type="submit"]');
  const MIN_AGE_MS = 3000 + 250;
  const RENEW_MS = 60 * 60 * 1000;
  let receivedAt = 0;

  async function renew() {
    try {
      const res = await fetch("/api/form-token", { cache: "no-store" });
      if (!res.ok) return;
      const { token } = await res.json();
      if (!token) return;
      field.value = token;
      receivedAt = Date.now();
    } catch {
      // Keep the current one; the server explains if it won't do.
    }
  }

  function isStale() {
    return Date.now() - receivedAt > RENEW_MS;
  }

  let pending = renew();
  setInterval(() => {
    pending = renew();
  }, RENEW_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && isStale()) pending = renew();
  });
  // Coming back with the Back button can restore the page as it was left.
  window.addEventListener("pageshow", () => {
    button.disabled = false;
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    button.disabled = true;
    await pending;
    if (isStale()) await renew();
    const wait = receivedAt ? receivedAt + MIN_AGE_MS - Date.now() : 0;
    if (wait > 0) await new Promise((done) => setTimeout(done, wait));
    form.submit();
  });
})();
