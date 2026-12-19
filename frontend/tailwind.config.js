/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ["Manrope", "system-ui", "sans-serif"] },
      colors: {
        brand: { 50:'#ecfdf5',100:'#d1fae5',600:'#059669',700:'#047857',800:'#065f46',900:'#064e3b' },
      },
      boxShadow: { soft: '0 1px 2px rgba(15,23,42,0.04), 0 8px 24px rgba(15,23,42,0.04)' }
    },
  },
  plugins: [],
};
