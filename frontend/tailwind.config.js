/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#070b14",
        panel: "#0f172a",
        card: "#111c33",
        borderc: "#1e293b",
      },
    },
  },
  plugins: [],
};
