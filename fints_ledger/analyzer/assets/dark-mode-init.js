/* Always set data-bs-theme to "light" or "dark" (Bootstrap + app.css). Auto follows OS. */
(function () {
  var KEY = "fints-ledger-bs-theme";

  function getStored() {
    try {
      return localStorage.getItem(KEY);
    } catch (e) {
      return null;
    }
  }

  function applyTheme() {
    var s = getStored();
    if (s === "dark") {
      document.documentElement.setAttribute("data-bs-theme", "dark");
      return;
    }
    if (s === "light") {
      document.documentElement.setAttribute("data-bs-theme", "light");
      return;
    }
    var dark =
      window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.setAttribute("data-bs-theme", dark ? "dark" : "light");
  }

  applyTheme();

  if (window.matchMedia) {
    window
      .matchMedia("(prefers-color-scheme: dark)")
      .addEventListener("change", function () {
        var s = getStored();
        if (s === "dark" || s === "light") {
          return;
        }
        applyTheme();
      });
  }

  window.FintsLedgerTheme = {
    toggle: function () {
      var cur = document.documentElement.getAttribute("data-bs-theme");
      try {
        if (cur === "dark") {
          localStorage.setItem(KEY, "light");
          document.documentElement.setAttribute("data-bs-theme", "light");
        } else {
          localStorage.setItem(KEY, "dark");
          document.documentElement.setAttribute("data-bs-theme", "dark");
        }
      } catch (e) {
        if (cur === "dark") {
          document.documentElement.setAttribute("data-bs-theme", "light");
        } else {
          document.documentElement.setAttribute("data-bs-theme", "dark");
        }
      }
    },
  };
})();
