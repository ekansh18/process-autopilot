import type { Group, Log } from "../lib/types.ts";
import { FIELD_HELP, plain, sentence } from "../lib/words.ts";

interface Props {
  log: Log;
  where: Group;
  onChange: (where: Group) => void;
}

/** One choice per attribute. What is chosen applies to everything below it. */
export function GroupFilter({ log, where, onChange }: Props) {
  const choose = (name: string, value: string) => {
    const { [name]: _, ...rest } = where;
    onChange(value ? { ...rest, [name]: value } : rest);
  };
  const attributes = Object.entries(log.description.dimensions);
  if (!attributes.length) return null;
  return (
    <div className="filter" role="group" aria-labelledby="filter-title">
      <p id="filter-title">Only cases with</p>
      {attributes.map(([name, values]) => (
        <label key={name} className={name in where ? "set" : undefined} title={log.kind === "purchasing" ? FIELD_HELP[name] : undefined}>
          {sentence(name)}
          <select value={where[name] ?? ""} onChange={(e) => choose(name, e.target.value)}>
            <option value="">Any {plain(name)}</option>
            {values.map((v) => <option key={v}>{v}</option>)}
          </select>
        </label>
      ))}
      {Object.keys(where).length > 0 && <button type="button" className="quiet" onClick={() => onChange({})}>Show all cases</button>}
    </div>
  );
}
