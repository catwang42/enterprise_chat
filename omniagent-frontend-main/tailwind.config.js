const path = require('path');

/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    path.join(__dirname, 'src/**/*.{js,jsx,ts,tsx,html}')
  ],
  safelist: [
    // Layout
    'min-h-screen', 'flex', 'flex-col', 'min-h-0', 'h-full', 'w-full', 'pb-8', 'w-dvw', 'h-dvh', 'min-w-dvw', 'min-h-dvh', 'absolute', 'relative', 'min-w-dvw', 'min-h-dvh',
    'min-w-screen', 'min-h-screen', 'w-screen', 'h-screen',
    // Gradients / colors
    'bg-gradient-to-br', 'from-gray-50', 'via-white', 'to-gray-100',
    'dark:from-gray-900', 'dark:via-gray-800', 'dark:to-gray-900',
    'bg-white/80', 'dark:bg-gray-800/80', 'bg-clip-text', 'text-transparent',
    'bg-[#00B14F]', 'text-white',
    // Borders / rings / shadows
    'border-b', 'border-gray-200/50', 'dark:border-gray-700/50', 'shadow-lg',
    'ring-1', 'ring-black', 'ring-opacity-5', 'rounded-md', 'rounded-full',
    // Spacing / layout utilities
    'mx-auto', 'px-4', 'sm:px-6', 'lg:px-8', 'h-16', 'space-x-4', 'space-x-3', 'w-48', 'w-auto', 'h-8', 'w-8', 'px-4', 'py-2',
    // Positioning / z-index
    'relative', 'fixed', 'z-[9998]', 'z-[9999]', 'z-[10000]',
    // Text / typography
    'text-lg', 'font-bold', 'text-sm', 'text-xs', 'text-gray-700', 'text-gray-500',
    'dark:text-gray-300', 'dark:text-gray-400', 'text-red-600', 'dark:text-red-400',
    // Effects / transitions / hover
    'backdrop-blur-sm', 'hover:opacity-80', 'transition-opacity', 'group',
    'group-hover:scale-110', 'transition-transform', 'duration-200', 'hover:bg-opacity-90',
    'hover:bg-gray-100', 'dark:hover:bg-gray-700', 'focus:outline-none',
    // Misc
    'w-px', 'bg-gray-300', 'dark:bg-gray-600',
    // Overflow
    'overflow-y-auto', 'overflow-y-hidden', 'overflow-y-visible', 'overflow-y-scroll', 'overflow-y-clip', 'overflow-y-none', 'overflow-y-x-auto', 'overflow-y-x-hidden', 'overflow-y-x-visible', 'overflow-y-x-scroll', 'overflow-y-x-clip', 'overflow-y-x-none',
    'overflow-x-auto', 'overflow-x-hidden', 'overflow-x-visible', 'overflow-x-scroll', 'overflow-x-clip', 'overflow-x-none',
    'overflow-auto', 'overflow-hidden', 'overflow-visible', 'overflow-scroll', 'overflow-clip', 'overflow-none',
    'overflow-x-auto', 'overflow-x-hidden', 'overflow-x-visible', 'overflow-x-scroll', 'overflow-x-clip', 'overflow-x-none',
    'overflow-y-auto', 'overflow-y-hidden', 'overflow-y-visible', 'overflow-y-scroll', 'overflow-y-clip', 'overflow-y-none',
    'overflow-x-auto', 'overflow-x-hidden', 'overflow-x-visible', 'overflow-x-scroll', 'overflow-x-clip', 'overflow-x-none',
    'overflow-auto', 'overflow-hidden', 'overflow-visible', 'overflow-scroll', 'overflow-clip', 'overflow-none',
    'overflow-x-auto', 'overflow-x-hidden', 'overflow-x-visible', 'overflow-x-scroll', 'overflow-x-clip', 'overflow-x-none',
    'overflow-y-auto', 'overflow-y-hidden', 'overflow-y-visible', 'overflow-y-scroll', 'overflow-y-clip', 'overflow-y-none',

    // Data Agent locked indicator colors
    'from-purple-400', 'to-blue-500', 'from-purple-100', 'to-blue-100',
    'dark:from-purple-900/30', 'dark:to-blue-900/30',
    'border-purple-200', 'dark:border-purple-700',
    // Glass effect design with green accents
    'border-[#00B14F]', 'text-[#00B14F]', 'bg-transparent', 'stroke-2',
    'backdrop-blur-3xl', 'backdrop-blur-xl', 'backdrop-blur-sm',
    'border-[#00B14F]/50', 'border-[#00B14F]/60', 'shadow-[#00B14F]/20', 'shadow-[#00B14F]/30',
    'bg-white/20', 'bg-white/30', 'bg-white/40', 'bg-white/15', 'bg-white/25', 'bg-white/35', 'bg-white/10', 'bg-white/5',
    'border-white/40', 'border-white/30', 'border-white/10',
    'bg-[#00B14F]/5', 'bg-[#00B14F]/8', 'bg-[#00B14F]/10', 'bg-[#00B14F]/12', 'bg-[#00B14F]/15',
    'via-[#00B14F]/3', 'via-[#00B14F]/5', 'via-[#00B14F]/6', 'via-[#00B14F]/8', 'via-[#00B14F]/10', 'via-[#00B14F]/12',
    'from-[#00B14F]/15', 'to-[#00B14F]/4', 'group-hover:drop-shadow-lg',
    'group-hover:flex', 'group-focus-within:flex',
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter Variable', 'Inter', 'Arial', 'sans-serif'],
      },
      backgroundImage: {
        'gradient-radial': 'radial-gradient(var(--tw-gradient-stops))',
        'gradient-conic': 'conic-gradient(from 180deg at 50% 50%, var(--tw-gradient-stops))',
      },
    },
  },
  plugins: [],
};
