// Pure image-processing model ported from Agent B's Luma prototype (model.mjs).
// One simultaneous pass reading from the original and writing to a separate copy, leaving the 1-px border unchanged.

export type FilterMethod = "mean" | "median";

export function median(values: readonly number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

export function mean(values: readonly number[]): number {
  return Math.round(values.reduce((sum, n) => sum + n, 0) / values.length);
}

export function patch(data: ArrayLike<number>, width: number, x: number, y: number): number[] {
  const out: number[] = [];
  for (let row = y - 1; row <= y + 1; row++) {
    for (let col = x - 1; col <= x + 1; col++) {
      out.push(data[row * width + col]);
    }
  }
  return out;
}

export function filter(input: ArrayLike<number>, width: number, method: FilterMethod): Uint8ClampedArray {
  const height = Math.floor(input.length / width);
  if (!Number.isInteger(width) || width < 3 || input.length % width !== 0 || height < 3) {
    throw new Error(`Expected a rectangular image at least 3x3 (got length ${input.length}, width ${width})`);
  }
  const calculate = method === "mean" ? mean : median;
  const output = new Uint8ClampedArray(input.length);
  for (let i = 0; i < input.length; i++) output[i] = input[i];
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      output[y * width + x] = calculate(patch(input, width, x, y));
    }
  }
  return output;
}

export function addDust(input: ArrayLike<number>, seedInit = 341, rate = 0.06): Uint8ClampedArray {
  let seed = seedInit >>> 0;
  const threshold = Math.round(Math.max(0, Math.min(1, rate)) * 100);
  const out = new Uint8ClampedArray(input.length);
  for (let i = 0; i < input.length; i++) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    out[i] = seed % 100 < threshold ? (seed < 2147483648 ? 0 : 255) : input[i];
  }
  return out;
}

/** Run a sequence of filtering passes, returning every stage [original, after stage 1, ...]. */
export function runPipeline(input: readonly number[], width: number, stages: readonly FilterMethod[]): number[][] {
  const results: number[][] = [[...input]];
  let current: ArrayLike<number> = input;
  for (const stage of stages) {
    const next = filter(current, width, stage);
    results.push(Array.from(next));
    current = next;
  }
  return results;
}

/** Pick the highest-contrast 3x3 neighbourhood in the central region of a grayscale photo (matching Luma). */
export function findFocalPatch(original: Uint8ClampedArray, width: number, height: number): { fx: number; fy: number } {
  const yMin = Math.max(3, Math.round(height * 0.33));
  const yMax = Math.min(height - 4, Math.round(height * 0.65));
  const xMin = Math.max(5, Math.round(width * 0.32));
  const xMax = Math.min(width - 6, Math.round(width * 0.66));
  let strongest = -1;
  let fx = Math.floor(width / 2);
  let fy = Math.floor(height / 2);
  for (let y = yMin; y < yMax; y++) {
    for (let x = xMin; x < xMax; x++) {
      const p = patch(original, width, x, y);
      const contrast = Math.max(...p) - Math.min(...p);
      if (contrast > strongest) {
        strongest = contrast;
        fx = x;
        fy = y;
      }
    }
  }
  return { fx, fy };
}
