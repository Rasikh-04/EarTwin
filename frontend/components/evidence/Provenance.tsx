import styles from "./Provenance.module.css";

/**
 * The source trail for a value: which dataset variables it came from, or which rule
 * computed it. Always rendered, never truncated away — being able to check a number
 * against its origin without rerunning the pipeline is the point of the field.
 */
export function Provenance({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return <p className={styles.provenance}>{text}</p>;
}
