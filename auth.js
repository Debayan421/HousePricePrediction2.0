
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("auth-form");
  const messageBox = document.getElementById("form-message");
  const loadingScreen = document.getElementById("loading-screen");
  const loadingStatus = document.getElementById("loading-status");

  // Show/hide password
  document.querySelectorAll("[data-reveal]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.reveal);
      if (!input) return;

      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      button.textContent = showing ? "SHOW" : "HIDE";
      button.setAttribute(
        "aria-label",
        showing ? "Show password" : "Hide password"
      );
    });
  });

  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    if (!form.reportValidity()) return;

    const submitButton = form.querySelector(
      'button[type="submit"]'
    );

    const endpoint = form.dataset.endpoint;
    const mode = form.dataset.mode || "login";

    if (!endpoint) {
      if (messageBox) {
        messageBox.textContent = "Authentication endpoint is missing.";
      }
      return;
    }

    if (messageBox) {
      messageBox.textContent = "";
      messageBox.style.color = "";
    }

    if (submitButton) submitButton.disabled = true;

    const originalButtonHTML = submitButton
      ? submitButton.innerHTML
      : "";

    if (submitButton) {
      submitButton.innerHTML = "<span>Please wait...</span>";
    }

    try {
      const payload = Object.fromEntries(
        new FormData(form).entries()
      );

      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "application/json"
        },
        credentials: "same-origin",
        body: JSON.stringify(payload)
      });

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error(
          "The server returned an invalid response. Check the Flask terminal."
        );
      }

      if (!response.ok) {
        throw new Error(
          data.error ||
          data.message ||
          `Request failed (${response.status}).`
        );
      }

      // Only show the loading screen after successful authentication.
      if (mode === "login" || mode === "register") {
        if (loadingStatus) {
          loadingStatus.textContent =
            mode === "login"
              ? "AUTHENTICATION SUCCESSFUL"
              : "ACCOUNT CREATED SUCCESSFULLY";
        }

        if (loadingScreen) {
          loadingScreen.setAttribute("aria-hidden", "false");
          loadingScreen.classList.add("active");
        }
      }

      if (messageBox) {
        messageBox.textContent =
          data.message || "Request completed successfully.";
      }

      // Follow the redirect returned by Flask.
      // Follow the redirect returned by Flask.
if (data.redirect) {
  window.location.replace(data.redirect);
  return;
}

// Login and registration should return a redirect.
if (mode === "login" || mode === "register") {
  window.location.replace("/");
  return;
}

      // Forgot/reset password pages can stay on the same page.
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.innerHTML = originalButtonHTML;
      }

    } catch (error) {
      console.error("ASTRA authentication error:", error);

      if (loadingScreen) {
        loadingScreen.classList.remove("active");
        loadingScreen.setAttribute("aria-hidden", "true");
      }

      if (messageBox) {
        messageBox.textContent =
          error.message || "Unable to complete your request.";
        messageBox.style.color = "#ff7070";
      }

      if (submitButton) {
        submitButton.disabled = false;
        submitButton.innerHTML = originalButtonHTML;
      }
    }
  });
});
