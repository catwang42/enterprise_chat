import React, { useEffect, useRef } from 'react';
import {
  ArrowRightIcon,
  BoltIcon,
  SparklesIcon,
  DocumentTextIcon,
  CircleStackIcon,
  ArrowTrendingUpIcon,
} from '@heroicons/react/24/outline';
import type { ActionType } from '../types';
import './HomePage.css';

const MOTIVATIONAL_PROMPTS = [
  'Ready to supercharge a campaign?',
  "Let's turn your data into impact.",
  'What are we optimising today?',
  'Your next best-performing campaign starts here.',
  'Every great campaign begins with the right insight.',
  "Turn yesterday's data into tomorrow's wins.",
  "Let's find what's working — and amplify it.",
  'Small optimisations, big results. Where do we start?',
  "Your audience is waiting — let's reach them smarter.",
  "One insight can change everything — let's find it.",
  "Let's make every push notification count.",
  "Data in, impact out. Let's get started.",
];

const FEATURES = [
  {
    id: 'energon',
    title: 'Energon',
    description:
      'Analyze push campaign performance with AI-powered recommendations to optimize reach, engagement, and conversions.',
    status: 'active' as const,
    statusLabel: 'Beta',
    icon: <BoltIcon />,
    gradient: 'linear-gradient(135deg, #7c3aed, #2563eb)',
  },
  {
    id: 'mystique-pro',
    title: 'Mystique Pro',
    description:
      'Generate AI-tailored push notifications for your target audience with intelligent content optimization.',
    status: 'locked' as const,
    statusLabel: 'Coming Soon',
    icon: <SparklesIcon />,
    gradient: 'linear-gradient(135deg, #2563eb, #0891b2)',
  },
  {
    id: 'content-library',
    title: 'Content Library',
    description:
      'Centralized hub for brand assets and historical campaign data with intelligent search and deeper insights.',
    status: 'locked' as const,
    statusLabel: 'Coming Soon',
    icon: <DocumentTextIcon />,
    gradient: 'linear-gradient(135deg, #0891b2, #0d9488)',
  },
];

const WORKFLOW = [
  {
    step: '01',
    icon: <CircleStackIcon />,
    title: 'Connect Data',
    description:
      'Import campaign data and performance metrics from your existing tools.',
  },
  {
    step: '02',
    icon: <SparklesIcon />,
    title: 'AI Analysis',
    description:
      'Our AI engine analyzes patterns and generates actionable insights.',
  },
  {
    step: '03',
    icon: <ArrowTrendingUpIcon />,
    title: 'Optimize & Scale',
    description:
      'Implement recommendations and watch your campaigns perform better.',
  },
];

interface HomePageProps {
  userName: string;
  promptIndex: number;
  onActionClick: (action: ActionType) => void;
}

export default function HomePage({
  userName,
  promptIndex,
  onActionClick,
}: HomePageProps) {
  const topRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    topRef.current?.scrollIntoView({ behavior: 'instant', block: 'start' });
  }, []);

  return (
    <div className="hp-root" ref={topRef}>
      {/* ── Atmospheric background (shared across all sections) ── */}
      <div className="hp-bg">
        <div className="hp-bg__dot-grid" />
        <div className="hp-bg__line-grid" />
        <div className="ma-orb-1 hp-orb-1" />
        <div className="ma-orb-2 hp-orb-2" />
        <div className="ma-orb-3 hp-orb-3" />
        <div className="ma-orb-4 hp-orb-4" />
        <div className="hp-bg__vignette" />
      </div>

      {/* ════════════════════════════════════════════════════════
          HERO SECTION
      ════════════════════════════════════════════════════════ */}
      <section className="hp-hero">
        {/* Robot watermark */}
        <div className="hp-robot-wrap" aria-hidden="true">
          <img src="/images/robot-bg.png" alt="" className="hp-robot" />
        </div>

        {/* Focal glow */}
        <div className="hp-focal-glow" />

        {/* Top edge beam */}
        <div className="hp-beam" />

        {/* Pulse rings */}
        <div className="hp-pulse-rings" aria-hidden="true">
          <div className="ma-pulse-ring-1" />
          <div className="ma-pulse-ring-2" />
          <div className="ma-pulse-ring-3" />
        </div>

        {/* Hero content */}
        <div className="hp-hero__content">
          {/* Greeting badge */}
          <div className="ma-enter ma-enter-1 hp-status-badge">
            <span className="hp-status-dot" />
            <span className="hp-status-text">
              {userName ? `Hello ${userName}!` : 'Hello!'}
            </span>
          </div>

          {/* Eyebrow — product name */}
          <p className="ma-enter ma-enter-2 hp-eyebrow">Marketing AI</p>

          {/* Main headline */}
          <h1 className="ma-enter ma-enter-2 hp-headline">
            <span className="hp-headline__gradient">AI-Powered Marketing</span>
            <br />
            <span className="hp-headline__plain">That Actually Works</span>
          </h1>

          {/* Motivational prompt */}
          <p className="ma-enter ma-enter-3 hp-subheadline">
            {MOTIVATIONAL_PROMPTS[promptIndex]}
          </p>

          {/* Stats strip — proof before CTA */}
          <div className="ma-enter ma-enter-4 hp-stats">
            {[
              {
                value: '~6x',
                label: 'Faster Content Generation',
                sub: '20 min → 3.4 min',
              },
              { value: '+10%', label: 'GMV Uplift', sub: 'per 1M comms sent' },
              {
                value: '+5%',
                label: 'Engagement Uplift',
                sub: 'open rate & clicks',
              },
            ].map((stat, i) => (
              <div key={i} className="hp-stat">
                <div className="hp-stat__value">{stat.value}</div>
                <div className="hp-stat__label">{stat.label}</div>
                <div className="hp-stat__sub">{stat.sub}</div>
              </div>
            ))}
          </div>

          {/* Primary CTA */}
          <div className="ma-enter ma-enter-5 hp-ctas">
            <button
              className="hp-cta-primary"
              onClick={() => onActionClick('comms-report')}
            >
              <BoltIcon className="hp-cta__icon" />
              Launch Energon
              <ArrowRightIcon className="hp-cta__arrow" />
            </button>
            {/* Demoted locked CTA */}
            <div className="hp-cta-coming-soon">
              <SparklesIcon className="hp-cta-coming-soon__icon" />
              <span>Mystique Pro — Coming Soon</span>
            </div>
          </div>
        </div>
      </section>

      {/* ════════════════════════════════════════════════════════
          FEATURES SECTION
      ════════════════════════════════════════════════════════ */}
      <section className="hp-features">
        <div className="hp-section">
          <div className="hp-section__header">
            <h2 className="hp-section__title">Three Tools. One Platform.</h2>
            <p className="hp-section__subtitle">
              Everything you need to create, analyze, and optimize your
              marketing campaigns.
            </p>
          </div>

          <div className="hp-feature-grid">
            {FEATURES.map((feature) => (
              <div
                key={feature.id}
                onClick={
                  feature.status === 'active'
                    ? () =>
                        onActionClick(
                          feature.id === 'energon'
                            ? 'comms-report'
                            : 'content-buddy',
                        )
                    : undefined
                }
                className={`hp-feature-card ${feature.status === 'active' ? 'hp-feature-card--active' : 'hp-feature-card--locked'}`}
              >
                {/* Status badge */}
                <div className="hp-feature-card__badge">
                  {feature.status === 'active' ? (
                    <div className="hp-feature-badge--active">
                      <span className="hp-feature-badge__dot" />
                      <span className="hp-feature-badge__label hp-feature-badge__label--active">
                        {feature.statusLabel}
                      </span>
                    </div>
                  ) : (
                    <div className="hp-feature-badge--locked">
                      <span className="hp-feature-badge__label hp-feature-badge__label--locked">
                        {feature.statusLabel}
                      </span>
                    </div>
                  )}
                </div>

                {/* Icon */}
                <div
                  className={`hp-feature-card__icon${feature.status !== 'active' ? ' hp-feature-card__icon--locked' : ''}`}
                  style={{ background: feature.gradient }}
                >
                  {feature.icon}
                </div>

                {/* Title */}
                <h3 className="hp-feature-card__title">{feature.title}</h3>

                {/* Description */}
                <p className="hp-feature-card__desc">{feature.description}</p>

                {/* CTA */}
                {feature.status === 'active' && (
                  <div className="hp-feature-card__cta">
                    <span className="hp-feature-card__cta-text">
                      Launch Platform
                    </span>
                    <ArrowRightIcon className="hp-feature-card__cta-icon" />
                  </div>
                )}

                {/* Hover corner glow */}
                {feature.status === 'active' && (
                  <div className="hp-feature-card__glow" />
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ════════════════════════════════════════════════════════
          HOW IT WORKS SECTION
      ════════════════════════════════════════════════════════ */}
      <section className="hp-workflow">
        <div className="hp-section">
          <div className="hp-section__header">
            <h2 className="hp-section__title">How It Works</h2>
            <p className="hp-section__subtitle">
              From data to decisions in three simple steps.
            </p>
          </div>

          <div className="hp-workflow__grid">
            {WORKFLOW.map((item, index) => (
              <div key={index} className="hp-workflow-step">
                {/* Connector line to next step (desktop only) */}
                {index < WORKFLOW.length - 1 && (
                  <div className="hp-workflow-step__connector" />
                )}

                {/* Step number */}
                <div className="hp-workflow-step__number">
                  <span>{item.step}</span>
                </div>

                {/* Icon */}
                <div className="hp-workflow-step__icon">
                  <div className="hp-workflow-step__icon-box">{item.icon}</div>
                </div>

                <h3 className="hp-workflow-step__title">{item.title}</h3>
                <p className="hp-workflow-step__desc">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ════════════════════════════════════════════════════════
          FOOTER
      ════════════════════════════════════════════════════════ */}
      <footer className="hp-footer">
        <div className="hp-footer__divider" />
        <div className="hp-footer__links">
          <a
            href="https://docs.google.com/presentation/d/1Jbdi29rNI9kgDr6_ML6JaFk3j_DQEDM_a5fqNirWL7Q/edit?slide=id.g3cfb1bc8a69_0_342#slide=id.g3cfb1bc8a69_0_342"
            target="_blank"
            rel="noopener noreferrer"
            className="hp-footer__link"
          >
            Marketing AI NPI
          </a>
          <a
            href="https://example.enterprise.slack.com/archives/C08FQSQ0ELV"
            target="_blank"
            rel="noopener noreferrer"
            className="hp-footer__link"
          >
            #ask-camartech
          </a>
        </div>
        <p className="hp-footer__credit">Brought to you by CAMARTECH 💚</p>
      </footer>
    </div>
  );
}
