import React from 'react';
import { NEUTRAL_DRIVER_COLOR } from '../lib/driverColors';

export type CarIconProps = {
  /** Accent tint from the single driver-color map (values only, no logos). */
  color?: string;
  /** Width/height in pixels. Default 20. */
  size?: number;
  /** Accessible label when identifying a driver. Omit for decorative icons. */
  label?: string;
  className?: string;
};

/**
 * Original generic open-wheel race car silhouette (top-down view).
 * Pure geometric primitives authored in-repo — no traced or copied team marks.
 */
export default function CarIcon({
  color = NEUTRAL_DRIVER_COLOR,
  size = 20,
  label,
  className,
}: CarIconProps) {
  const decorative = !label;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      role={decorative ? undefined : 'img'}
      aria-label={decorative ? undefined : label}
      aria-hidden={decorative ? true : undefined}
      style={{ display: 'inline-block', flexShrink: 0, verticalAlign: 'middle' }}
    >
      {/* Four tyres */}
      <rect x="4" y="4.5" width="3.2" height="5" rx="1" fill="currentColor" opacity="0.88" />
      <rect x="16.8" y="4.5" width="3.2" height="5" rx="1" fill="currentColor" opacity="0.88" />
      <rect x="3.5" y="14.5" width="3.6" height="5.5" rx="1" fill="currentColor" opacity="0.88" />
      <rect x="16.9" y="14.5" width="3.6" height="5.5" rx="1" fill="currentColor" opacity="0.88" />

      {/* Front wing */}
      <rect x="6" y="1.8" width="12" height="2" rx="0.8" fill={color} />

      {/* Body / nose / sidepods */}
      <path
        d="M12 2.6 L13.7 7.5 L15.4 9.5 L15.2 17 L13.3 19.6 H10.7 L8.8 17 L8.6 9.5 L10.3 7.5 Z"
        fill={color}
        stroke="rgba(255,255,255,0.22)"
        strokeWidth="0.6"
      />

      {/* Cockpit opening */}
      <rect x="10.6" y="10.2" width="2.8" height="4.2" rx="1.2" fill="#07080b" />

      {/* Rear wing */}
      <rect x="6.6" y="20" width="10.8" height="2.2" rx="0.8" fill={color} />
    </svg>
  );
}
