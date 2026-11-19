import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Linking, RefreshControl, ScrollView, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useTheme } from "@/src/theme";
import { useToast } from "@/src/toast";
import { CustomerInsights } from "@/src/phase7/CustomerInsights";
import { Badge, Banner, Button, Card, EmptyState, ErrorState, Icon, Input, ScreenHeader, SectionTitle, Sheet, Skeleton, space, T } from "@/src/ui";
import { addFile, FileRow, pickDocument } from "@/src/visits/attachments";
import { InfoLine, MeetingCard, Pill } from "@/src/visits/components";
import { NO_LOCATION } from "@/src/visits/site-fields";
import { Contact, FileItem, FollowUp, Meeting, statusColor, STATUS_TONE } from "@/src/visits/types";

export type CustomerDetail = {
  id: string;
  name: string;
  category: string;
  status: string;
  status_label: string;
  tags: string[];
  notes: string;
  is_demo: boolean;
  assigned_employee: { id: string; name: string };
  assigned_supervisor: { id: string; name: string };
  region: { id: string; name: string } | null;
  sites: { id: string; name: string; address: string; lat: number | null; lng: number | null; radius_m: number; has_location: boolean }[];
  contacts: Contact[];
  upcoming_meetings: Meeting[];
  visits: Meeting[];
  follow_ups: FollowUp[];
  documents: FileItem[];
  can: { edit: boolean; reassign: boolean; schedule: boolean };
};

function ContactSheet({ customerId, contact, onClose }: { customerId: string; contact: Contact | null | "new"; onClose: () => void }) {
  const qc = useQueryClient();
  const c = contact && contact !== "new" ? contact : null;
  const [form, setForm] = useState({ name: c?.name ?? "", designation: c?.designation ?? "", phone: (c?.phone ?? "").replace(/^\+91/, ""), email: c?.email ?? "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setError(null);
    setBusy(true);
    try {
      const body = { ...form, phone: form.phone.trim() ? `+91${form.phone.replace(/\D/g, "").slice(-10)}` : "" };
      const res = await api(c ? `/customers/${customerId}/contacts/${c.id}` : `/customers/${customerId}/contacts`, { method: c ? "PATCH" : "POST", body });
      qc.setQueryData(["customer", customerId], res);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet visible={!!contact} onClose={onClose} title={c ? "Edit contact" : "Add contact"} testID="contact-sheet">
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: space.md }}>
        {error ? <Banner message={error} testID="contact-error" /> : null}
        <Input label="Name" value={form.name} onChangeText={(v) => setForm({ ...form, name: v })} testID="contact-name-input" />
        <Input label="Designation" value={form.designation} onChangeText={(v) => setForm({ ...form, designation: v })} testID="contact-designation-input" />
        <Input label="Phone" prefix="+91" value={form.phone} onChangeText={(v) => setForm({ ...form, phone: v })} keyboardType="phone-pad" testID="contact-phone-input" />
        <Input label="Email" value={form.email} onChangeText={(v) => setForm({ ...form, email: v })} autoCapitalize="none" keyboardType="email-address" testID="contact-email-input" />
        <Button label="Save contact" loading={busy} onPress={save} testID="contact-save-button" />
      </KeyboardAwareScrollView>
    </Sheet>
  );
}

export default function CustomerScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const toast = useToast();
  const insets = useSafeAreaInsets();
  const { colors } = useTheme();
  const q = useQuery({ queryKey: ["customer", id], queryFn: () => api<CustomerDetail>(`/customers/${id}`) });
  const [contact, setContact] = useState<Contact | null | "new">(null);
  const [uploading, setUploading] = useState(false);
  const [docError, setDocError] = useState<string | null>(null);
  const c = q.data;

  const upload = async () => {
    setDocError(null);
    const f = await pickDocument();
    if (!f) return;
    setUploading(true);
    try {
      const r = await addFile({ ...f, ownerType: "customer", ownerId: id });
      toast(r === "queued" ? "Saved on this device. It will upload when you're back online." : "Document uploaded");
      qc.invalidateQueries({ queryKey: ["customer", id] });
    } catch (e) {
      setDocError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }} testID="customer-detail-screen">
      <ScreenHeader title={c?.name ?? "Customer"} subtitle={c ? `${c.category} · ${c.status_label}` : undefined} back right={c ? <Button label="Edit" compact variant="secondary" icon="edit-2" onPress={() => router.push(`/customer-form?id=${id}`)} testID="customer-edit-button" /> : undefined} />
      {q.isLoading ? (
        <View style={{ padding: space.lg, gap: space.md }}>
          <Skeleton height={120} />
          <Skeleton height={120} />
        </View>
      ) : q.error || !c ? (
        <ErrorState message={(q.error as Error)?.message ?? "Not found"} onRetry={() => q.refetch()} />
      ) : (
        <ScrollView contentContainerStyle={{ padding: space.lg, gap: space.xl, paddingBottom: insets.bottom + space.xl }} refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={() => { q.refetch(); }} tintColor={colors.brandPrimary} />}>
          <Card style={{ gap: space.sm }} testID="customer-summary-card">
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: space.sm }}>
              <Badge label={c.status_label} tone={STATUS_TONE[c.status]} testID="customer-detail-status" />
              <Badge label={c.category} tone="neutral" testID="customer-detail-category" />
              {c.is_demo ? <Badge label="Demo" tone="demo" /> : null}
            </View>
            {c.tags.length ? <T color="brandPrimary" testID="customer-detail-tags">{c.tags.map((t) => `#${t}`).join("  ")}</T> : null}
            <InfoLine icon="user" text={`Employee: ${c.assigned_employee.name}`} testID="customer-assigned-employee" />
            <InfoLine icon="user-check" text={`Supervisor: ${c.assigned_supervisor.name}`} testID="customer-assigned-supervisor" />
            {c.region ? <InfoLine icon="map" text={`Region: ${c.region.name}`} /> : null}
            {c.notes ? <T color="onSurfaceSecondary">{c.notes}</T> : null}
          </Card>

          <CustomerInsights customerId={id} />

          <View>
            <SectionTitle right={<Button label="Add site" compact variant="ghost" icon="plus" onPress={() => router.push(`/site-form?customer=${id}`)} testID="customer-add-site-button" />}>Sites</SectionTitle>
            <View style={{ gap: space.sm }}>
              {c.sites.length === 0 ? <T color="muted">No sites yet.</T> : null}
              {c.sites.map((s) => (
                <Card key={s.id} style={{ gap: space.xs, padding: space.md }} testID={`customer-site-${s.id}`}>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
                    <T variant="bodyStrong" style={{ flex: 1 }} numberOfLines={1}>
                      {s.name}
                    </T>
                    <Button label="Edit" compact variant="ghost" onPress={() => router.push(`/site-form?customer=${id}&site=${s.id}`)} testID={`customer-site-edit-${s.id}`} />
                  </View>
                  {s.address ? <T variant="caption" color="onSurfaceSecondary">{s.address}</T> : null}
                  {s.has_location ? (
                    <T variant="caption" color="muted">
                      {s.lat?.toFixed(5)}, {s.lng?.toFixed(5)} · radius {s.radius_m} m
                    </T>
                  ) : (
                    <T variant="caption" color="error" testID={`customer-site-no-location-${s.id}`}>
                      {NO_LOCATION}
                    </T>
                  )}
                </Card>
              ))}
            </View>
          </View>

          <View>
            <SectionTitle right={<Button label="Add" compact variant="ghost" icon="plus" onPress={() => setContact("new")} testID="customer-add-contact-button" />}>Contacts</SectionTitle>
            <Card style={{ gap: space.md }}>
              {c.contacts.length === 0 ? <T color="muted">No contacts yet.</T> : null}
              {c.contacts.map((p) => (
                <View key={p.id} style={{ gap: 4 }} testID={`customer-contact-${p.id}`}>
                  <View style={{ flexDirection: "row", alignItems: "center" }}>
                    <T variant="bodyStrong" style={{ flex: 1 }}>
                      {p.name}
                      {p.designation ? <T color="muted"> · {p.designation}</T> : null}
                    </T>
                    <Button label="Edit" compact variant="ghost" onPress={() => setContact(p)} testID={`customer-contact-edit-${p.id}`} />
                  </View>
                  {p.phone ? <InfoLine icon="phone" text={p.phone} onPress={() => Linking.openURL(`tel:${p.phone}`)} testID={`customer-contact-call-${p.id}`} /> : null}
                  {p.email ? <InfoLine icon="mail" text={p.email} onPress={() => Linking.openURL(`mailto:${p.email}`)} testID={`customer-contact-email-${p.id}`} /> : null}
                </View>
              ))}
            </Card>
          </View>

          <View>
            <SectionTitle right={<Button label="Schedule" compact variant="ghost" icon="plus" onPress={() => router.push(`/meeting-form?customer=${id}`)} testID="customer-schedule-button" />}>Upcoming meetings</SectionTitle>
            <View style={{ gap: space.sm }}>
              {c.upcoming_meetings.length === 0 ? <T color="muted">Nothing scheduled.</T> : null}
              {c.upcoming_meetings.map((m) => (
                <MeetingCard key={m.id} m={m} />
              ))}
            </View>
          </View>

          <View>
            <SectionTitle right={<Button label="Add" compact variant="ghost" icon="plus" onPress={() => router.push(`/follow-up-form?customer=${id}`)} testID="customer-add-follow-up-button" />}>Open follow-ups</SectionTitle>
            <View style={{ gap: space.sm }}>
              {c.follow_ups.length === 0 ? <T color="muted">No open follow-ups.</T> : null}
              {c.follow_ups.map((f) => (
                <View key={f.id} testID={`customer-follow-up-${f.id}`} style={{ padding: space.md, borderRadius: 12, borderWidth: 1, borderColor: f.overdue ? colors.error : colors.border, backgroundColor: f.overdue ? colors.errorSoft : colors.surfaceSecondary, gap: 2 }}>
                  <T variant="bodyStrong" color={f.overdue ? "error" : "onSurface"}>
                    {f.date} {f.time}
                    {f.overdue ? " · Overdue" : ""}
                  </T>
                  <T color="onSurfaceSecondary">{f.remarks || "Follow-up"}</T>
                  <T variant="caption" color="muted">
                    {f.responsible.name} · {f.status_label}
                  </T>
                </View>
              ))}
            </View>
          </View>

          <View>
            <SectionTitle right={<Button label="Upload" compact variant="ghost" icon="upload" loading={uploading} onPress={upload} testID="customer-upload-document-button" />}>Documents</SectionTitle>
            <View style={{ gap: space.sm }}>
              {docError ? <Banner message={docError} testID="customer-document-error" /> : null}
              {c.documents.length === 0 ? <T color="muted">No documents yet.</T> : null}
              {c.documents.map((d) => (
                <FileRow key={d.id} f={d} />
              ))}
            </View>
          </View>

          <View testID="customer-visit-history">
            <SectionTitle>Visit history</SectionTitle>
            {c.visits.length === 0 ? (
              <EmptyState icon="clock" title="No visits yet" body="Completed and missed visits appear here, newest first." />
            ) : (
              <Card style={{ gap: 0, paddingVertical: space.sm }}>
                {c.visits.map((v, i) => (
                  <View key={v.id} style={{ flexDirection: "row", alignItems: "center", gap: space.md, paddingVertical: space.md, borderTopWidth: i ? 1 : 0, borderTopColor: colors.divider }}>
                    <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
                      <T variant="bodyStrong" testID={`customer-visit-date-${v.id}`}>
                        {v.date} · {v.start_time}
                      </T>
                      <T variant="caption" color="muted" numberOfLines={1}>
                        {v.employee.name}
                        {v.report ? ` · ${v.report.outcome_label}` : ""}
                      </T>
                      <Pill label={v.status_label} color={statusColor(colors, v.status)} />
                    </View>
                    <Button label="Report" compact variant="outline" icon="file-text" onPress={() => router.push(`/meeting/${v.id}`)} testID={`customer-visit-open-${v.id}`} />
                  </View>
                ))}
              </Card>
            )}
          </View>
          <View style={{ flexDirection: "row", gap: space.xs, alignItems: "center" }}>
            <Icon name="lock" size={12} color="muted" />
            <T variant="caption" color="muted">
              Files open with a private link that expires in about 15 minutes.
            </T>
          </View>
        </ScrollView>
      )}
      {c && contact ? <ContactSheet key={contact === "new" ? "new" : contact.id} customerId={id} contact={contact} onClose={() => setContact(null)} /> : null}
    </View>
  );
}
