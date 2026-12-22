/**
 * Single source of truth for driver accent colours (values only, no logos).
 * Falls back to a neutral telemetry slate for unknown codes.
 */
export const NEUTRAL_DRIVER_COLOR = '#9aa3b2';

export const DRIVER_COLORS: Record<string, string> = {
  // Red Bull Racing
  VER: '#3671c6',
  PER: '#4f84d4',
  // Ferrari
  LEC: '#e80020',
  SAI: '#ff4252',
  // McLaren
  NOR: '#ff8000',
  PIA: '#ff9e3d',
  // Mercedes
  HAM: '#27f4d2',
  RUS: '#00d2be',
  // Aston Martin
  ALO: '#229971',
  STR: '#39b389',
  // Alpine
  GAS: '#0093cc',
  OCO: '#38a8d8',
  // Williams
  ALB: '#64c4ff',
  SAR: '#85d0ff',
  COL: '#85d0ff',
  // RB / Racing Bulls
  TSU: '#6692ff',
  RIC: '#84a8ff',
  LAW: '#84a8ff',
  // Kick Sauber
  BOT: '#52e252',
  ZHOU: '#75eb75',
  // Haas
  HUL: '#b6babd',
  MAG: '#9da3a8',
};

export function getDriverColor(code?: string | null, fallback?: string): string {
  const key = String(code ?? '').trim().toUpperCase();
  return DRIVER_COLORS[key] || fallback || NEUTRAL_DRIVER_COLOR;
}
