import React from "react";

/**
 * Hand-written offline-safe stroke SVG icons (16px and 20px).
 * Zero external icon libraries or CDNs.
 */
export const ICON_NAMES = Object.freeze([
  "chevron-down",
  "chevron-right",
  "close",
  "info",
  "warning",
  "check",
  "external-link",
  "download",
  "refresh",
  "filter",
  "map-pin",
  "layers",
  "key",
  "search",
  "file-text",
]);

function renderPaths(name) {
  switch (name) {
    case "chevron-down":
      return <path d="M4.5 6.75L10 12.25L15.5 6.75" />;
    case "chevron-right":
      return <path d="M7.25 4.5L12.75 10L7.25 15.5" />;
    case "close":
      return (
        <>
          <path d="M5 5L15 15" />
          <path d="M15 5L5 15" />
        </>
      );
    case "info":
      return (
        <>
          <circle cx="10" cy="10" r="7.5" />
          <path d="M10 9V14" />
          <circle cx="10" cy="6.25" r="0.6" fill="currentColor" stroke="none" />
        </>
      );
    case "warning":
      return (
        <>
          <path d="M10 3L18 17H2L10 3Z" />
          <path d="M10 8.25V12.25" />
          <circle cx="10" cy="14.75" r="0.7" fill="currentColor" stroke="none" />
        </>
      );
    case "check":
      return <path d="M4 10.5L8.25 14.75L16 5.75" />;
    case "external-link":
      return (
        <>
          <path d="M11.5 3.5H16.5V8.5" />
          <path d="M9 11L16.5 3.5" />
          <path d="M14.5 11.5V16.5H3.5V5.5H8.5" />
        </>
      );
    case "download":
      return (
        <>
          <path d="M10 3.5V12.75" />
          <path d="M6.25 9.25L10 13L13.75 9.25" />
          <path d="M3.5 16.25H16.5" />
        </>
      );
    case "refresh":
      return (
        <>
          <path d="M16.5 5V9H12.5" />
          <path d="M16.1 12.5A6.75 6.75 0 1 1 14.9 6.2L16.5 9" />
        </>
      );
    case "filter":
      return <path d="M3 4.5H17L11.75 10.75V15.5L8.25 17V10.75L3 4.5Z" />;
    case "map-pin":
      return (
        <>
          <path d="M10 17.5C10 17.5 15.75 12.2 15.75 8.25A5.75 5.75 0 0 0 4.25 8.25C4.25 12.2 10 17.5 10 17.5Z" />
          <circle cx="10" cy="8.25" r="2" />
        </>
      );
    case "layers":
      return (
        <>
          <path d="M10 3L17.5 7L10 11L2.5 7L10 3Z" />
          <path d="M2.5 11L10 15L17.5 11" />
          <path d="M2.5 14.25L10 18.25L17.5 14.25" />
        </>
      );
    case "key":
      return (
        <>
          <circle cx="6.75" cy="10" r="3.5" />
          <path d="M10.25 10H17.25" />
          <path d="M14.5 10V12.75" />
          <path d="M17 10V13.25" />
        </>
      );
    case "search":
      return (
        <>
          <circle cx="9" cy="9" r="5.5" />
          <path d="M13.25 13.25L17 17" />
        </>
      );
    case "file-text":
    default:
      return (
        <>
          <path d="M5 2.75H12.25L15.75 6.25V17.25H5V2.75Z" />
          <path d="M12 2.75V6.5H15.75" />
          <path d="M7.5 10H13.25" />
          <path d="M7.5 13H13.25" />
        </>
      );
  }
}

export default function Icon({ name, size = 16, title = "", className = "" }) {
  const px = size === 20 ? 20 : 16;
  return (
    <svg
      width={px}
      height={px}
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`ui-icon ${className}`.trim()}
      role={title ? "img" : undefined}
      aria-label={title || undefined}
      aria-hidden={title ? undefined : "true"}
    >
      {title ? <title>{title}</title> : null}
      {renderPaths(name)}
    </svg>
  );
}
