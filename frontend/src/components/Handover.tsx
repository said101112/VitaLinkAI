import { useEffect, useRef, useState } from "react";
import { getSessionSummary, isSessionExpired } from "../services/api";
import { OBSERVATION_LABELS } from "../utils/labels";
import type { Observation } from "../types";

interface Props {
  sessionId: string;
  busy: boolean;
  onLocation?: (value: string) => void;
}

export function Handover({ sessionId, busy, onLocation }: Props) {
  const [location, setLocation] = useState("");
  const [locating, setLocating] = useState(false);
  const [notice, setNotice] = useState("");
  const request = useRef(0);

  useEffect(() => {
    if (sessionId && onLocation && navigator.geolocation) locate();
    return () => { request.current++; };
  }, [sessionId, onLocation]);

  useEffect(() => { onLocation?.(location); }, [location, onLocation]);

  function locate() {
    const id = ++request.current;
    function finish(message: string, position?: GeolocationPosition) {
      if (id !== request.current) return;
      setLocating(false);
      setNotice(message);
      if (position) {
        const { latitude, longitude } = position.coords;
        setLocation(`${latitude.toFixed(5)}, ${longitude.toFixed(5)}`);
      }
    }

    setLocating(true);
    setNotice("Recherche de la position…");
    try {
      navigator.geolocation.getCurrentPosition(
        (position) => finish("Position ajoutée. Vous pouvez la modifier ou l’effacer.", position),
        (error) => finish(error.code === 1
          ? "Accès refusé. Indiquez un repère si vous le souhaitez."
          : "Position indisponible. Vous pouvez saisir un repère."),
        { timeout: 10000, enableHighAccuracy: true, maximumAge: 0 },
      );
    } catch {
      finish("Géolocalisation indisponible. Vous pouvez saisir un repère.");
    }
  }

  return (
    <section className="info-card handover" aria-labelledby="handover-title">
      <h2 id="handover-title">Bilan de démonstration</h2>
      <label htmlFor="location">Adresse ou repère (facultatif)</label>
      <input
        id="location"
        dir="auto"
        placeholder="Ex. Place fictive, entrée B"
        maxLength={250}
        value={location}
        onChange={(event) => {
          // A late GPS callback must never replace a manual edit.
          request.current++;
          setLocating(false);
          setNotice("");
          setLocation(event.target.value);
        }}
      />
      <p id="location-info">La position reste dans ce navigateur et figure dans la copie du bilan. Aucun envoi automatique.</p>
      <button className="button button--ghost" disabled={locating}
        aria-describedby="location-info" onClick={locate}>
        Autoriser et utiliser ma position
      </button>
      {notice && <p role="status">{notice}</p>}
      {busy || !sessionId ? (
        <p role="status">{busy ? "Mise à jour du bilan…" : "En attente d’une session."}</p>
      ) : (
        <Summary sessionId={sessionId} location={location.trim()} />
      )}
    </section>
  );
}

function Summary({ sessionId, location }: { sessionId: string; location: string }) {
  const [items, setItems] = useState<Observation[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "expired" | "error">("loading");

  useEffect(() => {
    if (state !== "loading") return;
    let active = true;
    getSessionSummary(sessionId).then((result) => {
      if (!active) return;
      if (result.session_id !== sessionId || !Array.isArray(result.observations)) {
        setState("error");
        return;
      }
      setItems(result.observations);
      setState("ready");
    }).catch((error) => {
      if (active) setState(isSessionExpired(error) ? "expired" : "error");
    });
    return () => { active = false; };
  }, [sessionId, state]);

  if (state === "loading") return <p role="status">Chargement du bilan…</p>;
  if (state === "expired") return <p role="alert">Session expirée. Ouvrez une nouvelle conversation.</p>;
  if (state === "error") return (
    <>
      <p role="alert">Impossible de charger le bilan.</p>
      <button className="button button--ghost" onClick={() => setState("loading")}>Réessayer</button>
    </>
  );

  const known: string[] = [];
  const unknown: string[] = [];
  const knownFields = new Set<string>();
  const unknownFields = new Set<string>();
  for (const item of items) {
    if (item.status === "KNOWN" && item.value.trim()) {
      known.push(`${OBSERVATION_LABELS[item.field] ?? item.field} : ${item.value}`);
      knownFields.add(item.field);
    } else {
      unknown.push(OBSERVATION_LABELS[item.field] ?? item.field);
      unknownFields.add(item.field);
    }
  }
  // The API stores only explicit KNOWN facts. Absent fields must not look
  // like a complete handover simply because no UNKNOWN entries were persisted.
  for (const field of ["consciousness_status", "breathing_status", "time_since_onset", "patient_age_group"]) {
    if (!knownFields.has(field) && !unknownFields.has(field)) {
      unknown.push(OBSERVATION_LABELS[field]);
    }
  }
  const sections = [
    { title: "Observations rapportées", lines: known.length ? known : ["Aucune observation rapportée."] },
    { title: "Champs inconnus", lines: unknown.length ? unknown : ["Aucun champ signalé comme inconnu."] },
  ];
  const text = [
    "Bilan de démonstration",
    "Lieu : " + (location || "Non renseigné"),
    ...sections.map(({ title, lines }) => [title, ...lines].join("\n")),
  ].join("\n\n");

  return (
    <>
      {sections.map(({ title, lines }) => (
        <div key={title}>
          <h3>{title}</h3>
          {lines.map((line, i) => <p dir="auto" key={i}>{line}</p>)}
        </div>
      ))}
      <CopyButton key={text} text={text} />
    </>
  );
}

function CopyButton({ text }: { text: string }) {
  const [status, setStatus] = useState<"idle" | "pending" | "done" | "failed">("idle");

  async function copy() {
    setStatus("pending");
    try {
      await navigator.clipboard.writeText(text);
      setStatus("done");
    } catch {
      setStatus("failed");
    }
  }

  return (
    <>
      <button className="button button--primary" disabled={status === "pending"} onClick={copy}>
        Copier le bilan
      </button>
      {status === "done" && <p role="status">Bilan copié.</p>}
      {status === "failed" && (
        <>
          <p role="alert">Copie indisponible. Sélectionnez le texte ci-dessous pour le copier.</p>
          <textarea readOnly aria-label="Bilan à copier" rows={7} value={text} onFocus={e => e.target.select()} />
        </>
      )}
    </>
  );
}
