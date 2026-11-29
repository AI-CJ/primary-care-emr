export const CM_PER_INCH = 2.54
export const KG_PER_POUND = 0.45359237

export function displayMeasurement(metric: number, metricPerUnit: number): number {
  const value = metric / metricPerUnit
  return value < 0.01 ? Number(value.toPrecision(2)) : Number(value.toFixed(2))
}

export function storedMeasurement(input: number | null, metricPerUnit: number, original?: number | null): number | null {
  if (input === null) return null
  // An unrelated edit must preserve the full precision of an existing measurement.
  if (original != null && input === displayMeasurement(original, metricPerUnit)) return original
  return input * metricPerUnit
}
