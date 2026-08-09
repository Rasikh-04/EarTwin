/**
 * A case page pulls in the atlas viewer and around 2.7 MB of glbs, so the gap
 * between the click and the first paint is real even though the case JSON itself
 * is prerendered.
 */
export default function Loading() {
  return (
    <section style={{ color: "var(--color-ink-faint)", padding: "40px 0" }}>
      Loading case…
    </section>
  );
}
