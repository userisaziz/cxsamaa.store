/**
 * Editorial canvas tokens for the mobile app (matches the web app's globals.css).
 * The display face is the serif stack; body is the system sans.
 */
export const colors = {
  canvas: "#f5f5f5",
  canvasSoft: "#fafafa",
  ink: "#0c0a09",
  body: "#4e4e4e",
  textMuted: "#777169",
  textSoft: "#a8a29e",
  hairline: "#e7e5e4",
  hairlineStrong: "#d6d3d1",
  surfaceCard: "#ffffff",
  surfaceStrong: "#f0efed",
  primaryPill: "#292524",
  onPrimary: "#ffffff",
  danger: "#dc2626",
  success: "#16a34a",
} as const;

export const fonts = {
  display: "serif",
  body: "System",
} as const;

export const radius = {
  pill: 999,
  md: 8,
  xl: 16,
} as const;

export const space = {
  xs: 8,
  sm: 12,
  base: 16,
  lg: 24,
  xl: 32,
} as const;
