export function reconcileLandType(current, context) {
  const allowed = context?.allowed_land_types || [];
  if (allowed.includes(current)) return current;
  return allowed.length === 1 ? allowed[0] : "";
}

export function landTypeOptions(context) {
  return (context?.allowed_land_types || []).map(type => ({
    value: type, label: `${type} (${Math.round(Number(context.land_type_shares?.[type] || 0) * 100)}% of parcels)`,
  }));
}
