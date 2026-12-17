import React from "react";

/**
 * Survey-sheet DataTable with sticky header, right-aligned tabular numeric columns,
 * dedicated horizontal-scroll container, and an empty-row slot.
 *
 * `columns`: `[{ key, header, numeric?: boolean, render?: (row, index) => ReactNode }]`
 */
export default function DataTable({
  caption = "Data table",
  columns = [],
  rows = [],
  rowKey = (row, idx) => row?.id ?? idx,
  empty = "No rows to display.",
  maxHeight = "",
  className = "",
}) {
  return (
    <div
      className={`ui-table-scroll ${className}`.trim()}
      role="region"
      aria-label={caption}
      tabIndex={0}
      style={maxHeight ? { maxHeight, overflowY: "auto" } : undefined}
    >
      <table className="ui-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={col.numeric ? "ui-col-num" : undefined}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={Math.max(columns.length, 1)} className="ui-table-empty">
                {empty}
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => (
              <tr key={rowKey(row, idx)}>
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={col.numeric ? "ui-col-num" : undefined}
                  >
                    {typeof col.render === "function"
                      ? col.render(row, idx)
                      : row?.[col.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
