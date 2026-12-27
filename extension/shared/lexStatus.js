// Shared Lex status contract for the content script and popup.

(function (global) {
  "use strict";

  const LEX_STATUS = Object.freeze({
    IDLE: "idle",
    CHECKING: "checking",
    DISABLED: "disabled",
    NO_CONNECTION: "no-connection",
    ISSUES: "issues",
    ALL_CLEAR: "all-clear",
    ERROR: "error",
  });

  const META = Object.freeze({
    [LEX_STATUS.IDLE]: {
      icon: "lex-idle.svg",
      label: "Lex ist bereit.",
      ariaLabel: "Lex ist bereit.",
    },
    [LEX_STATUS.CHECKING]: {
      icon: "lex-checking.svg",
      label: "Ich prüfe…",
      ariaLabel: "Lex prüft.",
      busy: true,
    },
    [LEX_STATUS.DISABLED]: {
      icon: "lex-disabled.svg",
      label: "Ich pausiere.",
      ariaLabel: "Lex pausiert oder ist nicht eingerichtet.",
    },
    [LEX_STATUS.NO_CONNECTION]: {
      icon: "lex-no-connection.svg",
      label: "Ich erreiche die lokale Engine nicht.",
      ariaLabel: "Lex erreicht die lokale Engine nicht.",
    },
    [LEX_STATUS.ISSUES]: {
      icon: "lex-issues.svg",
      label: "Ich habe Fehler gefunden.",
      ariaLabel: "Lex hat Fehler gefunden.",
    },
    [LEX_STATUS.ALL_CLEAR]: {
      icon: "lex-all-clear.svg",
      label: "Alles gut.",
      ariaLabel: "Lex hat keine Fehler gefunden.",
    },
    [LEX_STATUS.ERROR]: {
      icon: "lex-error.svg",
      label: "Etwas ist schiefgelaufen.",
      ariaLabel: "Ein Vorgang ist fehlgeschlagen.",
    },
  });

  function metaFor(status) {
    return META[status] || META[LEX_STATUS.IDLE];
  }

  function resolveLexStatus({
    checking = false,
    matches = [],
    offline = false,
    noConnection = false,
    disabled = false,
    notConfigured = false,
    aiBusy = false,
    error = "",
    operationError = false,
  } = {}) {
    if (operationError || error) return LEX_STATUS.ERROR;
    if (offline || noConnection) return LEX_STATUS.NO_CONNECTION;
    if (disabled || notConfigured) return LEX_STATUS.DISABLED;
    if (checking || aiBusy) return LEX_STATUS.CHECKING;
    if (Array.isArray(matches) && matches.length > 0) {
      return LEX_STATUS.ISSUES;
    }
    if (Array.isArray(matches)) return LEX_STATUS.ALL_CLEAR;
    return LEX_STATUS.IDLE;
  }

  function messageFor(
    status,
    { issueCount = 0, aiBusy = false, selected = false } = {},
  ) {
    switch (status) {
      case LEX_STATUS.CHECKING:
        return aiBusy || selected
          ? "Ich bearbeite deine Auswahl…"
          : "Ich prüfe…";
      case LEX_STATUS.ISSUES:
        return `Ich habe ${issueCount} Fehler gefunden.`;
      case LEX_STATUS.DISABLED:
        return "Ich pausiere.";
      case LEX_STATUS.NO_CONNECTION:
        return "Ich erreiche die lokale Engine nicht.";
      case LEX_STATUS.ALL_CLEAR:
        return "Alles gut.";
      case LEX_STATUS.ERROR:
        return "Etwas ist schiefgelaufen.";
      default:
        return "Lex ist bereit.";
    }
  }

  function iconUrl(status) {
    const filename = metaFor(status).icon;
    try {
      const runtime = global.browser?.runtime;
      if (runtime && typeof runtime.getURL === "function") {
        return runtime.getURL(`icons/${filename}`);
      }
    } catch {
      // The fallback is useful in tests and during local script inspection.
    }
    return `icons/${filename}`;
  }

  global.__lexiconLexStatus = Object.freeze({
    LEX_STATUS,
    META,
    metaFor,
    resolveLexStatus,
    messageFor,
    iconUrl,
  });
})(globalThis);
