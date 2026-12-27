import { useCallback, useEffect, useState } from "react";
import {
  addCustomModel,
  cancelModelDownload,
  deleteModel,
  downloadModel,
  getAiStatus,
  getModelCatalog,
  getModelStatus,
  setAiPreference,
} from "./api.js";

const NOT_MEASURED = "noch nicht gemessen";
const BUTTON =
  "rounded border border-current px-2 py-1 text-xs disabled:opacity-50";

export default function ModelCatalog() {
  const [catalog, setCatalog] = useState(null);
  const [busy, setBusy] = useState(null); // { key, percent }
  const [active, setActive] = useState(null);
  const [path, setPath] = useState("");
  const [error, setError] = useState("");

  const reload = useCallback(
    () =>
      Promise.resolve()
        .then(() => getModelCatalog())
        .then((data) => setCatalog(Array.isArray(data?.models) ? data : null))
        .catch(() => setError("Die Modellliste ist nicht erreichbar.")),
    []
  );

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    if (!busy?.key) return undefined;
    const timer = setInterval(async () => {
      const status = await getModelStatus(busy.key).catch(() => null);
      if (!status?.bytes_total) return;
      const percent = Math.floor(
        (100 * status.bytes_done) / status.bytes_total
      );
      setBusy((current) => (current ? { ...current, percent } : current));
    }, 1000);
    return () => clearInterval(timer);
  }, [busy?.key]);

  async function run(action, message) {
    setError("");
    try {
      await action();
    } catch {
      setError(message);
    }
    await reload();
  }

  async function download(key) {
    setBusy({ key, percent: 0 });
    await run(() => downloadModel(key), "Der Download ist fehlgeschlagen.");
    setBusy(null);
  }

  if (!catalog) {
    return error ? <p className="mb-3 text-xs">{error}</p> : null;
  }

  return (
    <div className="mb-4 font-sans text-xs">
      <p className="mb-2 font-semibold">Alle Modelle</p>
      <ul>
        {catalog.models.map((model) => (
          <li
            key={model.key}
            className="mb-2 flex flex-wrap items-center gap-2"
          >
            <span className="min-w-0 flex-1">
              <strong>{model.name}</strong>
              {model.key === catalog.recommended ? " · Empfohlen" : ""}
              {model.key === active ? " · Aktiv" : ""}
              <br />
              <span className="text-muted">
                {model.size_gb} GB · {model.license || "eigene Datei"} ·
                Genauigkeit: {model.accuracy ?? NOT_MEASURED} · Tempo:{" "}
                {model.speed ?? NOT_MEASURED}
              </span>
            </span>
            {!model.available && (
              <span className="text-muted">noch ohne Prüfsumme</span>
            )}
            {busy?.key === model.key && (
              <>
                <span>{busy.percent} %</span>
                <button
                  type="button"
                  className={BUTTON}
                  onClick={() => cancelModelDownload(model.key)}
                >
                  Abbrechen
                </button>
              </>
            )}
            {model.available &&
              !model.installed &&
              !model.custom &&
              busy?.key !== model.key && (
                <button
                  type="button"
                  className={BUTTON}
                  disabled={Boolean(busy)}
                  onClick={() => download(model.key)}
                >
                  Herunterladen
                </button>
              )}
            {model.installed && (
              <button
                type="button"
                className={BUTTON}
                onClick={() =>
                  run(async () => {
                    const { preference } = await getAiStatus();
                    await setAiPreference(
                      "bundled",
                      model.key,
                      preference?.ollama_model || "",
                      preference?.lmstudio_model || ""
                    );
                    setActive(model.key);
                  }, "Das Modell konnte nicht gewählt werden.")
                }
              >
                Verwenden
              </button>
            )}
            {(model.installed || model.custom) && (
              <button
                type="button"
                className={BUTTON}
                onClick={() =>
                  run(
                    () => deleteModel(model.key),
                    "Löschen ist fehlgeschlagen."
                  )
                }
              >
                {model.custom ? "Entfernen" : "Löschen"}
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <input
          className="min-w-0 flex-1 rounded border border-current bg-transparent px-2 py-1"
          aria-label="Pfad zu einer GGUF-Datei"
          placeholder="Pfad zu einer eigenen GGUF-Datei"
          value={path}
          onChange={(event) => setPath(event.target.value)}
        />
        <button
          type="button"
          className={BUTTON}
          disabled={!path.trim()}
          onClick={() =>
            run(async () => {
              await addCustomModel(path);
              setPath("");
            }, "Das ist keine lesbare GGUF-Datei.")
          }
        >
          Einbinden
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-2">
          {error}
        </p>
      )}
    </div>
  );
}
