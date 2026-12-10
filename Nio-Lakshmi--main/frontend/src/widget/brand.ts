/** Brand colour helpers: one hex colour is turned into the five theme tokens used by the stylesheet ("r g b" triplets). */
type RGB = [number, number, number];

export function hexToRgb(hex: string): RGB {
  let h = hex.replace("#", "");
  if (h.length === 3) h = h.split("").map((c) => c + c).join("");
  return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
}

const channel = (v: number) => {
  const s = v / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
};

export function luminance([r, g, b]: RGB): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

/** WCAG contrast ratio of white text on this colour (1 to 21). */
export function contrastWithWhite(hex: string): number {
  return 1.05 / (luminance(hexToRgb(hex)) + 0.05);
}

const mix = (a: RGB, b: RGB, amount: number): RGB => a.map((v, i) => Math.round(v + (b[i] - v) * amount)) as RGB;
const triplet = (c: RGB) => c.join(" ");

export function brandVariables(hex: string): Record<string, string> {
  const base = hexToRgb(hex);
  return {
    "--nio-brand": triplet(base),
    "--nio-brand-dark": triplet(mix(base, [0, 0, 0], 0.2)),
    "--nio-brand-hover": triplet(mix(base, [255, 255, 255], 0.12)),
    "--nio-brand-light": triplet(mix(base, [255, 255, 255], 0.88)),
    "--nio-brand-ring": triplet(mix(base, [255, 255, 255], 0.6)),
  };
}
