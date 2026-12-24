import { useEffect, useState } from "react";

export interface Loaded<T> {
  data?: T;
  error?: string;
  busy: boolean;
}

/** Asks the server again whenever `key` changes. The old answer stays visible until the new one is there. */
export function useLoad<T>(key: string, load: () => Promise<T>): Loaded<T> {
  const [state, setState] = useState<Loaded<T>>({ busy: true });
  useEffect(() => {
    let current = true;
    setState((old) => ({ data: old.data, busy: true }));
    load().then(
      (data) => current && setState({ data, busy: false }),
      (error: Error) => current && setState({ error: error.message, busy: false }),
    );
    return () => {
      current = false;
    };
  }, [key]); // `load` is a new function on every render; `key` says when the question changes
  return state;
}
