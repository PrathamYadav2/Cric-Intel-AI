import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#050814',
        navy: {
          950: '#070B18',
          900: '#0B1224',
          850: '#0E172E',
          800: '#111C38',
          700: '#18274B',
        },
        electric: {
          400: '#38BDF8',
          500: '#0EA5E9',
          600: '#2563EB',
          700: '#1D4ED8',
        },
      },
      fontFamily: {
        sans: [
          'Inter',
          'Plus Jakarta Sans',
          'system-ui',
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'sans-serif',
        ],
        mono: [
          'JetBrains Mono',
          'ui-monospace',
          'SFMono-Regular',
          'Menlo',
          'Consolas',
          'monospace',
        ],
      },
      boxShadow: {
        'blue-glow': '0 0 28px -6px rgba(56, 189, 248, 0.24)',
        'card-subtle': '0 10px 30px -12px rgba(2, 6, 23, 0.75)',
      },
    },
  },
  plugins: [],
};

export default config;
