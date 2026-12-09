import type { Metadata } from "next";
import { headers } from "next/headers";
import { Suspense } from "react";

import { FINAL, etaMinutes, fetchTrack, statusText } from "@/lib/track";

import { Refresher } from "./refresher";

export const metadata: Metadata = {
  title: "Track your delivery — Telalaki",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

function Bilingual({ en, am, className }: { en: string; am: string; className?: string }) {
  return (
    <p className={className}>
      <span className="block">{en}</span>
      <span className="block" lang="am">
        {am}
      </span>
    </p>
  );
}

async function Track({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const forwardedFor = (await headers()).get("x-forwarded-for");
  const result = await fetchTrack(token, forwardedFor);

  if (result.kind === "gone") {
    return (
      <Bilingual
        className="text-lg"
        en="This tracking link is not valid or has expired."
        am="ይህ የመከታተያ ሊንክ ትክክል አይደለም ወይም ጊዜው አልፏል።"
      />
    );
  }
  if (result.kind !== "ok") {
    return (
      <>
        <Bilingual
          className="text-lg"
          en={result.kind === "busy" ? "Too many requests. Try again in a minute." : "Tracking is not available right now. Try again shortly."}
          am={result.kind === "busy" ? "በጣም ብዙ ጥያቄዎች። ከአንድ ደቂቃ በኋላ ይሞክሩ።" : "መከታተል አሁን አይቻልም። ትንሽ ቆይተው ይሞክሩ።"}
        />
        <Refresher />
      </>
    );
  }

  const t = result.data;
  const [en, am] = statusText(t.status);
  const eta = FINAL.has(t.status) ? null : etaMinutes(t.eta_s);
  const seen = t.location ? new Date(t.location.recorded_at) : null;
  return (
    <>
      <p className="text-sm text-gray-600">{t.reference}</p>
      <h1 className="text-2xl font-semibold text-primary" data-testid="status">
        <span className="block">{en}</span>
        <span className="block" lang="am">
          {am}
        </span>
      </h1>
      {eta != null && <Bilingual className="text-lg" en={`About ${eta} min away`} am={`በግምት ${eta} ደቂቃ ይቀራል`} />}
      {t.vehicle && (
        <Bilingual en={`${t.vehicle.category} · plate ${t.vehicle.plate}`} am={`${t.vehicle.category} · ታርጋ ${t.vehicle.plate}`} />
      )}
      {seen && !FINAL.has(t.status) && (
        <p className="text-sm text-gray-600">
          Driver location updated at {seen.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Africa/Addis_Ababa" })}
        </p>
      )}
      <Bilingual
        className="mt-4 text-sm text-gray-600"
        en="Give the driver your delivery code only when you have received the goods."
        am="የማድረሻ ኮድዎን ለሾፌሩ የሚሰጡት እቃውን ሲቀበሉ ብቻ ነው።"
      />
      {!FINAL.has(t.status) && <Refresher />}
    </>
  );
}

/** The receiver's tracking page (API-055, FR-CUS-29/30): no login and no customer data. */
export default function TrackPage({ params }: PageProps<"/t/[token]">) {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-3 p-6">
      <p className="font-semibold">Telalaki — ተላላኪ</p>
      <Suspense fallback={<p>Loading… / በመጫን ላይ…</p>}>
        <Track params={params} />
      </Suspense>
    </main>
  );
}
