/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          emerald: '#064E3B',
          'emerald-dark': '#043D2F',
          gold: '#C5A04B',
          'gold-dark': '#80621F',
          ivory: '#F7F8F5',
          charcoal: '#17251F',
          sage: '#E8EDE7',
        },
        dept: {
          cse: '#2563EB',
          aiml: '#7C3AED',
          quantum: '#0891B2',
          aids: '#D97706',
          ece: '#0F766E',
          mba: '#80621F',
          aviation: '#1E3A5F',
          biotech: '#16804A',
          sports: '#16803C',
          accent: 'var(--dept-accent, #064E3B)',
        },
        surface: {
          canvas: 'var(--bg-canvas, #F7F8F5)',
          card: 'var(--bg-surface, #FFFFFF)',
          muted: 'var(--bg-muted, #E8EDE7)',
          border: 'var(--border-subtle, #DCE3DC)',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 3px 0 rgba(6, 78, 59, 0.06), 0 1px 2px -1px rgba(6, 78, 59, 0.04)',
        elevated: '0 10px 25px -5px rgba(6, 78, 59, 0.12), 0 4px 10px -4px rgba(6, 78, 59, 0.06)',
      },
    },
  },
  plugins: [],
}
