import { isPending, type Structure, type StructureMapping } from "@/lib/types";
import { Citation } from "@/components/Citation";
import styles from "./StructurePanel.module.css";

/**
 * The side panel for a picked structure: its name, its normal function, its atlas
 * source, and — if the current case implicates it — why.
 *
 * normal_function_description is "NEEDS_SOURCE" on every structure right now. It is
 * rendered as a visible pending placeholder, never as blank and never with text this
 * app made up (docs/DATA_CONTRACT.md).
 */
export function StructurePanel({
  structure,
  mappings,
  onClose,
}: {
  structure: Structure;
  mappings: StructureMapping[];
  onClose: () => void;
}) {
  const pending = isPending(structure.normal_function_description);

  return (
    <aside className={styles.panel}>
      <header className={styles.head}>
        <div>
          <h2 className={styles.name}>{structure.name}</h2>
          <p className={styles.id}>{structure.structure_id}</p>
        </div>
        <button type="button" onClick={onClose} className={styles.close} aria-label="Close">
          ×
        </button>
      </header>

      <section className={styles.section}>
        <h3 className={styles.label}>Normal function</h3>
        {pending ? (
          <p className={styles.pending}>
            <code>NEEDS_SOURCE</code> — no cited description yet. Nothing is shown here
            until one exists.
          </p>
        ) : (
          <>
            <p className={styles.body}>{structure.normal_function_description}</p>
            {structure.description_source && (
              <Citation value={structure.description_source} />
            )}
          </>
        )}
      </section>

      {mappings.length > 0 && (
        <section className={styles.section}>
          <h3 className={styles.label}>Implicated in this case</h3>
          <ul className={styles.mappings}>
            {mappings.map((m, i) => (
              <li key={`${m.rule_id}-${i}`} className={styles.mapping} data-role={m.role}>
                <span className={styles.role}>{m.role}</span>
                <span className={styles.via}>via {m.rule_id}</span>
                {m.substituted_for && (
                  <p className={styles.substituted}>
                    Substituted highlight. The claim names{" "}
                    <code>{m.substituted_for}</code>, which the atlas has no geometry
                    for, so it is drawn on this structure instead. The claim did not
                    move; the drawing is less specific than the claim.
                  </p>
                )}
                {m.notes && <p className={styles.notes}>{m.notes}</p>}
                <p className={styles.provenance}>{m.provenance}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className={styles.footer}>
        <span>{structure.atlas_source}</span>
        <span className={styles.meshStatus} data-status={structure.mesh_status}>
          mesh {structure.mesh_status}
        </span>
      </footer>
    </aside>
  );
}
