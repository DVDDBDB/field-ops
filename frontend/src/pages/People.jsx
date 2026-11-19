import { useFilters } from "@/lib/hooks";
import { useSession } from "@/lib/auth";
import { PageHeader, Segmented } from "@/components/common";
import { OrgTree } from "@/components/people/OrgTree";
import { PeopleTable } from "@/components/people/PeopleTable";
import { Branches, Departments, Geofences, Regions } from "@/components/people/Structure";

export default function People() {
  const s = useSession();
  const f = useFilters({ tab: "people" });
  const tabs = [
    s.capabilities.view_people && ["people", "People"],
    s.capabilities.view_org && ["org", "Org tree"],
    ["branches", "Branches"],
    ["departments", "Departments"],
    ["regions", "Regions"],
    ["geofences", "Geofences & locations"],
  ].filter(Boolean);
  const tab = f.get("tab");
  return (
    <div data-testid="people-page">
      <PageHeader title="People & org" subtitle="Reporting structure, people, branches, departments, regions and geofences">
        <Segmented value={tab} onChange={(v) => f.set({ tab: v })} options={tabs} testId="people-tabs" />
      </PageHeader>
      {tab === "org" ? <OrgTree /> : tab === "branches" ? <Branches /> : tab === "departments" ? <Departments /> : tab === "regions" ? <Regions /> : tab === "geofences" ? <Geofences /> : <PeopleTable />}
    </div>
  );
}
