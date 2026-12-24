import type { ServerStatus } from "../lib/api.ts";

interface Props {
  engine: "ai" | "rules";
  onChange: (engine: "ai" | "rules") => void;
  server: ServerStatus;
}

export function EnginePicker({ engine, onChange, server }: Props) {
  return (
    <fieldset className="engines">
      <legend>Who investigates</legend>
      <label>
        <input type="radio" name="engine" checked={engine === "rules"} onChange={() => onChange("rules")} />
        <span>Fixed rules<small>Offline, no key needed</small></span>
      </label>
      <label className={server.ai ? "" : "off"}>
        <input type="radio" name="engine" disabled={!server.ai} checked={engine === "ai"} onChange={() => onChange("ai")} />
        <span>AI agents<small>{server.ai ? server.model : server.reason}</small></span>
      </label>
    </fieldset>
  );
}
