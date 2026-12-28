// Pins are drawn once per category and handed to the map as images. Hundreds of
// HTML markers would make panning on a phone stutter.

import { createElement } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';

import { iconFor } from '../../lib/icons';

const WIDTH = 40;
const HEIGHT = 47;
export const PIN_RATIO = 3;

const cache = new Map<string, Promise<ImageData>>();

export const pinId = (icon: string, color: string) => `pin:${icon}:${color}`;

function iconMarkup(icon: string): string {
  const host = document.createElement('div');
  const root = createRoot(host);
  flushSync(() => root.render(createElement(iconFor(icon), { size: 20, color: 'white', strokeWidth: 2.2, x: 10, y: 10 })));
  const markup = host.innerHTML;
  root.unmount();
  return markup;
}

/** An enamel plate in the category's colour, with a tip that marks the spot. */
async function draw(icon: string, color: string): Promise<ImageData> {
  // Left the current render behind, which flushSync requires.
  await Promise.resolve();
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${WIDTH * PIN_RATIO}" height="${HEIGHT * PIN_RATIO}" viewBox="0 0 ${WIDTH} ${HEIGHT}">
    <path d="M9 2h22a7 7 0 0 1 7 7v22a7 7 0 0 1-7 7h-5l-6 7-6-7H9a7 7 0 0 1-7-7V9a7 7 0 0 1 7-7z" fill="${color}" stroke="white" stroke-width="1.5"/>
    <rect x="5.2" y="5.2" width="29.6" height="29.6" rx="4.5" fill="none" stroke="white" stroke-opacity=".9" stroke-width="1.4"/>
    ${iconMarkup(icon)}
  </svg>`;
  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = WIDTH * PIN_RATIO;
  canvas.height = HEIGHT * PIN_RATIO;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('No canvas');
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  return context.getImageData(0, 0, canvas.width, canvas.height);
}

export function pinImage(icon: string, color: string): Promise<ImageData> {
  const id = pinId(icon, color);
  let image = cache.get(id);
  if (!image) {
    image = draw(icon, color);
    cache.set(id, image);
  }
  return image;
}
