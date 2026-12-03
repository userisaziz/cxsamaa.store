import Runs from "../screens/Runs";
import { PageHead, Card, CardHead } from "../components/ui";

export default function Recordings() {
  return (
    <>
      <PageHead title="Recordings" sub="Raw uploads from devices, start processing, and control runs that are in progress." />
      <Card>
        <CardHead title="Uploads and runs" sub="Live from the API. Start, pause, resume, cancel or rerun a stage." />
        <Runs />
      </Card>
    </>
  );
}
