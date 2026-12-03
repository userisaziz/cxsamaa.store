import { ScheduleScreen } from "../screens/Operations";
import { Card, CardHead, PageHead } from "../components/ui";

export default function SchedulePage() {
  return (
    <>
      <PageHead title="Schedule" sub="When uploaded recordings are processed automatically. Times are in UTC." />
      <Card>
        <CardHead title="Automatic runs" sub="Set a cron schedule, then enable or disable it." />
        <ScheduleScreen />
      </Card>
    </>
  );
}
