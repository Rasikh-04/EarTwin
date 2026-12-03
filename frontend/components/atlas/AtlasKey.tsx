import { ATLAS_COLORS, PART_KEY } from "@/lib/atlas";

import styles from "./AtlasViewer.module.css";

/**
 * The colour key beside the 3D ear: one colour per part, and red for what this
 * patient's findings affect. Built from PART_KEY, the same table that colours the
 * meshes, so the key cannot drift from the model.
 */
export function AtlasKey({
  affected,
  possiblyAffected,
}: {
  affected: boolean;
  possiblyAffected: boolean;
}) {
  return (
    <div className={styles.key} aria-label="Colour key">
      <span className={styles.keyTitle}>Colour key</span>
      <ul>
        {affected && (
          <li className={styles.keyAffected}>
            <span className={styles.swatch} style={{ background: ATLAS_COLORS.highlightPrimary }} />
            Affected in this patient
          </li>
        )}
        {possiblyAffected && (
          <li className={styles.keyAffected}>
            <span className={styles.swatch} style={{ background: ATLAS_COLORS.highlightSecondary }} />
            Possibly affected (area, not a single part)
          </li>
        )}
        {PART_KEY.map((part) => (
          <li key={part.label}>
            <span className={styles.swatch} style={{ background: part.color }} />
            {part.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
