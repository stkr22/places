// Names of the outside sources that fill in hours, contact and tags.

const NAMES: Record<string, string> = { manual: 'you', website: 'its website', osm: 'OpenStreetMap' };

export function sourceName(source: string): string {
  return NAMES[source] ?? source;
}
