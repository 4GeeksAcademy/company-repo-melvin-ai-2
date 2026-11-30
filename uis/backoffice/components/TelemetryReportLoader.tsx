"use client";

import { useEffect, useState } from "react";
import { authFetch } from "@repo/auth";
import { TelemetryReport } from "@/components/TelemetryReport";

type ReportBody = {
  period: { from: string; to: string };
  metrics: {
    events_per_day: Array<Record<string, string | number>>;
    error_rate_by_type: Array<Record<string, string | number>>;
    auth_failure_rate: Array<Record<string, string | number>>;
    latency_by_route: Array<Record<string, string | number>>;
  };
};

const UNAVAILABLE =
  "The telemetry report is unavailable. Try again or contact hello@brasaland.com.";

export function TelemetryReportLoader() {
  const [report, setReport] = useState<ReportBody | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    authFetch("/telemetry/report", { cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error(UNAVAILABLE);
        return (await response.json()) as ReportBody;
      })
      .then((body) => {
        if (!cancelled) setReport(body);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof Error && err.name === "AuthSessionError") return;
        setError(err instanceof Error ? err.message : UNAVAILABLE);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (error) {
    return (
      <section aria-labelledby="telemetry-report-title">
        <h1 id="telemetry-report-title">Telemetry report</h1>
        <p role="alert">{error}</p>
      </section>
    );
  }
  if (!report) {
    return (
      <section aria-labelledby="telemetry-report-title">
        <h1 id="telemetry-report-title">Telemetry report</h1>
        <p>Loading the telemetry report.</p>
      </section>
    );
  }
  return <TelemetryReport period={report.period} metrics={report.metrics} />;
}
