/**
 * Design system: ElevenLabs, from apps/mobile/DESIGN.md (community DESIGN.md, shadcn.io; not official).
 * Locked: DESIGN.md is the system for this app. Values below are its tokens, converted to React Native.
 *
 * Substitutions, as the spec allows: the display face Waldenburg is licensed, so the system serif stands
 * in for it at weight 300; Inter is the system sans until it is loaded.
 */
import { Platform } from "react-native";

export const colors = {
  canvas: "#f5f5f5", // the off-white ground
  canvasSoft: "#fafafa",
  panel: "#ffffff", // surface-card
  surfaceStrong: "#f0efed",
  ink: "#0c0a09",
  ink2: "#292524", // body-strong
  body: "#4e4e4e",
  muted: "#777169",
  mutedSoft: "#a8a29e",
  rule: "#e7e5e4", // hairline
  ruleStrong: "#d6d3d1", // hairline-strong
  primary: "#292524", // the near-black ink pill
  primaryActive: "#0c0a09",
  onPrimary: "#ffffff",
  accent: "#292524", // the ElevenLabs system has no saturated accent: the ink pill carries the action
  accentInk: "#ffffff",
  cool: "#292524", // readings use the ink: no second colour
  bad: "#dc2626", // semantic-error
  ok: "#16a34a", // semantic-success
  gradientMint: "#a7e5d3", // decorative only: never fills or text
} as const;

export const fonts = {
  display: Platform.select({ ios: "Times New Roman", android: "serif", default: "serif" }) as string, // Waldenburg, 300
  body: Platform.select({ ios: "System", android: "sans-serif", default: "system-ui" }) as string, // Inter
  measured: Platform.select({ ios: "Menlo", android: "monospace", default: "monospace" }) as string, // figures only
} as const;

export const radius = {
  xs: 4,
  sm: 6,
  md: 8, // form inputs
  lg: 12, // compact cards
  xl: 16, // feature and panel cards
  pill: 9999, // every CTA
} as const;

export const space = {
  xxs: 4,
  xs: 8,
  sm: 12,
  base: 16,
  md: 20,
  lg: 24,
  xl: 32,
  xxl: 48,
} as const;
