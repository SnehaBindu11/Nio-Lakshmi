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
      },
    },
  },
  plugins: [],
};
