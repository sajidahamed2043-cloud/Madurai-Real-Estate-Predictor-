import React from "react";

/**
 * Flat survey-sheet Card / Section (1px hairline border, zero drop shadow).
 */
export function Card({
  as: Tag = "section",
  title = "",
  subtitle = "",
  serifTitle = false,
  actions = null,
  alt = false,
  className = "",
  bodyClassName = "",
  children,
  ...rest
}) {
  return (
    <Tag
      className={`ui-card ${alt ? "ui-card-alt" : ""} ${className}`.trim()}
      {...rest}
    >
      {(title || subtitle || actions) && (
        <header className="ui-card-header">
          <div>
            {title && (
              <h3
                className={`ui-card-title ${
                  serifTitle ? "ui-card-title-serif" : ""
                }`.trim()}
              >
                {title}
              </h3>
            )}
            {subtitle && <p className="ui-card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div>{actions}</div>}
        </header>
      )}
      <div className={`ui-card-body ${bodyClassName}`.trim()}>{children}</div>
    </Tag>
  );
}

export const Section = Card;

/**
 * Tabular numeric figure display (`headline` enables system-serif 32px display figure).
 */
export function Stat({
  label,
  value,
  unit = "",
  subtext = "",
  badge = null,
  headline = false,
  emphasis = "default",
  align = "left",
  className = "",
}) {
  return (
    <div
      className={`ui-stat ${headline ? "ui-stat-headline" : ""} ${
        emphasis === "accent" ? "ui-stat-accent" : ""
      } ${align === "right" ? "ui-stat-align-right" : ""} ${className}`.trim()}
    >
      <div className="ui-stat-header">
        <span className="ui-stat-label">{label}</span>
        {badge}
      </div>
      <div className="ui-stat-value-row">
        <span className="ui-stat-value">{value}</span>
        {unit && <span className="ui-stat-unit">{unit}</span>}
      </div>
      {subtext && <p className="ui-stat-sub">{subtext}</p>}
    </div>
  );
}

/**
 * Survey-sheet key-value definition list (`items: [{ label, value, id? }]`).
 */
export function KeyValueList({ items = [], className = "" }) {
  return (
    <dl className={`ui-kv-list ${className}`.trim()}>
      {items.map((row, idx) => (
        <div key={row.id || `${row.label}-${idx}`} className="ui-kv-row">
          <dt className="ui-kv-term">{row.label}</dt>
          <dd className="ui-kv-detail">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}

function renderBadgeMarker(tone) {
  switch (tone) {
    case "success":
      return (
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
          <path d="M1.75 5.25L4 7.5L8.25 2.75" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "warning":
      return (
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
          <path d="M5 1.5L9 8.5H1L5 1.5Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
        </svg>
      );
    case "danger":
      return (
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
          <path d="M2.5 2.5L7.5 7.5M7.5 2.5L2.5 7.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      );
    case "info":
      return (
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
          <circle cx="5" cy="5" r="3.6" stroke="currentColor" strokeWidth="1.4" />
          <circle cx="5" cy="5" r="1.2" fill="currentColor" />
        </svg>
      );
    case "neutral":
    default:
      return (
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
          <rect x="2.2" y="2.2" width="5.6" height="5.6" stroke="currentColor" strokeWidth="1.4" />
        </svg>
      );
  }
}

/**
 * Semantic status badge (`neutral` | `success` | `warning` | `danger` | `info`).
 * Pairs text with a distinct geometric shape marker so status never relies on colour alone.
 */
export function Badge({ tone = "neutral", title = "", className = "", children }) {
  const safeTone = ["neutral", "success", "warning", "danger", "info"].includes(tone)
    ? tone
    : "neutral";
  return (
    <span
      title={title || undefined}
      className={`ui-badge ui-badge-${safeTone} ${className}`.trim()}
    >
      {renderBadgeMarker(safeTone)}
      <span>{children}</span>
    </span>
  );
}

/**
 * Hairline horizontal rule with optional uppercase section label.
 */
export function Divider({ label = "", className = "" }) {
  if (label) {
    return (
      <div className={`ui-divider-labeled ${className}`.trim()} role="separator">
        <span className="ui-divider-text">{label}</span>
      </div>
    );
  }
  return <hr className={`ui-divider ${className}`.trim()} />;
}
