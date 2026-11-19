import { useState } from "react";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { toast } from "sonner";
import { api, download } from "@/lib/api";
import { queryClient } from "@/lib/query";
import { Banner, ErrorBox, Modal, Segmented, Spinner } from "@/components/common";
import { Button } from "@/components/ui/button";

const KINDS = [
  ["meetings", "Meetings"],
  ["customers", "Customers"],
  ["people", "People"],
];

// REQ-263…265: template → preview with row errors (nothing saved) → confirm.
export function ImportDialog({ open, onOpenChange, defaultKind = "meetings" }) {
  const [kind, setKind] = useState(defaultKind);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);

  const reset = (k = kind) => {
    setKind(k);
    setFile(null);
    setPreview(null);
    setResult(null);
    setError(null);
  };
  const step = async (key, fn) => {
    setBusy(key);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };
  const doPreview = () =>
    step("preview", async () => {
      const form = new FormData();
      form.append("file", file);
      setPreview(await api(`/imports/${kind}/preview`, { method: "POST", form }));
    });
  const confirm = () =>
    step("confirm", async () => {
      const r = await api(`/imports/confirm/${preview.token}`, { method: "POST" });
      setResult(r);
      setPreview(null);
      toast.success(r.message);
      queryClient.invalidateQueries();
    });
  const cols = preview?.rows?.length ? Object.keys(preview.rows[0].values || {}) : [];

  return (
    <Modal
      open={open}
      onOpenChange={(o) => {
        onOpenChange(o);
        if (!o) reset(defaultKind);
      }}
      title="Import from Excel"
      description="Download the template, fill it in, then upload it. You'll see a preview before anything is saved."
      className="sm:max-w-4xl"
      testId="import-dialog"
    >
      <div className="flex flex-wrap items-center gap-3">
        <Segmented value={kind} onChange={(k) => reset(k)} options={KINDS} testId="import-kind" />
        <Button variant="outline" size="sm" className="ml-auto" onClick={() => step("tpl", () => download(`/imports/${kind}/template`, `${kind}-template.xlsx`))} data-testid="import-template-download-button">
          {busy === "tpl" ? <Spinner /> : <Download className="h-4 w-4" />} Download {kind} template
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-border bg-muted/40 p-4">
        <FileSpreadsheet className="h-5 w-5 text-muted-foreground" />
        <label htmlFor="import-file" className="sr-only">
          Excel file
        </label>
        <input
          id="import-file"
          type="file"
          accept=".xlsx"
          onChange={(e) => {
            setFile(e.target.files?.[0] || null);
            setPreview(null);
            setResult(null);
            setError(null);
          }}
          className="flex-1 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-secondary file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-secondary-foreground"
          data-testid="import-file-input"
        />
        <Button size="sm" onClick={doPreview} disabled={!file || !!busy} data-testid="import-preview-button">
          {busy === "preview" ? <Spinner /> : <Upload className="h-4 w-4" />} Upload & preview
        </Button>
      </div>
      <ErrorBox error={error} testId="import-error-message" />
      {result ? (
        <div className="space-y-2" data-testid="import-result">
          <Banner tone="success" testId="import-result-message">
            {result.message}
          </Banner>
          {(result.skipped || []).map((s, i) => (
            <p key={i} className="text-xs text-muted-foreground">
              {typeof s === "string" ? s : s.reason || JSON.stringify(s)}
            </p>
          ))}
        </div>
      ) : null}
      {preview ? (
        <div className="space-y-3" data-testid="import-preview">
          <div className="flex flex-wrap gap-2 text-sm">
            <span className="chip tone-neutral chip-plain" data-testid="import-total-rows">{preview.total_rows} rows</span>
            <span className="chip tone-success chip-plain" data-testid="import-valid-rows">{preview.valid_rows} valid</span>
            <span className="chip tone-error chip-plain" data-testid="import-error-rows">{preview.error_rows} with errors</span>
            <span className="text-xs text-muted-foreground self-center">Nothing has been saved yet.</span>
          </div>
          {preview.errors?.length ? (
            <ul className="tone-error max-h-36 space-y-1 overflow-y-auto rounded-lg p-3 text-sm" data-testid="import-row-errors">
              {preview.errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          ) : null}
          <div className="max-h-64 overflow-auto rounded-lg border border-border">
            <table className="w-full text-xs">
              <thead>
                <tr>
                  <th className="fp-th">Row</th>
                  {cols.map((c) => (
                    <th key={c} className="fp-th">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview.rows.slice(0, 200).map((r) => (
                  <tr key={r.row} className={r.valid ? "" : "tone-error"}>
                    <td className="px-3 py-1.5 font-semibold">{r.row}</td>
                    {cols.map((c) => (
                      <td key={c} className="px-3 py-1.5">
                        {String(r.values?.[c] ?? "")}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPreview(null)} data-testid="import-cancel-button">
              Cancel
            </Button>
            <Button onClick={confirm} disabled={!preview.valid_rows || !!busy} data-testid="import-confirm-button">
              {busy === "confirm" ? <Spinner /> : null} Import {preview.valid_rows} valid rows
            </Button>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}
