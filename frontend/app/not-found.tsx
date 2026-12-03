import Link from "next/link";

export default function NotFound() {
  return (
    <section style={{ maxWidth: "60ch" }}>
      <h1>Not found</h1>
      <p style={{ color: "var(--color-ink-muted)", margin: "8px 0 16px" }}>
        No case, disorder or page at this address. Case addresses look like{" "}
        <code>/cases/efp-001</code>, and only cases the pipeline actually
        shipped exist.
      </p>
      <Link href="/">Back to cases</Link>
    </section>
  );
}
