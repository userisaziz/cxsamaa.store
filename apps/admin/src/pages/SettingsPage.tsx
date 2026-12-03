import SettingsScreen from "../screens/Settings";
import { Card, CardHead, PageHead } from "../components/ui";

export default function SettingsPage() {
  return (
    <>
      <PageHead title="Settings" sub="Processing providers and models, in the order the pipeline runs them." />
      <div className="stack-lg">
        <Card>
          <CardHead title="Processing pipeline" sub="Providers and models. Changes are saved as a new version and audited." />
          <SettingsScreen />
        </Card>
      </div>
    </>
  );
}
