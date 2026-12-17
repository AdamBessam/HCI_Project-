import { useLayoutEffect, useState, type RefObject } from "react";

/**
 * Label size in drawing units that renders near `px` on screen, whatever the SVG's scale.
 *
 * A drawing shrinks to fit its box (question card, tutor dock), so a fixed font size in drawing units can end up
 * at 9 px. This measures the SVG and returns the size to use, clamped to [min, max] units. Never below 12 px on
 * screen is the contract's rule; aim for 14.
 */
export function useLabelScale(svgRef: RefObject<SVGSVGElement>, viewWidth: number, viewHeight: number,
  initial: number, { px = 14, min = 8, max = 40 } = {}): number {
  const [units, setUnits] = useState(initial);
  useLayoutEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const measure = () => {
      const box = svg.getBoundingClientRect();
      const scale = Math.min(box.width / viewWidth, box.height / viewHeight);
      if (!scale) return;
      const wanted = Math.min(max, Math.max(min, px / scale));
      setUnits((old) => (Math.abs(old - wanted) > 0.5 ? wanted : old)); // ignore sub-pixel jitter, or it loops
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(svg);
    return () => observer.disconnect();
  }, [svgRef, viewWidth, viewHeight, px, min, max]);
  return units;
}
