import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import { View } from "react-native";

import { api } from "@/src/api";
import { useSession } from "@/src/auth";
import { Button, Card, EmptyState, Icon, Skeleton, space, T } from "@/src/ui";
import { MeetingCard, SyncBanner } from "@/src/visits/components";
import { Meeting } from "@/src/visits/types";

/** Employee home: today's meetings with one-tap Arrived / Depart (replaces "Your visits will appear here"). */
export function TodayMeetings({ emptyMessage }: { emptyMessage: string }) {
  const router = useRouter();
  const { user } = useSession();
  const q = useQuery({ queryKey: ["meetings", "home", user.id], queryFn: () => api<{ items: Meeting[] }>(`/meetings?employee=${user.id}`), refetchInterval: 30000 });
  const items = q.data?.items ?? [];
  return (
    <View style={{ gap: space.md }} testID="home-today-meetings">
      <View style={{ flexDirection: "row", alignItems: "center", gap: space.sm }}>
        <Icon name="calendar" size={18} color="brandPrimary" />
        <T variant="heading" style={{ flex: 1 }}>
          Today's visits
        </T>
        <Button label="All visits" compact variant="ghost" onPress={() => router.push("/visits")} testID="home-all-visits-button" />
      </View>
      <SyncBanner />
      {q.isLoading ? (
        <Skeleton height={110} />
      ) : items.length === 0 ? (
        <Card>
          <EmptyState icon="map-pin" title={emptyMessage} body="Meetings scheduled for you today show up here." testID="home-visits-empty" />
        </Card>
      ) : (
        items.map((m) => <MeetingCard key={m.id} m={m} actions testID={`home-meeting-${m.id}`} />)
      )}
      <Button label="Plan my day" icon="map" onPress={() => router.push("/plan")} testID="home-plan-day-button" />
      <View style={{ flexDirection: "row", gap: space.sm }}>
        <Button label="Follow-ups" variant="outline" icon="check-square" compact onPress={() => router.push("/follow-ups")} testID="home-follow-ups-button" style={{ flex: 1 }} />
        <Button label="Visit history" variant="outline" icon="clock" compact onPress={() => router.push(`/visit-history?user=${user.id}`)} testID="home-visit-history-button" style={{ flex: 1 }} />
      </View>
    </View>
  );
}
