"use client";

import Link from "next/link";
import { useState } from "react";

import type { Identity } from "@/lib/types";
import styles from "./IdentityPanel.module.css";

/**
 * Identity for one clinic case, fetched only on demand and only after auth.
 *
 * The join between a name and a clinical picture happens here, in the browser, after
 * the session check — never in a stored artifact (docs/DATA_CONTRACT.md). Nothing is
 * fetched until the reader asks, so an authenticated session alone does not pull
 * identities onto the page.
 */

type State =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "locked" }
  | { status: "error"; message: string }
  | { status: "revealed"; identity: Identity };

export function IdentityPanel({ caseId }: { caseId: string }) {
  const [state, setState] = useState<State>({ status: "idle" });

  async function reveal() {
    setState({ status: "loading" });
    try {
      const response = await fetch(`/api/identity/${encodeURIComponent(caseId)}`, {
        cache: "no-store",
      });

      if (response.status === 401) return setState({ status: "locked" });
      if (response.status === 404) {
        return setState({
          status: "error",
          message: "No identity record exists for this case.",
        });
      }
      if (!response.ok) {
        return setState({
          status: "error",
          message: "The identity store is unavailable.",
        });
      }

      setState({ status: "revealed", identity: (await response.json()) as Identity });
    } catch {
      setState({ status: "error", message: "Could not reach the identity store." });
    }
  }

  return (
    <section className={styles.panel} data-revealed={state.status === "revealed" || undefined}>
      <header className={styles.head}>
        <h2 className={styles.heading}>Patient identity</h2>
        {state.status !== "revealed" && (
          <button
            type="button"
            onClick={reveal}
            disabled={state.status === "loading"}
            className={styles.button}
          >
            {state.status === "loading" ? "Checking…" : "Reveal"}
          </button>
        )}
        {state.status === "revealed" && (
          <button
            type="button"
            onClick={() => setState({ status: "idle" })}
            className={styles.button}
          >
            Hide
          </button>
        )}
      </header>

      {state.status === "idle" && (
        <p className={styles.note}>
          This case comes from the clinic. Its clinical picture above is public and
          de-identified; the name attached to it is access-controlled, not deleted.
        </p>
      )}

      {state.status === "locked" && (
        <p className={styles.locked}>
          <Link href="/staff">Sign in as clinic staff</Link> to resolve this
          case&rsquo;s identity.
        </p>
      )}

      {state.status === "error" && <p className={styles.locked}>{state.message}</p>}

      {state.status === "revealed" && (
        <dl className={styles.fields}>
          <Field label="Name" value={state.identity.full_name} />
          <Field label="Date of birth" value={state.identity.date_of_birth} />
          <Field label="Sex" value={state.identity.sex} />
          <Field label="Mother" value={state.identity.mother_name} />
          <Field label="Father" value={state.identity.father_name} />
          <Field label="Telephone" value={state.identity.telephoneno} />
          <Field label="Mobile" value={state.identity.mobileno} />
          <Field label="Address" value={state.identity.address} />
          <Field label="City" value={state.identity.city} />
          <Field label="Province" value={state.identity.province} />
          <Field label="Facility" value={state.identity.facility} />
          <Field label="Presenting complaint" value={state.identity.presenting_complaint} />
          <Field label="Comment" value={state.identity.comment} />
        </dl>
      )}
    </section>
  );
}

function Field({ label, value }: { label: string; value: string | null | undefined }) {
  if (!value) return null;
  return (
    <div className={styles.field}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
