import { CM_PER_INCH, KG_PER_POUND, displayMeasurement } from './vitalUnits.ts'
import type { PortalVitalSummary } from './types'

export function formatPortalVitalReadings(vital: PortalVitalSummary): string[] {
  const items: string[] = []
  if (vital.systolic_bp !== null && vital.diastolic_bp !== null) {
    items.push(`Blood pressure: ${vital.systolic_bp}/${vital.diastolic_bp} mmHg`)
  }
  if (vital.heart_rate !== null) items.push(`Heart rate: ${vital.heart_rate} bpm`)
  if (vital.respiratory_rate !== null) {
    items.push(`Breathing rate: ${vital.respiratory_rate} breaths/min`)
  }
  if (vital.temperature_c !== null) {
    items.push(`Temperature: ${vital.temperature_c} °C`)
  }
  if (vital.oxygen_saturation !== null) {
    items.push(`Oxygen saturation: ${vital.oxygen_saturation}%`)
  }
  if (vital.height_cm !== null) items.push(`Height: ${displayMeasurement(vital.height_cm, CM_PER_INCH)} in`)
  if (vital.weight_kg !== null) items.push(`Weight: ${displayMeasurement(vital.weight_kg, KG_PER_POUND)} lb`)
  return items
}

