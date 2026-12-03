'use client';

import { useEffect, useState } from 'react';

export function useEcoSightTheme() {
  const [light,setLight]=useState(false);
  useEffect(()=>{setLight(localStorage.getItem('ecosight-theme')==='light');},[]);
  function toggleTheme() {
    localStorage.setItem('ecosight-theme',light?'dark':'light');
    setLight(!light);
  }
  return {light,toggleTheme};
}
