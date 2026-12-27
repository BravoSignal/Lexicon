import { useEffect, useState } from "react";
import Toggle from "./Toggle.jsx";
import { getOverlay, setOverlayEnabled } from "./api.js";

export default function OverlaySetting() {
  const [overlay, setOverlay] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.resolve()
      .then(() => getOverlay())
      .then(setOverlay)
      .catch(() => setOverlay(null));
  }, []);

  if (!overlay?.supported) return null;

  async function change() {
    setError("");
    try {
      setOverlay(await setOverlayEnabled(!overlay.enabled));
    } catch {
      setError("Die Einstellung konnte nicht gespeichert werden.");
    }
  }

  return (
    <div className="mb-4 font-sans text-xs">
      <div className="flex items-center justify-between gap-3">
        <span>
          <strong>In allen Windows-Programmen korrigieren</strong>
          <br />
          <span className="text-muted">
            Rote Linien und Knopf auch außerhalb von Lexicon. Passwortfelder
            werden nie gelesen.
          </span>
        </span>
        <Toggle
          checked={overlay.enabled}
          onChange={change}
          label="Windows-Korrektur"
        />
      </div>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
