import type { Metadata } from 'next';
import '@fontsource/geist/400.css';
import '@fontsource/geist/500.css';
import '@fontsource/geist/600.css';
import '@fontsource/geist/700.css';
import 'maplibre-gl/dist/maplibre-gl.css';
import './styles.css';

export const metadata: Metadata = {
  title: 'EcoSight | Environmental intelligence',
  description: 'Explore satellite imagery, land cover and environmental change.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
