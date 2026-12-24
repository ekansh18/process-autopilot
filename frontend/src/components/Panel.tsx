import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

/** Slides in from the right. Closes with Escape, the button, or a click beside it. */
export function Panel({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog} className="panel" aria-labelledby="panel-title" onClose={onClose}
      onClick={(e) => e.target === dialog.current && dialog.current?.close()}
    >
      <div>
        <header>
          <h2 id="panel-title">{title}</h2>
          <button type="button" className="quiet icon" onClick={() => dialog.current?.close()} aria-label="Close">
            <X size={18} />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
