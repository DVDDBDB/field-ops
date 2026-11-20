// Phase 8 uploads: expense receipts and form photos/signatures go to Emergent Object Storage via /api/files.
import { API_BASE, ApiError, getApiToken } from "@/src/api";
import { uploadForm } from "@/src/utils/upload";

export async function uploadImage(opts: { uri: string; name: string; mimeType: string; ownerType: "receipt" | "meeting"; ownerId: string }) {
  let res: Response;
  try {
    res = await uploadForm(`${API_BASE}/files`, {
      fields: { kind: "photo", owner_type: opts.ownerType, owner_id: opts.ownerId },
      files: { file: { uri: opts.uri, name: opts.name, mimeType: opts.mimeType } },
      headers: getApiToken() ? { Authorization: `Bearer ${getApiToken()}` } : undefined,
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(typeof data?.detail === "string" ? data.detail : "Upload failed. Try again.", res.status);
  }
  return (await res.json()) as { id: string; url: string };
}

export const inr = (n: number | null | undefined) => (n == null ? "—" : `₹${Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`);
