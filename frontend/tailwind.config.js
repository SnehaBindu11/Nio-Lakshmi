/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      // Theme colours come from CSS variables ("r g b" triplets) so the widget can be re-coloured with data-color.
      colors: {
        brand: {
          DEFAULT: "rgb(var(--nio-brand) / <alpha-value>)",
          dark: "rgb(var(--nio-brand-dark) / <alpha-value>)",
          hover: "rgb(var(--nio-brand-hover) / <alpha-value>)",
          light: "rgb(var(--nio-brand-light) / <alpha-value>)",
          ring: "rgb(var(--nio-brand-ring) / <alpha-value>)",
        },
        // NioLoans orange: accents only (white text on it is used for icons, never small text).
        accent: {
          DEFAULT: "rgb(var(--nio-accent) / <alpha-value>)",
          dark: "rgb(var(--nio-accent-dark) / <alpha-value>)",
          light: "rgb(var(--nio-accent-light) / <alpha-value>)",
        },
      },
      keyframes: {
        "nio-pop": { "0%": { opacity: "0", transform: "translateY(12px) scale(0.96)" }, "100%": { opacity: "1", transform: "none" } },
        "nio-out": { "0%": { opacity: "1", transform: "none" }, "100%": { opacity: "0", transform: "translateY(12px) scale(0.96)" } },
        "nio-in": { "0%": { opacity: "0", transform: "translateY(6px)" }, "100%": { opacity: "1", transform: "none" } },
        "nio-bob": { "0%, 100%": { translate: "0 0" }, "50%": { translate: "0 -4px" } },
      },
      animation: {
        "nio-pop": "nio-pop 200ms ease-out both",
        "nio-out": "nio-out 160ms ease-in both",
        "nio-in": "nio-in 180ms ease-out both",
        "nio-bob": "nio-bob 3.4s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
