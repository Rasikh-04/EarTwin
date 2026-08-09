import styles from "./ReviewBanner.module.css";

/**
 * Sitewide, non-dismissable. Every derived record in this app carries
 * review_status: "pending", and the banner stays until an ENT or audiologist
 * signs the rule set off (golden rule 4, docs/ARCHITECTURE.md).
 */
export function ReviewBanner() {
  return (
    <div className={styles.banner} role="note">
      <strong>Not for clinical use.</strong> Every disorder shown here is computed by a
      rule from a case&rsquo;s own measurements and is pending review by an ENT or
      audiologist. Rules and anatomical claims without a verified citation are marked{" "}
      <code>NEEDS_SOURCE</code> and do not ship.
    </div>
  );
}
