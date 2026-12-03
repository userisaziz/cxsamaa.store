import SettingsScreen from "../screens/Settings";
import { ScheduleScreen } from "../screens/Operations";
import { Card, CardHead, PageHead } from "../components/ui";

export default function SettingsPage() {
  return (
    <>
      <PageHead title="Settings" sub="Processing providers, the schedule for automatic runs, and organisation configuration." />
      <div className="grid split-2">
        <Card>
          <CardHead title="Processing pipeline" sub="Providers and models. Changes are saved as a new version and audited." />
          <SettingsScreen />
        </Card>
        <Card>
          <CardHead title="Schedule" sub="Automatic runs, in UTC." />
          <ScheduleScreen />
        </Card>
      </div>
    </>
  );
}
