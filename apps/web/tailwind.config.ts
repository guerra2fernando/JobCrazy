import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#090d16",
        card: "#111827",
        border: "#1f2937",
        primary: {
          50: "#ecfeff",
          100: "#cffaff",
          500: "#06b6d4",
          600: "#0891b2",
          700: "#0e7490",
        },
      },
    },
  },
  plugins: [],
};
export default config;
