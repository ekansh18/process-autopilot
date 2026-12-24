import { Check, UserRound, X } from "lucide-react";
import { useState } from "react";
import type { Change } from "../lib/types.ts";
import { changeInWords } from "../lib/words.ts";

/** The only place where a rule can be put in force. */
export function Decision({ changes, onDecide }: { changes: Change[]; onDecide: (approved: boolean, comment: string) => Promise<void> | void }) {
  const [comment, setComment] = useState("");
  const [state, setState] = useState<{ busy: boolean; error?: string }>({ busy: false });
  const answer = async (approved: boolean) => {
    setState({ busy: true });
    try {
      await onDecide(approved, comment.trim());
    } catch (error) {
      setState({ busy: false, error: (error as Error).message });
    }
  };
  return (
    <form className="decision" onSubmit={(e) => e.preventDefault()}>
      <h3><UserRound size={17} aria-hidden="true" />Your decision</h3>
      {changes.length === 1
        ? <p>{changeInWords(changes[0]!)}.</p>
        : <ul className="plain">{changes.map((c) => <li key={JSON.stringify(c)}>{changeInWords(c)}</li>)}</ul>}
      <label>
        Comment for the agents (optional)
        <input value={comment} maxLength={500} onChange={(e) => setComment(e.target.value)} />
      </label>
      <div className="row">
        <button type="button" className="primary" disabled={state.busy} onClick={() => answer(true)}>
          <Check size={16} aria-hidden="true" />{changes.length === 1 ? "Approve this rule" : "Approve these rules"}
        </button>
        <button type="button" disabled={state.busy} onClick={() => answer(false)}>
          <X size={16} aria-hidden="true" />Reject
        </button>
      </div>
      {state.error && <p className="error" role="alert">{state.error}</p>}
    </form>
  );
}
