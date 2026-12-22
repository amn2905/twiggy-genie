import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

const config: Config = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#FFF7ED",
          100: "#FFEDD5",
          200: "#FED7AA",
          300: "#FDBA74",
          400: "#FB923C",
          500: "#F97316",
          600: "#EA580C",
          700: "#C2410C",
        },
        cream: "#FFF9F2",
        surface: "#FFFFFF",
        ink: {
          DEFAULT: "#242424",
          muted: "#737373",
          subtle: "#9A9188",
        },
        line: "#F0E8DF",
        success: "#16A34A",
        danger: "#DC2626",
        warning: "#D97706",
      },
      fontFamily: {
        sans: [
          "Plus Jakarta Sans",
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      boxShadow: {
        soft: "0 2px 12px -2px rgba(36, 36, 36, 0.06), 0 1px 3px rgba(36, 36, 36, 0.04)",
        card: "0 8px 28px -12px rgba(234, 88, 12, 0.12), 0 2px 8px rgba(36, 36, 36, 0.04)",
      },
      borderRadius: {
        xl: "1rem",
        "2xl": "1.25rem",
      },
    },
  },
  plugins: [animate],
};

export default config;
