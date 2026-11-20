import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CalendarClock, FileText, LogIn, LogOut, MapPin, Mic, User } from "lucide-react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { useApi } from "@/lib/hooks";
import { absUrl } from "@/lib/api";
import { Banner, Chip, DemoBadge, ErrorBox, Kv, Loading, PriorityChip, StatusChip } from "@/components/common";
import { CustomFormAnswers } from "@/components/CustomFormAnswers";

function Fix({ title, icon: Icon, fix, testId }) {
  return (
    <div className="rounded-xl border border-border p-4" data-testid={testId}>
      <p className="mb-3 flex items-center gap-2 text-sm font-semibold">
        <Icon className="h-4 w-4 text-muted-foreground" /> {title}
      </p>
      {!fix ? (
        <p className="text-sm text-muted-foreground">Not recorded</p>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          <Kv label="Time">{fix.time}</Kv>
          <Kv label="GPS">{fix.lat != null ? `${fix.lat.toFixed(5)}, ${fix.lng.toFixed(5)}` : "No GPS fix"}</Kv>
          <Kv label="Accuracy">{fix.accuracy != null ? `±${Math.round(fix.accuracy)} m` : "—"}</Kv>
          <Kv label="Distance from site">{fix.distance_m != null ? `${fix.distance_m} m` : "—"}</Kv>
          {fix.time_on_site_label ? <Kv label="Time on site">{fix.time_on_site_label}</Kv> : null}
          <div className="col-span-2 flex flex-wrap gap-1.5">
            {fix.within_radius === true ? <Chip tone="success">Within radius</Chip> : null}
            {fix.within_radius === false ? <Chip tone="warning">Outside radius</Chip> : null}
            {fix.flag ? <Chip tone="warning">{fix.flag}</Chip> : null}
            {fix.is_mock ? <Chip tone="error">Mock location</Chip> : null}
            {fix.synced_later ? <Chip tone="info">Synced later</Chip> : null}
            {fix.auto ? <Chip tone="neutral">Auto check-out</Chip> : null}
          </div>
          {fix.reason ? <p className="col-span-2 text-xs text-muted-foreground">Reason: {fix.reason}</p> : null}
        </div>
      )}
    </div>
  );
}

function Section({ title, children, testId }) {
  return (
    <section data-testid={testId} className="space-y-3">
      <h3 className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">{title}</h3>
      {children}
    </section>
  );
}

function Files({ files }) {
  const [photo, setPhoto] = useState(null);
  const photos = files.filter((f) => f.kind === "photo");
  const docs = files.filter((f) => f.kind === "document");
  const voice = files.filter((f) => f.kind === "voice");
  return (
    <>
      <Section title={`Photos (${photos.length})`} testId="visit-photos">
        {photos.length ? (
          <div className="grid grid-cols-4 gap-2">
            {photos.map((p) => (
              <button key={p.id} onClick={() => setPhoto(p)} className="aspect-square overflow-hidden rounded-lg border border-border transition-transform hover:scale-[1.02]" data-testid={`visit-photo-${p.id}`}>
                <img src={absUrl(p.url)} alt={p.name} className="h-full w-full object-cover" />
              </button>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No photos</p>
        )}
      </Section>
      <Section title={`Documents (${docs.length})`} testId="visit-documents">
        {docs.length ? (
          docs.map((d) => (
            <a key={d.id} href={absUrl(d.url)} target="_blank" rel="noreferrer" className="flex items-center gap-3 rounded-lg border border-border px-3 py-2.5 text-sm hover:bg-muted/60" data-testid={`visit-document-${d.id}`}>
              <FileText className="h-4 w-4 text-muted-foreground" />
              <span className="flex-1 truncate font-medium">{d.name}</span>
              <span className="text-xs text-muted-foreground">{d.size_label}</span>
            </a>
          ))
        ) : (
          <p className="text-sm text-muted-foreground">No documents</p>
        )}
      </Section>
      <Section title={`Voice notes (${voice.length})`} testId="visit-voice-notes">
        {voice.length ? (
          voice.map((v) => (
            <div key={v.id} className="rounded-lg border border-border p-3">
              <p className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                <Mic className="h-3.5 w-3.5" /> {v.name} · {v.date} {v.time} {v.duration_s ? `· ${Math.round(v.duration_s)} s` : ""}
              </p>
              <audio controls src={absUrl(v.url)} className="w-full" data-testid={`visit-voice-player-${v.id}`} />
            </div>
          ))
        ) : (
          <p className="text-sm text-muted-foreground">No voice notes</p>
        )}
      </Section>
      <Dialog open={!!photo} onOpenChange={(o) => !o && setPhoto(null)}>
        <DialogContent className="max-w-4xl bg-black p-2" data-testid="photo-lightbox">
          <DialogTitle className="sr-only">{photo?.name}</DialogTitle>
          {photo ? <img src={absUrl(photo.url)} alt={photo.name} className="max-h-[80vh] w-full rounded object-contain" /> : null}
        </DialogContent>
      </Dialog>
    </>
  );
}

function Body({ m }) {
  const r = m.report;
  const transcript = r?.transcript || m.ai_fill?.transcript;
  return (
    <div className="space-y-7 pb-10">
      <div className="flex flex-wrap items-center gap-2">
        <StatusChip status={m.status} label={m.status_label} data-testid="visit-drawer-status" />
        <PriorityChip priority={m.priority} label={m.priority_label} />
        <Chip tone={m.timing === "fixed" ? "warning" : "neutral"} plain>
          {m.timing === "fixed" ? "Fixed" : "Flexible"}
        </Chip>
        <DemoBadge show={m.is_demo} />
        {m.carried_from_label ? <Chip tone="info" plain>{m.carried_from_label}</Chip> : null}
        {m.repeat_label ? <Chip tone="neutral" plain>{m.repeat_label}</Chip> : null}
      </div>
      <div className="grid grid-cols-2 gap-4">
        <Kv label="When">
          <span className="flex items-center gap-1.5">
            <CalendarClock className="h-3.5 w-3.5 text-muted-foreground" /> {m.date} · {m.start_time}–{m.end_time}
          </span>
        </Kv>
        <Kv label="Employee">
          <span className="flex items-center gap-1.5">
            <User className="h-3.5 w-3.5 text-muted-foreground" /> {m.unassigned ? "Unassigned" : m.employee?.name}
          </span>
        </Kv>
        <Kv label="Site">
          <span className="flex items-start gap-1.5">
            <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" /> {m.site?.name} — {m.site?.address}
          </span>
        </Kv>
        <Kv label="Contact">{m.contact ? `${m.contact.name}${m.contact.phone ? ` · ${m.contact.phone}` : ""}` : "—"}</Kv>
        <Kv label="Purpose">{m.purpose || "—"}</Kv>
        <Kv label="Time on site">{m.time_on_site_label || "—"}</Kv>
      </div>
      {m.cancel ? <ErrorBox error={{ message: `Cancelled: ${m.cancel.reason}${m.cancel.by ? ` (${m.cancel.by.name})` : ""}` }} /> : null}
      {m.leave_flag ? <Banner tone="warning" testId="visit-leave-flag">{m.leave_flag}</Banner> : null}
      <Section title="Arrival & departure GPS" testId="visit-gps">
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          <Fix title="Arrival check-in" icon={LogIn} fix={m.arrival} testId="visit-arrival" />
          <Fix title="Departure check-out" icon={LogOut} fix={m.departure} testId="visit-departure" />
        </div>
      </Section>
      <Section title="Report" testId="visit-report">
        {!r ? (
          <p className="text-sm text-muted-foreground">No report submitted yet</p>
        ) : (
          <div className="space-y-3 rounded-xl border border-border p-4">
            <div className="flex items-center justify-between">
              <Chip tone="success" plain>{r.outcome_label}</Chip>
              <span className="text-xs text-muted-foreground">
                {r.submitted_by?.name} · {r.submitted_time} {r.synced_later ? "· synced later" : ""} {r.edited_by ? `· edited by ${r.edited_by.name}` : ""}
              </span>
            </div>
            <Kv label="Notes">{r.notes || "—"}</Kv>
            <Kv label="Work completed">{r.work_completed || "—"}</Kv>
            <Kv label="Customer requirements">{r.requirements || "—"}</Kv>
          </div>
        )}
      </Section>
      <CustomFormAnswers meetingId={m.id} custom={r?.custom} />
      <Section title="Transcript" testId="visit-transcript">
        <p className="whitespace-pre-wrap rounded-xl bg-muted/60 p-4 text-sm">{transcript || "No transcript"}</p>
      </Section>
      <Files files={m.files || []} />
      {m.follow_ups?.length ? (
        <Section title="Follow-ups" testId="visit-follow-ups">
          {m.follow_ups.map((f) => (
            <div key={f.id} className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm">
              <span>{f.remarks}</span>
              <span className="text-xs text-muted-foreground">
                {f.date} {f.time} · {f.status_label}
              </span>
            </div>
          ))}
        </Section>
      ) : null}
      <Section title="History" testId="visit-history">
        <ol className="relative space-y-4 border-l border-border pl-5">
          {(m.history || []).map((h, i) => (
            <li key={i} className="relative">
              <span className="absolute -left-[25px] top-1 h-2.5 w-2.5 rounded-full border-2 border-card bg-primary" />
              <p className="text-sm font-medium">{h.label}</p>
              <p className="text-xs text-muted-foreground">
                {h.date} {h.time} {h.by ? `· ${h.by.name}` : ""} {h.reason ? `· ${h.reason}` : ""}
              </p>
            </li>
          ))}
        </ol>
      </Section>
    </div>
  );
}

/** Global visit detail drawer, opened with ?visit=<meeting id> from any page (REQ-258). */
export function VisitDrawerHost() {
  const [sp, setSp] = useSearchParams();
  const id = sp.get("visit");
  const q = useApi(id ? `/meetings/${id}` : null);
  const close = () =>
    setSp(
      (p) => {
        const n = new URLSearchParams(p);
        n.delete("visit");
        return n;
      },
      { replace: true },
    );
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && close()}>
      <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-[620px]" data-testid="visit-drawer">
        <SheetHeader className="mb-6 text-left">
          <SheetTitle className="text-xl" data-testid="visit-drawer-title">
            {q.data?.customer?.name || "Visit"}
          </SheetTitle>
          <SheetDescription>{q.data ? `${q.data.site?.name} · ${q.data.date}` : "Loading visit…"}</SheetDescription>
        </SheetHeader>
        {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : q.data ? <Body m={q.data} /> : null}
      </SheetContent>
    </Sheet>
  );
}
