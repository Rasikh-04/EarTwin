"use client";

import dynamic from "next/dynamic";

import type { AtlasManifest, LayerName, Structure } from "@/lib/types";
import styles from "./AtlasExplorer.module.css";

const AtlasViewer = dynamic(() => import("./AtlasViewer").then((m) => m.AtlasViewer), {
  ssr: false,
  loading: () => <div className={styles.loading}>Loading atlas…</div>,
});

/**
 * The atlas on its own, plus what the export actually contains.
 *
 * The layer table is generated from the export manifest rather than written by hand,
 * so it cannot drift from the meshes. Structures whose geometry is absent from
 * Z-Anatomy are listed in docs/ATLAS_COVERAGE.md with what their absence costs.
 */
export function AtlasExplorer({
  structures,
  manifest,
}: {
  structures: Structure[];
  manifest: AtlasManifest;
}) {
  const layers = Object.entries(manifest.layers) as [
    LayerName,
    AtlasManifest["layers"][LayerName],
  ][];

  return (
    <div className={styles.grid}>
      <AtlasViewer structures={structures} />

      <aside className={styles.sidebar}>
        <h2 className={styles.heading}>Layers</h2>
        <ul className={styles.layers}>
          {layers.map(([name, layer]) => (
            <li key={name} className={styles.layer}>
              <div className={styles.layerHead}>
                <code>{name}</code>
                <span className={styles.bytes}>{Math.round(layer.bytes / 1024)} KB</span>
              </div>
              <div className={styles.layerStats}>
                {layer.nodes.length} node{layer.nodes.length === 1 ? "" : "s"} ·{" "}
                {layer.nodes
                  .reduce((sum, node) => sum + node.triangles, 0)
                  .toLocaleString()}{" "}
                triangles
              </div>
            </li>
          ))}
        </ul>

        <h2 className={styles.heading}>Frame</h2>
        <dl className={styles.frame}>
          <div>
            <dt>Units</dt>
            <dd>{manifest.frame.units}</dd>
          </div>
          <div>
            <dt>Axes</dt>
            <dd>{manifest.frame.axes}</dd>
          </div>
          <div>
            <dt>Origin</dt>
            <dd>{manifest.frame.origin}</dd>
          </div>
        </dl>
      </aside>
    </div>
  );
}
