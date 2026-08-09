import { notFound } from "next/navigation";

import { CaseWorkspace } from "@/components/cases/CaseWorkspace";
import {
  getAllCaseIds,
  getCase,
  getDisorders,
  getRules,
  getStructures,
} from "@/lib/data";

export async function generateStaticParams() {
  const ids = await getAllCaseIds();
  return ids.map((case_id) => ({ case_id }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ case_id: string }>;
}) {
  const { case_id } = await params;
  return { title: `${case_id} — EarTwin` };
}

export default async function CasePage({
  params,
}: {
  params: Promise<{ case_id: string }>;
}) {
  const { case_id } = await params;

  const [case_, structures, rules, disorders] = await Promise.all([
    getCase(case_id),
    getStructures(),
    getRules(),
    getDisorders(),
  ]);

  if (!case_) notFound();

  return (
    <CaseWorkspace
      case_={case_}
      structures={structures}
      rules={Object.fromEntries(rules.map((r) => [r.rule_id, r]))}
      disorders={Object.fromEntries(disorders.map((d) => [d.disorder_id, d]))}
    />
  );
}
