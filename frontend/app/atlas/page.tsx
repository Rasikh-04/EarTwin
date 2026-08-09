import { AtlasExplorer } from "@/components/atlas/AtlasExplorer";
import { getAtlasManifest, getStructures } from "@/lib/data";

export const metadata = { title: "Atlas — EarTwin" };

/** The explorer with no case loaded: anatomy on its own, no findings highlighted. */
export default async function AtlasPage() {
  const [structures, manifest] = await Promise.all([
    getStructures(),
    getAtlasManifest(),
  ]);

  return (
    <>
      <h1>Ear atlas</h1>
      <p
        style={{
          color: "var(--text-muted)",
          margin: "6px 0 16px",
          maxWidth: "76ch",
        }}
      >
        {structures.length} structures across {Object.keys(manifest.layers).length}{" "}
        layers, {manifest.total_triangles.toLocaleString()} triangles against a budget
        of {manifest.triangle_budget.toLocaleString()}. Derived from{" "}
        {manifest.atlas_source}.
      </p>
      <AtlasExplorer structures={structures} manifest={manifest} />
    </>
  );
}
