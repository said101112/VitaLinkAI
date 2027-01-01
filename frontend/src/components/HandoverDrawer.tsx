import { useEffect, useRef } from "react";
import { useEscapeKey } from "../hooks/useEscapeKey";
import { Handover } from "./Handover";
import { CloseIcon, FileTextIcon } from "./Icons";

export function HandoverDrawer({open, onClose, sessionId, busy, onLocation}: {
  open: boolean; onClose: () => void; sessionId: string; busy: boolean; onLocation?: (value: string) => void;
}) {
  useEscapeKey(open, onClose);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (open) closeRef.current?.focus(); }, [open]);
  return (
    <div className="overlay drawer-layer" hidden={!open}>
      <button type="button" className="overlay__backdrop" onClick={onClose} aria-label="Fermer le bilan" />
      <aside className="drawer handover-drawer" role="dialog" aria-modal="true" aria-label="Bilan et localisation">
        <header className="drawer__header">
          <div>
            <p className="drawer__eyebrow"><FileTextIcon width={13} height={13} /> Observations</p>
            <h2 className="drawer__title">Bilan &amp; localisation</h2>
          </div>
          <button type="button" ref={closeRef} className="icon-button" onClick={onClose} aria-label="Fermer le bilan">
            <CloseIcon width={18} height={18} />
          </button>
        </header>
        <div className="drawer__body">
          <Handover onLocation={onLocation} key={sessionId} sessionId={sessionId} busy={busy} />
          <p className="drawer__note">Bilan de démonstration basé sur les seuls faits rapportés. Aucun envoi automatique aux secours.</p>
        </div>
      </aside>
    </div>
  );
}
