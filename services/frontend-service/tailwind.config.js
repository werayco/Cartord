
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
          200: "#e5e5e5",
          300: "#d4d4d4",
          400: "#a3a3a3",
          500: "#737373",
          600: "#525252",
          700: "#404040",
          800: "#262626",
          900: "#171717",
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
        ink: { DEFAULT: "rgb(var(--app-text) / <alpha-value>)", 800: "#202020", 700: "#303030", 600: "#404040" },
        cream: "rgb(var(--app-page) / <alpha-value>)",
        surface: "rgb(var(--app-surface) / <alpha-value>)",
        canvas: "rgb(var(--app-canvas) / <alpha-value>)",
        accent: "rgb(var(--app-accent) / <alpha-value>)",
        "fixed-ink": "#202020",
      },
      boxShadow: {
        card: "0 1px 2px rgba(15,23,42,.05), 0 6px 20px rgba(15,23,42,.05)",
      },
    },
  },
  plugins: [],
};
