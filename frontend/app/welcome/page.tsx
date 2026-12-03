'use client';

import Link from 'next/link';
import { Earth, Layers3, Moon, Radar, Satellite, Sun } from 'lucide-react';
import { useEcoSightTheme } from '../../components/theme';

export default function Welcome() {
  const {light,toggleTheme}=useEcoSightTheme();
  return <main className={'app welcome '+(light?'light':'')}>
    <section className="welcome-hero">
      <div className="welcome-top">
        <div className="brand"><span className="brand-icon"><Earth size={24}/></span><strong>Eco<span>Sight</span></strong></div>
        <button className="icon-button" aria-label={light?'Use dark theme':'Use light theme'} onClick={toggleTheme}>
          {light?<Moon size={17}/>:<Sun size={17}/>}
        </button>
      </div>
      <div className="welcome-content"><h1>Understand Earth.<br/>Predict Change.</h1>
        <p>Explore dated satellite imagery, measure land cover and compare how regions change over time.</p>
        <Link className="button primary" href="/">Open the workspace</Link>
        <p className="welcome-credit">Sundarbans · Copernicus Sentinel-2 · 14 December 2025</p>
      </div>
    </section>
    <div className="welcome-features">
      <section><Satellite size={22}/><h2>Satellite imagery</h2><p>Search Sentinel-2 and Landsat acquisitions and draw a region of interest.</p></section>
      <section><Layers3 size={22}/><h2>Land cover and spectral indices</h2><p>Inspect model estimates and vegetation, water, and built-up signals.</p></section>
      <section><Radar size={22}/><h2>Change over time</h2><p>Compare acquisitions and download georeferenced results with source metadata.</p></section>
    </div>
  </main>;
}
