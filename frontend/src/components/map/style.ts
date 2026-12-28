// The base map: OpenFreeMap's "positron", recoloured to match the app in light
// and dark. Its own colours are plain greys, on which parks and water disappear.

import type { LayerSpecification, StyleSpecification } from 'maplibre-gl';

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron';

interface Palette {
  land: string;
  residential: string;
  park: string;
  wood: string;
  water: string;
  building: string;
  buildingLine: string;
  road: string;
  roadCasing: string;
  minorRoad: string;
  rail: string;
  label: string;
  waterLabel: string;
  halo: string;
}

const LIGHT: Palette = {
  land: '#f3f5f4',
  residential: '#eceff0',
  park: '#d3e6d2',
  wood: '#c5dec7',
  water: '#a9cfe8',
  building: '#e2e7ea',
  buildingLine: '#d3dadf',
  road: '#ffffff',
  roadCasing: '#cdd5dc',
  minorRoad: '#ffffff',
  rail: '#c9d0d8',
  label: '#45536c',
  waterLabel: '#3b6f94',
  halo: '#f7f9f9',
};

const DARK: Palette = {
  land: '#0f1728',
  residential: '#121b2f',
  park: '#173430',
  wood: '#16322d',
  water: '#1b3660',
  building: '#1f2b46',
  buildingLine: '#2a3856',
  road: '#33425f',
  roadCasing: '#0f1728',
  minorRoad: '#2a3753',
  rail: '#34425e',
  label: '#b3c0d8',
  waterLabel: '#8db4e6',
  halo: '#0f1728',
};

function fillColor(id: string, c: Palette): string {
  if (id === 'water') return c.water;
  if (id === 'building') return c.building;
  if (id.includes('park')) return c.park;
  if (id.includes('wood')) return c.wood;
  if (id.includes('residential')) return c.residential;
  return c.land;
}

function lineColor(id: string, c: Palette): string {
  if (id.startsWith('waterway')) return c.water;
  if (id.startsWith('railway')) return id.endsWith('dashline') ? c.land : c.rail;
  if (id.startsWith('boundary')) return c.rail;
  if (id.includes('casing')) return c.roadCasing;
  if (id.includes('minor') || id.includes('path') || id.includes('pier')) return c.minorRoad;
  return c.road;
}

function recolour(layer: LayerSpecification, c: Palette): LayerSpecification {
  switch (layer.type) {
    case 'background':
      return { ...layer, paint: { ...layer.paint, 'background-color': c.land } };
    case 'fill': {
      const outline = layer.id === 'building' ? { 'fill-outline-color': c.buildingLine } : {};
      return { ...layer, paint: { ...layer.paint, 'fill-color': fillColor(layer.id, c), ...outline } };
    }
    case 'line':
      return { ...layer, paint: { ...layer.paint, 'line-color': lineColor(layer.id, c) } };
    case 'symbol': {
      // Road numbers stand on white shields in both modes.
      if (layer.id.includes('shield')) return layer;
      const water = layer.id.startsWith('water');
      const paint = { 'text-color': water ? c.waterLabel : c.label, 'text-halo-color': water ? c.water : c.halo };
      return { ...layer, paint: { ...layer.paint, ...paint } };
    }
    default:
      return layer;
  }
}

let base: Promise<StyleSpecification> | undefined;

async function fetchBase(): Promise<StyleSpecification> {
  const response = await fetch(STYLE_URL);
  if (!response.ok) throw new Error(`Map style: ${response.status}`);
  return (await response.json()) as StyleSpecification;
}

export async function loadStyle(dark: boolean): Promise<StyleSpecification> {
  base ??= fetchBase();
  try {
    const style = await base;
    const palette = dark ? DARK : LIGHT;
    return { ...style, layers: style.layers.map((layer) => recolour(layer, palette)) };
  } catch {
    // Pins on a plain background are still of use; the next map tries again.
    base = undefined;
    return {
      version: 8,
      sources: {},
      layers: [{ id: 'background', type: 'background', paint: { 'background-color': (dark ? DARK : LIGHT).land } }],
    };
  }
}
