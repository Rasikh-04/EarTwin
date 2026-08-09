import type { Side, WhoGrade } from "@/lib/types";
import styles from "./GradeChip.module.css";

/**
 * WHO hearing impairment grade for one ear. Right/left carry the audiometric
 * convention colours (red/blue) so laterality reads the same here as on the
 * audiogram and in the 3D explorer.
 */
export function GradeChip({ side, grade }: { side: Side; grade: WhoGrade | null }) {
  return (
    <span className={styles.chip} data-side={side}>
      <span className={styles.side}>{side === "right" ? "R" : "L"}</span>
      <span className={styles.grade}>{grade ?? "not measured"}</span>
    </span>
  );
}
