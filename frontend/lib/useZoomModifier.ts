"use client";

import { useEffect, useState } from "react";

/**
 * True while Ctrl (or Cmd) is held.
 *
 * The atlas viewer is embedded in a scrolling document, not a full-viewport app
 * like BrainTwin's. OrbitControls calls preventDefault() on every wheel event it
 * handles, so leaving zoom on the bare wheel means the page cannot be scrolled
 * at all while the pointer is anywhere over the viewer — on a case page the
 * viewer sits at the top, so the reader gets stuck before reaching the
 * audiogram.
 *
 * Gating zoom behind a modifier is the same bargain embedded maps make. Three's
 * OrbitControls returns before preventDefault() when `enableZoom` is false, so
 * an unmodified wheel falls through to the page untouched.
 */
export function useZoomModifier(): boolean {
  const [held, setHeld] = useState(false);

  useEffect(() => {
    const update = (event: KeyboardEvent) => {
      setHeld(event.ctrlKey || event.metaKey);
    };
    // A modifier released while the tab is in the background never fires keyup,
    // which would otherwise leave zoom stuck on.
    const clear = () => setHeld(false);

    window.addEventListener("keydown", update);
    window.addEventListener("keyup", update);
    window.addEventListener("blur", clear);
    return () => {
      window.removeEventListener("keydown", update);
      window.removeEventListener("keyup", update);
      window.removeEventListener("blur", clear);
    };
  }, []);

  return held;
}
