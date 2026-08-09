import { Suspense } from "react";

import { CaseBrowser } from "@/components/cases/CaseBrowser";
import { getCaseIndex, getDisorders } from "@/lib/data";

export default async function HomePage() {
  const [cases, disorders] = await Promise.all([getCaseIndex(), getDisorders()]);

  const disorderNames = Object.fromEntries(
    disorders.map((d) => [d.disorder_id, d.name]),
  );

  return (
    <>
      <section style={{ marginBottom: 18 }}>
        <h1>Cases</h1>
        <p style={{ color: "var(--text-muted)", margin: "6px 0 0", maxWidth: "72ch" }}>
          {cases.length} real case{cases.length === 1 ? "" : "s"}. Each one&rsquo;s
          disorders were produced by a rule firing on that case&rsquo;s own audiometry;
          a case with no rule match shows no disorder rather than a plausible one.
        </p>
      </section>
      {/* CaseBrowser reads its filter from the query string, so it needs a
          boundary to keep this page statically prerendered. */}
      <Suspense fallback={null}>
        <CaseBrowser cases={cases} disorderNames={disorderNames} />
      </Suspense>
    </>
  );
}
