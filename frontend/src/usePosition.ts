import { useEffect, useState } from "react";
import { positionErrorMessage } from "./capture";

/** Position suivie tant que la page est ouverte : le GPS s'affine avec le temps. */
export function usePosition() {
  const [fix, setFix] = useState<GeolocationPosition | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!("geolocation" in navigator)) {
      setError("Ce téléphone ne donne pas sa position.");
      return;
    }
    const watch = navigator.geolocation.watchPosition(
      (position) => {
        setFix(position);
        setError("");
      },
      ({ code }) => setError(positionErrorMessage(code)),
      { enableHighAccuracy: true, maximumAge: 5000 },
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, []);
  return { fix, error };
}
