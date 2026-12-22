import type { Metadata } from 'next';
import './globals.css';
import WakeBanner from './wake-banner';
export const metadata: Metadata = { title: 'Apex · Telemetry', description: 'Unofficial motorsport telemetry analysis' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en"><body><WakeBanner />{children}</body></html>; }
