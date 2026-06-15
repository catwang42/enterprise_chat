#! /bin/bash

# Build tailwind css
npx -y tailwindcss@^3.4.10 \
  -c ./tailwind.config.js \
  -i ./src/tailwind.css \
  -o ./src/generated/tailwind.build.css \
  --minify
