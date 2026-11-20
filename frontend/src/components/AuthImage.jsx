import { useEffect, useState } from "react";
import { ImageOff } from "lucide-react";
import { fileObjectUrl } from "@/lib/api";

/** Image for a stored file id, loaded with the signed-in session (no public URL needed). */
export function AuthImage({ fileId, alt, className = "", onClick, testId }) {
  const [src, setSrc] = useState(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    let on = true;
    setErr(false);
    if (fileId) fileObjectUrl(fileId).then((u) => on && setSrc(u)).catch(() => on && setErr(true));
    return () => { on = false; };
  }, [fileId]);
  if (err) return <span className={`flex items-center justify-center gap-1 rounded-lg bg-muted text-xs text-muted-foreground ${className}`}><ImageOff className="h-4 w-4" /> {"Can't load file"}</span>;
  if (!src) return <span className={`block animate-pulse rounded-lg bg-muted ${className}`} />;
  const img = <img src={src} alt={alt} className={`rounded-lg object-contain ${className}`} data-testid={testId} />;
  return onClick ? <button type="button" onClick={() => onClick(src)}>{img}</button> : img;
}
