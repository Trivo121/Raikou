import colors from 'tailwindcss/colors';

/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'sans-serif'],
        display: ['Space Grotesk', 'sans-serif'],
      },
      colors: {
        // `sky` is the one accent on every page, so it carries Raikou's blue rather
        // than Tailwind's. Change the brand colour here, not in the components.
        sky: {
          ...colors.sky,
          100: '#e0f0ff',
          200: '#b5dbff',
          300: '#75c0ff',
          400: '#38a5ff',
          500: '#0088ff',
          600: '#0073e0',
        },
        // Secondary text sits on near-black. The stock 500 and 600 fall below a
        // readable contrast there, so both are lifted a step.
        zinc: {
          ...colors.zinc,
          500: '#85858f',
          600: '#6e6e78',
        },
      },
    },
  },
  plugins: [],
}
