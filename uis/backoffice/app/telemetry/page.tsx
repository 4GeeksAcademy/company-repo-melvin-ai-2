import { BackofficeShell } from "@/components/BackofficeShell";
import { TelemetryReportLoader } from "@/components/TelemetryReportLoader";

export const dynamic = "force-dynamic";

export default function TelemetryPage() {
  return (
    <BackofficeShell>
      <TelemetryReportLoader />
    </BackofficeShell>
  );
}
