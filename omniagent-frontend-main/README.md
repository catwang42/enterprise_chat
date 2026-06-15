# Starter Rest V3

A React-based UI template project built with modern web technologies and internal web platform components.

## Prerequisites

- Node.js (Latest LTS version recommended)
- Yarn package manager
- Generate Gitlab Token and bind it into environment variable `GITLAB_NPM_TOKEN` (to be read in the `.npmrc` file, the variable should be located in ~/.zshrc)

## Getting Started

1. Install dependencies:

```bash
yarn install
```

2. Start the development server:

```bash
yarn start
```

3. Build for production:

```bash
yarn build
```

4. Serve the production build:

```bash
yarn serve
```

## Available Scripts

- `yarn start` - Starts the development server
- `yarn build` - Builds the app for production
- `yarn serve` - Serves the production build
- `yarn test` - Runs the test suite with coverage
- `yarn lint` - Runs ESLint to check code quality
- `yarn performance-test:dev` - Runs performance tests in development environment
- `yarn performance-test:staging` - Runs performance tests in staging environment

## Project Structure

```
├── src/                    # Source files
│   ├── components/         # Reusable UI components
│   │   ├── AppHeader/     # Header component
│   │   │   ├── index.tsx  # Component implementation
│   │   │   └── index.less # Component styles
│   │   ├── AppSider/      # Sidebar component
│   │   │   ├── index.tsx
│   │   │   └── index.less
│   │   ├── ErrorMessage/  # Error display component
│   │   │   ├── index.tsx
│   │   │   └── index.less
│   │   └── Spinner/       # Loading spinner component
│   │       ├── index.tsx
│   │       └── index.less
│   ├── context/           # React Context providers
│   │   └── ThemeContext.tsx # Theme context provider
│   ├── hooks/             # Custom React hooks
│   │   └── useOpen.ts     # Hook for managing open/close state
│   ├── constants/         # Application constants and configuration
│   │   └── appConfigs.ts  # Application configuration constants
│   ├── helpers/           # Helper functions and utilities
│   │   ├── loginHelper.ts    # Authentication helper functions
│   │   ├── notificationHelper.ts # Notification handling
│   │   ├── apiHelper.ts      # API request helpers
│   │   └── envHelper.ts      # Environment configuration helpers
│   ├── layouts/           # Page layout components
│   │   ├── home/         # Home page components
│   │   │   └── index.tsx # Home page implementation
│   │   ├── login/        # Login page components
│   │   │   ├── components/       # Login-specific components
│   │   │   │   └── LoginForm/   # Login form component
│   │   │   │       └── index.tsx
│   │   │   │       └── index.less
│   │   │   ├── index.test.tsx   # Login page tests
│   │   │   ├── index.tsx        # Login page implementation
│   │   │   └── index.less       # Login page styles
│   │   ├── driver/       # Driver-related pages
│   │   │   ├── create/         # Driver creation page
│   │   │   │   └── index.tsx
│   │   │   ├── list/          # Driver listing page
│   │   │   │   └── index.tsx
│   │   │   └── update/        # Driver update page
│   │   │   └── index.tsx
│   │   ├── not-found/    # 404 page components
│   │   │   └── index.tsx # 404 page implementation
│   │   ├── routes.tsx    # Route configuration
│   │   └── index.tsx     # Route initialization
│   ├── services/          # API services and external integrations
│   │   ├── api/          # API client and endpoints
│   │   │   ├── hooks/    # Custom React hooks for API calls
│   │   │   │   └── index.ts # Hook exports
│   │   │   ├── requests/ # API request functions
│   │   │   │   └── index.ts # Request function exports
│   │   │   └── dto/      # Data Transfer Objects
│   │   │       └── index.ts # DTO type definitions
│   │   └── update-worker/# Service worker for updates
│   ├── types/             # TypeScript type definitions
│   │   ├── common.ts     # Common type definitions
│   │   └── login.ts      # Login-related types
│   ├── typings/           # Additional type declarations
│   ├── utils/             # Utility functions and helpers
│   │   └── stringUtil.ts # String manipulation utilities
│   ├── App.tsx            # Main application component
│   ├── index.tsx          # Application entry point
│   └── globalStyles.less  # Global styles
├── public/                # Static files
├── test/                 # Test files
├── web-platform.config.ts # Web platform configuration
├── tsconfig.json         # TypeScript configuration
├── jest.config.js        # Jest test configuration
├── .eslintrc.js         # ESLint configuration
├── .npmrc               # NPM configuration
├── .gitignore           # Git ignore rules
├── .grab-release-rc     # Release configuration
└── config.json          # Application configuration
```

## Developer Guide

### Folder Structure Guidelines

#### 1. Components (`src/components/`)

- Place all reusable UI components here
- Each component should have its own directory with:
  - `index.tsx` - Component implementation
  - `index.less` - (optional) Component styles
  - `index.test.tsx` (optional) - Component tests
- Follow atomic design principles:
  - Keep components small and focused

#### 2. Routes (`src/routes/`)

- Organize by feature/domain
- Each route should have its own directory containing:
  - `index.tsx` - Main route component
  - `index.less` - (optional) Route-specific styles
  - `components/` - Route-specific components
  - `index.test.tsx` - (optional) Route tests
- Keep route components focused on layout and composition
- Move business logic to services or hooks

#### 3. Services (`src/services/`)

- API-related code goes in `services/api/`
  - `hooks/` - Custom React hooks for API calls
  - `requests/` - API request functions
  - `dto/` - Data Transfer Objects and type definitions
- External service integrations should have their own directory
- Keep service logic pure and testable

#### 4. Helpers and Utils

- `src/helpers/` - Domain-specific helper functions
- `src/utils/` - Generic utility functions
- Keep functions pure and well-documented
- Include unit tests for complex utilities

#### 5. Types (`src/types/`)

- Place TypeScript type definitions here
- Organize by domain/feature
- Keep types close to their implementation

#### 6. Constants (`src/constants/`)

- Application-wide constants
- Configuration values
- Environment-specific settings

#### 7. Layouts (`src/layouts/`)

- Page layout components
- Common layout patterns
- Layout-specific styles

#### 8. Hooks (`src/hooks/`)

- Custom React hooks for shared logic
- Each hook should be in its own file
- Follow naming convention: `use[Name].ts`
- Include TypeScript types for parameters and return values
- Keep hooks focused on a single responsibility
- Consider creating tests for complex hooks

#### 9. Context (`src/context/`)

- Place all context providers here
- Each context should have its own file
- Follow naming convention: `[Name]Context.tsx`
- Include TypeScript types for context values
- Keep contexts focused on specific concerns

Remember to maintain consistency with these guidelines across the project to ensure code maintainability and scalability.

## Best Practices

### Component Development

- Follow atomic design principles for component organization
- Keep components small, focused, and reusable
- Use TypeScript for type safety and better developer experience
- Implement proper prop validation and documentation
- Include unit tests for complex components
- Use CSS-in-JS or LESS modules for component styling

### State Management

- Use React Context for global state management
- Keep context providers focused and minimal
- Implement proper state initialization and cleanup
- Use custom hooks for complex state logic
- Consider performance implications of context updates
- Document context usage and requirements

### API Integration

- Use React Query for data fetching and caching
- Implement proper error handling and loading states
- Keep API calls in dedicated service files
- Use TypeScript interfaces for API responses
- Implement proper request/response validation

### Code Organization

- Follow the established folder structure
- Keep related files close to their implementation
- Use index files for clean exports
- Maintain consistent file naming conventions
- Group related functionality together
- Keep files focused and maintainable
- Document complex logic and business rules

## Internal Components

- [@web-platform/build-tool](https://gitlab.example.net/chroma/web-platform/-/tree/master/modules/build-tool) - Build tool for web platform projects
- [@web-platform/oauth-client](https://gitlab.example.net/chroma/web-platform/-/tree/master/components/oauth-client) - Authentication component
- [@duxton-web/ui](https://duxton-web.pages.example.net/ui) - UI component library

## Key Dependencies

- React 18
- TypeScript
- React Router v6
- React Query
- Zod for schema validation
- Jest and Testing Library for testing
