import autoprefixer from "autoprefixer";
import tailwindcss from "tailwindcss";

/**
 * Widget build only: convert rem to px. `rem` is relative to the HOST PAGE's root font size, so a host with
 * `html { font-size: 10px }` would shrink the whole widget (and one with 24px would blow it up). Pixels make the widget's
 * size independent of the page it is embedded in. Runs after Tailwind, so it also converts Tailwind's generated values.
 */
const remToPx = () => ({
  postcssPlugin: "nio-rem-to-px",
  Declaration(decl) {
    if (decl.value.includes("rem") && !decl.__remConverted) {
      decl.value = decl.value.replace(/(-?\d*\.?\d+)rem\b/g, (_, n) => `${Number((parseFloat(n) * 16).toFixed(4))}px`);
      decl.__remConverted = true;
    }
  },
});
remToPx.postcss = true;

export default {
  plugins: [tailwindcss(), autoprefixer(), ...(process.env.NIO_WIDGET === "1" ? [remToPx()] : [])],
};
