import { useApi } from "@/lib/hooks";
import { Chip, Loading } from "@/components/common";
import { AuthImage } from "@/components/AuthImage";

const isFileId = (v) => typeof v === "string" && /^[a-f0-9]{24}$/.test(v);

function Value({ type, v, testId }) {
  if (v == null || v === "" || (Array.isArray(v) && !v.length)) return <span className="text-muted-foreground" data-testid={testId}>—</span>;
  if ((type === "photo" || type === "signature" || !type) && isFileId(v))
    return <AuthImage fileId={v} alt={type === "signature" ? "Signature" : "Photo"} className={type === "signature" ? "h-24 w-56 bg-white" : "h-32 w-48 object-cover"} testId={testId} />;
  if (typeof v === "boolean") return <span data-testid={testId}>{v ? "Yes" : "No"}</span>;
  if (Array.isArray(v)) return <span className="flex flex-wrap gap-1" data-testid={testId}>{v.map((x) => <Chip key={x} plain>{x}</Chip>)}</span>;
  return <span className="whitespace-pre-wrap" data-testid={testId}>{String(v)}</span>;
}

/** REQ-371: custom form answers in the visit drawer, shown with the version they were filled with. */
export function CustomFormAnswers({ meetingId, custom }) {
  const q = useApi(`/meetings/${meetingId}/form`);
  if (q.isLoading) return <Loading rows={2} />;
  const form = q.data?.form;
  const answers = custom?.answers || q.data?.answers || {};
  if (!form && !custom) return null;
  const fields = form?.fields || Object.keys(custom.labels || answers).map((id) => ({ id, label: custom.labels?.[id] || id }));
  return (
    <section className="space-y-3" data-testid="visit-custom-form">
      <h3 className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
        {form?.name || "Custom form"} <Chip plain tone="info" data-testid="visit-custom-form-version">v{custom?.version ?? form?.version}</Chip>
      </h3>
      {!custom && !q.data?.submitted ? (
        <p className="text-sm text-muted-foreground">Not filled in yet</p>
      ) : (
        <dl className="grid grid-cols-1 gap-3 rounded-xl border border-border p-4 sm:grid-cols-2">
          {fields.map((f) => (
            <div key={f.id} className="flex flex-col gap-1">
              <dt className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{f.label}{f.required ? " *" : ""}</dt>
              <dd className="text-sm"><Value type={f.type} v={answers[f.id]} testId={`visit-custom-answer-${f.id}`} /></dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
