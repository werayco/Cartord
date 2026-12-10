/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        brand: {
          50: "rgb(var(--brand-soft) / <alpha-value>)",
          100: "rgb(var(--brand-border) / <alpha-value>)",
          200: "#bfdbfe",
          300: "#93c5fd",
          400: "#60a5fa",
          500: "#3b82f6",
          600: "#2563eb",
          700: "#1d4ed8",
          800: "#1e40af",
          900: "#1e3a8a",
        },
        lime: { 300: "#ffd36e", 400: "#fcb315", 500: "#e6a10c" },
        amber: {
          50: "#fff8e6",
          100: "#ffedc2",
          300: "#ffd36e",
          400: "#fcb315",
          500: "#e6a10c",
          800: "#805000",
          900: "#603d00",
        },
        ink: { DEFAULT: "rgb(var(--app-text) / <alpha-value>)", 800: "#111827", 700: "#1e293b", 600: "#334155" },
        cream: "rgb(var(--app-page) / <alpha-value>)",
        surface: "rgb(var(--app-surface) / <alpha-value>)",
        canvas: "rgb(var(--app-canvas) / <alpha-value>)",
        accent: "rgb(var(--app-accent) / <alpha-value>)",
        "fixed-ink": "#0f172a",
      },
      boxShadow: {
        card: "0 1px 2px rgba(15,23,42,.05), 0 6px 20px rgba(15,23,42,.05)",
      },
    },
  },
  plugins: [],
};
