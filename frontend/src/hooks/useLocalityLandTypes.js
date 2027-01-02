import { useEffect, useState } from "react";
import { fetchLocalityContextWithClient } from "../api/httpClient";
export { reconcileLandType, landTypeOptions } from "./localityLandTypes";

export function useLocalityLandTypes(localityId) {
  const [snapshot, setSnapshot] = useState({ id: "", context: null, status: "idle" });
  useEffect(() => {
    if (!localityId) { setSnapshot({ id: "", context: null, status: "idle" }); return; }
    const controller = new AbortController();
    setSnapshot({ id: String(localityId), context: null, status: "loading" });
    fetchLocalityContextWithClient(localityId, { signal: controller.signal })
      .then(context => { if (!controller.signal.aborted) setSnapshot({ id: String(localityId), context, status: "ready" }); })
      .catch(() => { if (!controller.signal.aborted) setSnapshot({ id: String(localityId), context: null, status: "error" }); });
    return () => controller.abort();
  }, [localityId]);
  return snapshot.id === String(localityId || "") ? snapshot : { id: String(localityId || ""), context: null, status: "loading" };
}

