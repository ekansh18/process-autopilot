import { useEffect, useState } from "react";
import type { Results } from "./types.ts";

/** The published evaluation results. */
export function useResults(): { data?: Results; failed: boolean } {
  const [data, setData] = useState<Results>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let current = true;
    fetch("./demo/results.json").then((r) => (r.ok ? r.json() : Promise.reject())).then(
      (r: Results) => current && setData(r),
      () => current && setFailed(true),
    );
    return () => {
      current = false;
    };
  }, []);
  return { data, failed };
}
