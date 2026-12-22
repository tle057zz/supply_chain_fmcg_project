import { Suspense } from "react";

import { IncidentReport } from "@/components/incident-report";

export async function generateMetadata(props: { params: Promise<{ alertId: string }> }) {
  const { alertId } = await props.params;
  return { title: /^\d+$/.test(alertId) ? `Alert ${alertId}` : "Alert" };
}

export default function AlertPage(props: { params: Promise<{ alertId: string }> }) {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-8 sm:px-6">
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading incident report…</p>}>
        <IncidentReport params={props.params} />
      </Suspense>
    </div>
  );
}
