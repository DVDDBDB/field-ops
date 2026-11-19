import { useEffect, useRef, useState } from "react";
import { MapPinOff } from "lucide-react";

export const MAPS_KEY = process.env.REACT_APP_GOOGLE_MAPS_API_KEY || "";
export const MAP_UNAVAILABLE = "Map unavailable: Google Maps key not configured";

let loader = null;
function loadMaps() {
  if (window.google?.maps) return Promise.resolve(window.google.maps);
  if (!loader) {
    loader = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(MAPS_KEY)}&v=weekly`;
      s.async = true;
      s.onload = () => resolve(window.google.maps);
      s.onerror = () => reject(new Error("Map unavailable: Google Maps failed to load"));
      document.head.appendChild(s);
    });
  }
  return loader;
}

export function MapUnavailable({ message = MAP_UNAVAILABLE, className = "" }) {
  return (
    <div
      data-testid="map-unavailable"
      className={`flex h-full min-h-[220px] w-full flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-border bg-muted/50 p-6 text-center ${className}`}
    >
      <span className="flex h-11 w-11 items-center justify-center rounded-full bg-card text-muted-foreground shadow-sm">
        <MapPinOff className="h-5 w-5" />
      </span>
      <p className="max-w-xs text-sm font-medium text-muted-foreground">{message}</p>
    </div>
  );
}

/**
 * Google Maps JS canvas. Only draws what the backend returned:
 * markers [{id, lat, lng, color, title, label}], lines [{id, path:[{lat,lng}], color}], circles [{id, lat, lng, radius, color}].
 */
export function MapCanvas({ markers = [], lines = [], circles = [], focus = null, onMarkerClick, className = "", testId = "map-canvas" }) {
  const el = useRef(null);
  const map = useRef(null);
  const drawn = useRef([]);
  const fitted = useRef(false);
  const [error, setError] = useState(null);
  const [ready, setReady] = useState(false);
  const clickRef = useRef(onMarkerClick);
  clickRef.current = onMarkerClick;

  useEffect(() => {
    if (!MAPS_KEY) return;
    let alive = true;
    loadMaps()
      .then((g) => {
        if (!alive || !el.current) return;
        map.current = new g.Map(el.current, { center: { lat: 20.6, lng: 78.9 }, zoom: 5, mapTypeControl: false, streetViewControl: false, fullscreenControl: false });
        setReady(true);
      })
      .catch((e) => setError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!ready) return;
    const g = window.google.maps;
    drawn.current.forEach((o) => o.setMap(null));
    drawn.current = [];
    const bounds = new g.LatLngBounds();
    circles.forEach((c) => {
      drawn.current.push(new g.Circle({ map: map.current, center: { lat: c.lat, lng: c.lng }, radius: c.radius, strokeColor: c.color || "#2B4232", strokeOpacity: 0.7, strokeWeight: 1, fillColor: c.color || "#2B4232", fillOpacity: 0.08 }));
    });
    lines.forEach((l) => {
      if (l.path?.length > 1) drawn.current.push(new g.Polyline({ map: map.current, path: l.path, strokeColor: l.color || "#2F5E8C", strokeOpacity: 0.85, strokeWeight: 4 }));
    });
    markers.forEach((m) => {
      const mk = new g.Marker({
        map: map.current,
        position: { lat: m.lat, lng: m.lng },
        title: m.title,
        label: m.label ? { text: m.label, color: "#fff", fontSize: "11px", fontWeight: "700" } : undefined,
        icon: { path: g.SymbolPath.CIRCLE, scale: m.label ? 11 : 8, fillColor: m.color || "#2B4232", fillOpacity: 1, strokeColor: "#fff", strokeWeight: 2 },
      });
      mk.addListener("click", () => clickRef.current?.(m.id));
      drawn.current.push(mk);
      bounds.extend(mk.getPosition());
    });
    if (!fitted.current && markers.length) {
      map.current.fitBounds(bounds, 60);
      if (markers.length === 1) map.current.setZoom(14);
      fitted.current = true;
    }
  }, [ready, markers, lines, circles]);

  useEffect(() => {
    if (ready && focus) {
      map.current.panTo({ lat: focus.lat, lng: focus.lng });
      map.current.setZoom(15);
    }
  }, [ready, focus]);

  if (!MAPS_KEY) return <MapUnavailable className={className} />;
  if (error) return <MapUnavailable message={error} className={className} />;
  return <div ref={el} data-testid={testId} className={`h-full min-h-[220px] w-full overflow-hidden rounded-xl ${className}`} />;
}
