import React, { useId, useRef } from "react";
import Icon from "./Icon";
import { nextRadioIndex, resolveFocusableRadioIndex } from "./segmentedControlLogic";

/**
 * Field wrapper tying `<label htmlFor>` to its control, with optional `hint` and `error`.
 */
export function Field({
  id: providedId,
  label,
  required = false,
  hint = "",
  error = "",
  className = "",
  children,
}) {
  const autoId = useId();
  const id = providedId || `ui-field-${autoId}`;
  const hintId = hint ? `${id}-hint` : null;
  const errorId = error ? `${id}-error` : null;
  const describedBy = [errorId, hintId].filter(Boolean).join(" ") || undefined;

  const enhancedChild =
    React.isValidElement(children) && typeof children.type !== "string"
      ? React.cloneElement(children, {
          id: children.props.id || id,
          invalid: children.props.invalid ?? Boolean(error),
          "aria-describedby": children.props["aria-describedby"] || describedBy,
        })
      : React.isValidElement(children)
      ? React.cloneElement(children, {
          id: children.props.id || id,
          "aria-invalid": Boolean(error) || undefined,
          "aria-describedby": children.props["aria-describedby"] || describedBy,
        })
      : children;

  return (
    <div className={`ui-field ${className}`.trim()}>
      {label && (
        <label htmlFor={id} className="ui-field-label">
          {label}
          {required && (
            <span className="ui-field-req" aria-hidden="true">
              *
            </span>
          )}
        </label>
      )}
      {enhancedChild}
      {error ? (
        <p id={errorId} className="ui-field-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{error}</span>
        </p>
      ) : null}
      {hint ? (
        <p id={hintId} className="ui-field-hint">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function TextInput({
  id,
  invalid = false,
  tabular = false,
  className = "",
  ...rest
}) {
  return (
    <input
      id={id}
      type="text"
      aria-invalid={invalid || undefined}
      className={`ui-input ${invalid ? "ui-input-invalid" : ""} ${
        tabular ? "ui-tabular" : ""
      } ${className}`.trim()}
      {...rest}
    />
  );
}

export function NumberInput({
  id,
  unit = "",
  invalid = false,
  align = "left",
  className = "",
  ...rest
}) {
  return (
    <div
      className={`ui-number-wrap ${
        invalid ? "ui-number-wrap-invalid" : ""
      } ${className}`.trim()}
    >
      <input
        id={id}
        type="number"
        aria-invalid={invalid || undefined}
        style={align === "right" ? { textAlign: "right" } : undefined}
        className="ui-number-input"
        {...rest}
      />
      {unit ? <span className="ui-number-unit">{unit}</span> : null}
    </div>
  );
}

export function Select({
  id,
  invalid = false,
  options = null,
  className = "",
  children,
  ...rest
}) {
  return (
    <div className="ui-select-wrap">
      <select
        id={id}
        aria-invalid={invalid || undefined}
        className={`ui-select ${invalid ? "ui-select-invalid" : ""} ${className}`.trim()}
        {...rest}
      >
        {Array.isArray(options)
          ? options.map((opt) => (
              <option
                key={String(opt.value)}
                value={opt.value}
                disabled={Boolean(opt.disabled)}
              >
                {opt.label}
              </option>
            ))
          : children}
      </select>
      <Icon name="chevron-down" size={16} className="ui-select-chevron" />
    </div>
  );
}

export function Checkbox({
  id: providedId,
  label,
  checked = false,
  disabled = false,
  onChange,
  className = "",
  ...rest
}) {
  const autoId = useId();
  const id = providedId || `ui-chk-${autoId}`;
  return (
    <label
      htmlFor={id}
      className={`ui-check-label ${
        disabled ? "ui-check-label-disabled" : ""
      } ${className}`.trim()}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={onChange}
        className="ui-checkbox-input"
        {...rest}
      />
      <span className="ui-checkbox-box" aria-hidden="true">
        {checked ? <Icon name="check" size={16} /> : null}
      </span>
      <span>{label}</span>
    </label>
  );
}

export function Switch({
  id: providedId,
  label,
  checked = false,
  disabled = false,
  onChange,
  className = "",
  ...rest
}) {
  const autoId = useId();
  const id = providedId || `ui-sw-${autoId}`;
  return (
    <label
      htmlFor={id}
      className={`ui-check-label ${
        disabled ? "ui-check-label-disabled" : ""
      } ${className}`.trim()}
    >
      <input
        id={id}
        type="checkbox"
        role="switch"
        aria-checked={checked}
        checked={checked}
        disabled={disabled}
        onChange={onChange}
        className="ui-switch-input"
        {...rest}
      />
      <span className="ui-switch-track" aria-hidden="true">
        <span className="ui-switch-thumb" />
      </span>
      <span>{label}</span>
    </label>
  );
}

export function SegmentedControl({
  label,
  value,
  options = [],
  onChange,
  disabled = false,
  className = "",
}) {
  const btnRefs = useRef([]);
  const normalizedOpts = options.map((opt) => ({
    ...opt,
    disabled: Boolean(disabled || opt.disabled),
  }));
  const focusableIdx = resolveFocusableRadioIndex(normalizedOpts, value);

  function handleKeyDown(e, index) {
    const nextIdx = nextRadioIndex(normalizedOpts, index, e.key);
    if (nextIdx === null) return;
    e.preventDefault();
    const target = normalizedOpts[nextIdx];
    if (target && !target.disabled && onChange) {
      onChange(target.value);
    }
    const el = btnRefs.current[nextIdx];
    if (el && typeof el.focus === "function") {
      el.focus();
    }
  }

  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={`ui-segmented ${className}`.trim()}
    >
      {normalizedOpts.map((opt, idx) => {
        const isActive = opt.value === value;
        const isTabStop = idx === focusableIdx;
        return (
          <button
            key={String(opt.value)}
            ref={(el) => {
              btnRefs.current[idx] = el;
            }}
            type="button"
            role="radio"
            aria-checked={isActive}
            tabIndex={isTabStop ? 0 : -1}
            disabled={opt.disabled}
            className={`ui-seg-btn ${isActive ? "ui-seg-btn-active" : ""}`}
            onClick={() => !opt.disabled && onChange && onChange(opt.value)}
            onKeyDown={(e) => handleKeyDown(e, idx)}
          >
            {isActive ? <Icon name="check" size={16} /> : null}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}
