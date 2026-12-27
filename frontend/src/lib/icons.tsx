// The icons a category can have. The backend stores their names.

import {
  BedDouble, Beer, BookOpen, Building2, Cake, Camera, Castle, Church, Coffee, Croissant, Dumbbell, Fish, Flower2, Gamepad2,
  Gem, Hotel, IceCreamCone, Landmark, Leaf, MapPin, Mountain, Music, Palette, Pizza, ShoppingBag, Soup, Store, Tent,
  Theater, TreePine, Umbrella, Utensils, Waves, Wine,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  'map-pin': MapPin, utensils: Utensils, coffee: Coffee, wine: Wine, beer: Beer, pizza: Pizza, soup: Soup, fish: Fish,
  croissant: Croissant, cake: Cake, 'ice-cream-cone': IceCreamCone, landmark: Landmark, palette: Palette, theater: Theater,
  music: Music, 'book-open': BookOpen, camera: Camera, castle: Castle, church: Church, 'building-2': Building2,
  mountain: Mountain, 'tree-pine': TreePine, leaf: Leaf, 'flower-2': Flower2, waves: Waves, umbrella: Umbrella, tent: Tent,
  'shopping-bag': ShoppingBag, store: Store, gem: Gem, hotel: Hotel, 'bed-double': BedDouble, dumbbell: Dumbbell,
  'gamepad-2': Gamepad2,
};

export function iconFor(name: string): LucideIcon {
  return CATEGORY_ICONS[name] ?? MapPin;
}
