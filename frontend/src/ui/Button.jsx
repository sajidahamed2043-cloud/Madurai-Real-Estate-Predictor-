import React from "react";
import Icon from "./Icon";

/**
 * Primary action & control button (`primary` | `secondary` | `quiet` | `danger`).
 */
export function Button({
  variant = "secondary",
  size = "md",
  type = "button",
  loading = false,
  loadingLabel = "",
  disabled = false,
  leadingIcon = "",
  trailingIcon = "",
  className = "",
  children,
  ...rest
}) {
  const isDisabled = Boolean(disabled || loading);
  const sizeClass = size === "sm" ? "ui-btn-sm" : size === "lg" ? "ui-btn-lg" : "";
  const variantClass = `ui-btn-${variant}`;

  return (
    <button
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      className={`ui-btn ${variantClass} ${sizeClass} ${className}`.trim()}
      {...rest}
    >
      {loading ? (
        <span className="ui-btn-busy-dot" aria-hidden="true" />
      ) : leadingIcon ? (
        <Icon name={leadingIcon} size={16} />
      ) : null}
      <span>{loading && loadingLabel ? loadingLabel : children}</span>
      {!loading && trailingIcon ? <Icon name={trailingIcon} size={16} /> : null}
    </button>
  );
}

/**
 * Square icon-only button requiring an accessible `label` (`aria-label` + native `title`).
 */
export function IconButton({
  icon,
  label,
  variant = "secondary",
  type = "button",
  size = 16,
  disabled = false,
  className = "",
  ...rest
}) {
  const variantClass =
    variant === "quiet"
      ? "ui-icon-btn-quiet"
      : variant === "danger"
      ? "ui-icon-btn-danger"
      : "";

  return (
    <button
      type={type}
      disabled={disabled}
      aria-label={label}
      title={label}
      className={`ui-icon-btn ${variantClass} ${className}`.trim()}
      {...rest}
    >
      <Icon name={icon} size={size} />
    </button>
  );
}
