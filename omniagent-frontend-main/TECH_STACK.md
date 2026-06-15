# omniagent-web Tech Stack Documentation

> Comprehensive documentation of the technology stack used in the omniagent-web application

## Table of Contents
- [Core Framework & Language](#core-framework--language)
- [Build & Development Tools](#build--development-tools)
- [Styling Solutions](#styling-solutions)
- [State Management & Data Fetching](#state-management--data-fetching)
- [Authentication & Authorization](#authentication--authorization)
- [UI Components & Design System](#ui-components--design-system)
- [Content Rendering](#content-rendering)
- [Validation](#validation)
- [Internationalization](#internationalization)
- [Testing](#testing)
- [Code Quality](#code-quality)
- [Monitoring & Logging](#monitoring--logging)
- [Architecture Patterns](#architecture-patterns)
- [Development Environment](#development-environment)

---

## Core Framework & Language

### React 18.3.1
- Modern UI framework with React 18 features
- JSX transform (react-jsx) for modern JSX runtime
- No need for explicit React imports in JSX files

### TypeScript 5.6.3
- Primary development language
- Strict mode enabled for enhanced type safety
- ES6 target with ESNext modules
- Comprehensive path aliases configured

### React Router 6.25.1
- Client-side routing library
- Route-based code splitting
- Protected route patterns with authentication

---

## Build & Development Tools

### @web-platform/build-tool ^0.2.8
- **Internal Enterprise tool** for standardized web application builds
- Abstracts webpack configuration
- Provides scripts: `start`, `build`, `serve`
- Enables service worker for PWA capabilities
- Supports CSS modules and relative imports

### Package Manager
- **Yarn** - Primary package manager
- Yarn workspaces support (monorepo structure)

### Module Bundler
- **Webpack** (via web-platform-build-tool)
- Code splitting and lazy loading support
- Development and production optimizations

### TypeScript Compiler
- Target: ES6
- Module: ESNext
- Source maps enabled
- Isolated modules for faster compilation

---

## Styling Solutions

### Tailwind CSS 3.4.17
- Utility-first CSS framework
- Dark mode support (class-based strategy)
- Custom configuration with extensive safelist
- Build script: `tw:build` and `tw:watch`
- Custom green accent color: `#00B14F` (Enterprise brand)
- Glass morphism design patterns

### PostCSS ^8.4.47
- CSS processing pipeline
- Autoprefixer ^10.4.20 for browser compatibility
- PostCSS Loader 7 for webpack integration

### LESS
- CSS preprocessor support
- Component-scoped styles (`.less` files)
- Integrated with web-platform build tool

### CSS Modules
- Enabled via `useStyleModules: true`
- Component-scoped styling
- Prevents style conflicts

---

## State Management & Data Fetching

### @tanstack/react-query ^5.80.7
- Server state management
- Automatic caching and invalidation
- Background refetching
- Optimistic updates support
- Request deduplication

### React Context API
- Application-level state management
- Context providers for shared state
- Organized in `src/context/` directory

### Axios ^1.9.0
- Promise-based HTTP client
- Request/response interceptors
- API service layer integration
- Centralized error handling

---

## Authentication & Authorization

### @web-platform/oauth-client ^2.1.3
- **Internal Enterprise authentication package**
- Provides `ProtectedRoute` component
- JWT-based authentication
- Session management

### jwt-decode ^4.0.0
- Lightweight JWT token parsing
- Client-side token inspection
- No signature verification (server-side responsibility)

### js-cookie ^3.0.5
- Cookie management utility
- Simple API for reading/writing cookies
- Used for session persistence

---

## UI Components & Design System

### @duxton-web/ui ^0.32.1
- **Internal Enterprise design system**
- Pre-built, accessible components
- Consistent design patterns across Enterprise products

### @duxton-web/icons ^3.9.0
- Enterprise's icon library
- Consistent iconography across applications

### @duxton-web/inter ^1.5.0
- Typography system
- Inter font family integration

### @heroicons/react ^2
- Beautiful hand-crafted SVG icons
- Outline and solid variants
- Tree-shakeable imports

### react-icons ^5.5.0
- Popular icon packs aggregator
- FontAwesome, Material Design, etc.
- Consistent API across icon sets

---

## Content Rendering

### react-markdown ^10.1.0
- Markdown to React component rendering
- Extensible with remark/rehype plugins
- Used for chat message formatting

### marked 12.0.2
- Fast markdown parser and compiler
- Lightweight alternative for simple parsing

### remark-gfm ^4.0.1
- GitHub Flavored Markdown support
- Tables, task lists, strikethrough
- Autolink literals

### remark-breaks ^4.0.0
- Converts line breaks to `<br>` tags
- Better chat message formatting

### rehype-raw ^7.0.0
- Parse and render raw HTML in markdown
- Controlled HTML rendering

---

## Validation

### Zod ^3.25.67
- TypeScript-first schema validation
- Runtime type checking
- Type inference for TypeScript
- Form validation and API response validation
- Better error messages than alternatives

---

## Internationalization

### i18n-js 3.9.2
- Lightweight internationalization library
- Translation management
- Locale switching support
- String interpolation

---

## Testing

### Jest ^29.7.0
- JavaScript testing framework
- Snapshot testing support
- Code coverage reporting
- Watch mode for development

### @testing-library/react 14.3.1
- React component testing utilities
- User-centric testing approach
- Queries based on accessibility

### @testing-library/jest-dom ^6.6.3
- Custom Jest matchers for DOM
- Enhanced assertions (toBeInTheDocument, toHaveClass, etc.)

### ts-jest ^29.2.5
- TypeScript preprocessor for Jest
- Isolated modules mode enabled
- Diagnostics disabled for faster execution

### jest-environment-jsdom ^29.7.0
- DOM environment for testing
- Simulates browser environment

### jest-watch-typeahead ^2.2.2
- Enhanced watch mode filtering
- Faster test file/test name selection

### Test Configuration
- Coverage collection from `src/**/*.{js,jsx,ts,tsx}`
- Hooks excluded from coverage
- 100% coverage goal (bail on first failure)
- Code coverage reports: JSON, LCOV, text

---

## Code Quality

### ESLint 8.57.1
- JavaScript and TypeScript linting
- **Style Guides:**
  - Airbnb base configuration
  - TypeScript ESLint recommended rules
  - React recommended rules
  - React JSX runtime

### @typescript-eslint/eslint-plugin ^8.19.1
- TypeScript-specific linting rules
- Type-aware linting

### @typescript-eslint/parser ^8.19.1
- TypeScript parser for ESLint
- Integrated with tsconfig.json

### Prettier ^3.3.3
- Opinionated code formatter
- Integrated with lint-staged
- Consistent code style across team

### lint-staged ^15.2.7
- Pre-commit hook automation
- Runs linting and formatting on staged files
- Faster than running on entire codebase

### Custom ESLint Rules
- React hooks exhaustive-deps: warn
- Unused variables: warn
- No explicit any: warn
- Camelcase: off (for API compatibility)

---

## Monitoring & Logging

### @datadog/browser-logs ^5.23.0
- Frontend logging and monitoring
- Real User Monitoring (RUM)
- Error tracking and reporting
- Performance metrics collection
- Session replay capabilities

---

## Architecture Patterns

### Feature-Based Organization
- Routes organized by feature/domain
- Each feature has its own directory structure
- Colocation of related code

### Layout System
- **HomeLayout** - Main landing page layout
- **ChatLayout** - Chat application wrapper
- **FunnelyticsLayout** - Funnelytics-specific layout
- Reusable layout components for consistent UX

### Component Organization
- **Atomic Design Principles**
  - Small, focused components
  - Component composition
  - Each component in own directory with index.tsx

### Service Layer Pattern
```
services/api/
  ├── hooks/       # Custom React hooks for API calls
  ├── requests/    # API request functions
  └── dto/         # Data Transfer Objects
```

### Custom Hooks Pattern
- Naming convention: `use[Name].ts`
- Single responsibility principle
- Reusable React logic
- TypeScript typed

### Protected Routes
- Authentication-based access control
- Role-based permissions (via oauth-client)
- Automatic redirect to login

### Path Aliases
```
@src/*           → src/*
@components/*    → src/components/*
@routes/*        → src/routes/*
@services/*      → src/services/*
@hooks/*         → src/hooks/*
@context/*       → src/context/*
@helpers/*       → src/helpers/*
@utils/*         → src/utils/*
@constants/*     → src/constants/*
@data/*          → src/data/*
@test/*          → test/*
@gql             → src/gql
```

### Chat Applications
Multiple domain-specific chat agents:
- **Insights Labs** - General analytics insights
- **Country Insights** - Country-specific analytics
- **Instrumentation Validator** - Event tracking validation
- **Medallion Architecture** - Data architecture guidance
- **Finsight** - Financial insights and GL analysis
- **Geo POI** - Point of Interest analytics
- **Root Cause Analysis (RCA)** - Issue investigation
- **StatSig** - Statistical significance testing
- **Data Quality Generator** - Data quality rule generation

Each chat application:
- Uses shared ChatLayout
- Has unique route configuration
- Maintains separate session storage
- Supports different agent types

### Funnelytics
Separate analytics visualization tool with:
- Custom layout (FunnelyticsLayout)
- Multiple sub-routes (build, explore, FAQ, shared)
- Dedicated UI patterns

---

## Development Environment

### SSL Development Server
- Custom hostname: `omniagent-web.example.dev`
- HTTPS via dinghy certificates
- Certificate locations:
  - Key: `~/.dinghy/certs/example.dev.key`
  - Cert: `~/.dinghy/certs/example.dev.crt`

### Service Worker
- Enabled for PWA capabilities
- Offline support
- Asset caching strategies

### Development Scripts
```json
{
  "start": "web-platform-build-tool start",
  "build": "web-platform-build-tool build",
  "serve": "web-platform-build-tool serve",
  "tw:build": "Build Tailwind CSS (minified)",
  "tw:watch": "Watch mode for Tailwind development",
  "test": "Jest with coverage",
  "lint": "ESLint with auto-fix",
  "precommit": "lint-staged"
}
```

### Git Hooks
- Pre-commit: lint-staged
- Automatically formats and lints staged files
- Ensures code quality before commit

---

## Technology Categories Summary

| Category | Primary Technologies |
|----------|---------------------|
| **Framework** | React 18.3.1, TypeScript 5.6.3 |
| **Routing** | React Router 6.25.1 |
| **Styling** | Tailwind CSS 3.4.17, PostCSS, LESS, CSS Modules |
| **State** | TanStack Query 5.80.7, React Context, Axios 1.9.0 |
| **Auth** | @web-platform/oauth-client 2.1.3, JWT |
| **UI** | @duxton-web/ui 0.32.1, @heroicons/react, react-icons |
| **Content** | react-markdown 10.1.0, marked 12.0.2 |
| **Validation** | Zod 3.25.67 |
| **i18n** | i18n-js 3.9.2 |
| **Testing** | Jest 29.7.0, Testing Library 14.3.1 |
| **Quality** | ESLint 8.57.1, Prettier 3.3.3 |
| **Monitoring** | @datadog/browser-logs 5.23.0 |
| **Build** | @web-platform/build-tool 0.2.8, Webpack |

---

## Internal Enterprise Tools

The following packages are **internal Enterprise tools** and may not be available in public registries:

- `@web-platform/build-tool` - Standardized build configuration
- `@web-platform/oauth-client` - Authentication/authorization
- `@duxton-web/ui` - Design system components
- `@duxton-web/icons` - Icon library
- `@duxton-web/inter` - Typography system

These tools provide:
- Consistent patterns across Enterprise web applications
- Pre-configured build optimizations
- Enterprise-specific authentication flows
- Unified design language

---

## Architecture Highlights

### Modern React Practices
- React 18 features and concurrent rendering
- Automatic JSX transform (no React import needed)
- Function components with hooks
- Custom hooks for logic reuse

### TypeScript Best Practices
- Strict mode enabled
- Type inference with Zod
- Path aliases for cleaner imports
- Comprehensive type coverage

### Performance Optimizations
- Code splitting via React Router
- Service worker for caching
- TanStack Query for request deduplication
- Lazy loading of routes

### Developer Experience
- Hot module replacement
- Fast refresh in development
- SSL development server
- Comprehensive linting and formatting
- Pre-commit hooks for quality

### Scalability
- Monorepo structure (yarn workspaces)
- Feature-based organization
- Reusable service layer
- Shared component library
- Multiple domain-specific applications in one codebase

---

## Version Information

**Last Updated:** November 25, 2025

All version numbers listed reflect the current state of `package.json` at the time of documentation.

---

## Additional Resources

- **TypeScript Config:** `tsconfig.json` - Path aliases and compiler options
- **ESLint Config:** `.eslintrc.js` - Linting rules and plugins
- **Tailwind Config:** `tailwind.config.js` - Custom theme and utilities
- **Jest Config:** `jest.config.js` - Test configuration and coverage
- **Build Config:** `web-platform.config.ts` - Build tool configuration
- **Routes:** `src/routes/routes.tsx` - Application routing structure

---

*This documentation is intended to help developers and AI agents understand the complete technology stack of the omniagent-web application.*
