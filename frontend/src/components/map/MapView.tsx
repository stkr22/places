// The map with all matching places. React owns the data; MapLibre owns the view.

import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { LngLatBounds, Marker } from 'maplibre-gl';
import type { Feature, FeatureCollection } from 'geojson';
import type { ExpressionSpecification, GeoJSONSource, Map as MapLibre, PaddingOptions } from 'maplibre-gl';

import { useMapStart } from '../../api/hooks/useProfile';
import type { PlaceResult } from '../../api/types';
import type { Point } from '../../lib/geolocation';
import { useIsDark } from '../../lib/useMediaQuery';
import { createMap, NO_MAP } from './create';
import { pinId, pinImage, PIN_RATIO } from './pins';
import { loadStyle } from './style';

const VIEW_KEY = 'places.map-view';
const FONT = ['Noto Sans Regular'];
const IS_PIN: ExpressionSpecification = ['!', ['has', 'point_count']];

interface Props {
  places: PlaceResult[];
  /** Match the filters but not the time limit; shown faded. */
  outside: PlaceResult[];
  /** False while the first results are still on their way. */
  ready: boolean;
  selectedId?: string;
  position?: Point & { accuracy: number };
  /** Where "nearby" is measured from, unless that is the own position. */
  origin?: Point;
  following: boolean;
  onStopFollowing: () => void;
  onSelect: (id: string) => void;
  /** Set while the user picks a point; any tap then chooses one. */
  onPick?: (point: Point) => void;
  /** Parts of the map that other controls cover. */
  padding: PaddingOptions;
  /** All filters. When they change, the view only moves if none of the results is in it. */
  fitKey: string;
  /** The filters that name an area, such as a collection. The view moves to the results whenever they change. */
  areaKey: string;
  /** Counts the requests to show all results. */
  showAll: number;
}

function savedView(): { center: [number, number]; zoom: number } | undefined {
  try {
    const view = JSON.parse(localStorage.getItem(VIEW_KEY) ?? '') as { center?: unknown; zoom?: unknown };
    if (Array.isArray(view.center) && view.center.every(Number.isFinite) && Number.isFinite(view.zoom)) {
      return view as { center: [number, number]; zoom: number };
    }
  } catch {
    // Nothing stored, or storage is blocked.
  }
  return undefined;
}

function toGeoJson(places: PlaceResult[], outside: PlaceResult[]): FeatureCollection {
  const feature = (place: PlaceResult, faded: boolean): Feature => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [place.lon, place.lat] },
    properties: { id: place.id, name: place.name, icon: pinId(place.category.icon, place.category.color), faded },
  });
  return {
    type: 'FeatureCollection',
    features: [...places.map((place) => feature(place, place.closed !== null)), ...outside.map((place) => feature(place, true))],
  };
}

function addLayers(map: MapLibre, data: FeatureCollection, dark: boolean): void {
  const styles = getComputedStyle(document.documentElement);
  const token = (name: string) => styles.getPropertyValue(name).trim();
  map.addSource('places', {
    type: 'geojson',
    data,
    cluster: true,
    clusterRadius: 38,
    clusterMaxZoom: 14,
    // A cluster fades only if everything in it does.
    clusterProperties: { near: ['+', ['case', ['get', 'faded'], 0, 1]] },
  });
  map.addLayer({
    id: 'clusters',
    type: 'circle',
    source: 'places',
    filter: ['has', 'point_count'],
    paint: {
      'circle-color': token('--plate'),
      'circle-radius': ['step', ['get', 'point_count'], 17, 10, 21, 50, 26],
      'circle-stroke-width': 2,
      'circle-stroke-color': '#ffffff',
      'circle-opacity': ['case', ['>', ['get', 'near'], 0], 1, 0.35],
      'circle-stroke-opacity': ['case', ['>', ['get', 'near'], 0], 1, 0.35],
    },
  });
  // Without the base map there are no fonts either.
  const hasFonts = !!map.getStyle().glyphs;
  if (hasFonts) {
    map.addLayer({
      id: 'cluster-count',
      type: 'symbol',
      source: 'places',
      filter: ['has', 'point_count'],
      layout: {
        'text-field': ['get', 'point_count_abbreviated'],
        'text-font': ['Noto Sans Bold'],
        'text-size': 14,
        'text-allow-overlap': true,
      },
      paint: { 'text-color': '#ffffff' },
    });
  }
  map.addLayer({
    id: 'pins',
    type: 'symbol',
    source: 'places',
    filter: IS_PIN,
    layout: {
      'icon-image': ['get', 'icon'],
      'icon-size': 0.9,
      'icon-anchor': 'bottom',
      'icon-allow-overlap': true,
      'symbol-sort-key': ['case', ['get', 'faded'], 0, 1],
      ...(hasFonts && {
        'text-field': ['step', ['zoom'], '', 13, ['get', 'name']] as ExpressionSpecification,
        'text-font': FONT,
        'text-size': 12.5,
        'text-anchor': 'top',
        'text-offset': [0, 0.2] as [number, number],
        'text-max-width': 9,
        'text-optional': true,
      }),
    },
    paint: {
      'icon-opacity': ['case', ['get', 'faded'], 0.3, 1],
      'text-opacity': ['case', ['get', 'faded'], 0.45, 1],
      'text-color': token('--ink'),
      'text-halo-color': dark ? '#0f1728' : '#ffffff',
      'text-halo-width': 1.6,
    },
  });
  map.addLayer({
    id: 'selected',
    type: 'symbol',
    source: 'selected',
    layout: {
      'icon-image': ['get', 'icon'],
      'icon-size': 1.35,
      'icon-anchor': 'bottom',
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  });
}

/** Asked anew for each move, because the setting can change while the map is open. */
const mayAnimate = () => !window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function MapView(props: Props) {
  const { places, outside, ready, selectedId, position, origin, following, padding, fitKey, areaKey, showAll } = props;
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibre>(null);
  const [styled, setStyled] = useState(0);
  const [broken, setBroken] = useState(false);
  const dark = useIsDark();
  const fitted = useRef<string>(undefined);
  const fittedArea = useRef('');

  const select = useEffectEvent((id: string) => props.onSelect(id));
  const stopFollowing = useEffectEvent(() => props.onStopFollowing());
  const pick = useEffectEvent((point: Point) => {
    props.onPick?.(point);
    return !!props.onPick;
  });
  const isPicking = useEffectEvent(() => !!props.onPick);
  const currentPadding = useEffectEvent(() => padding);
  const start = useMapStart();
  const firstView = useEffectEvent(() => savedView() ?? { center: [start.lon, start.lat] as [number, number], zoom: start.zoom });

  useEffect(() => {
    if (!container.current) return;
    const map = createMap({ container: container.current, ...firstView() });
    if (!map) {
      setBroken(true);
      return;
    }
    mapRef.current = map;

    map.on('moveend', () => {
      const { lng, lat } = map.getCenter();
      try {
        localStorage.setItem(VIEW_KEY, JSON.stringify({ center: [lng, lat], zoom: map.getZoom() }));
      } catch {
        // Storage is blocked; the map then starts with all places in view.
      }
    });
    map.on('dragstart', () => stopFollowing());
    map.on('click', (event) => {
      if (pick({ lat: event.lngLat.lat, lon: event.lngLat.wrap().lng })) return;
      const layers = ['pins', 'clusters'].filter((id) => map.getLayer(id));
      // Fingers are less exact than the tip of a mouse pointer.
      const { x, y } = event.point;
      const [hit] = map.queryRenderedFeatures([[x - 8, y - 8], [x + 8, y + 8]], { layers });
      if (!hit || hit.geometry.type !== 'Point') return;
      const cluster = hit.properties.cluster_id as number | undefined;
      if (cluster === undefined) {
        select(hit.properties.id as string);
        return;
      }
      const center = hit.geometry.coordinates as [number, number];
      void map
        .getSource<GeoJSONSource>('places')
        ?.getClusterExpansionZoom(cluster)
        .then((zoom) => map.easeTo({ center, zoom: zoom + 0.3, padding: currentPadding(), animate: mayAnimate() }));
    });
    map.on('mousemove', (event) => {
      const layers = ['pins', 'clusters'].filter((id) => map.getLayer(id));
      const over = !isPicking() && map.queryRenderedFeatures(event.point, { layers }).length > 0;
      map.getCanvas().style.cursor = isPicking() ? 'crosshair' : over ? 'pointer' : '';
    });
    return () => {
      mapRef.current = null;
      map.remove();
    };
  }, []);

  const layerData = useEffectEvent(() => toGeoJson(places, outside));

  useEffect(() => {
    let current = true;
    void loadStyle(dark).then((style) => {
      const map = mapRef.current;
      if (!current || !map) return;
      map.setStyle(style, { diff: false });
      map.once('style.load', () => {
        if (!current) return;
        map.addSource('selected', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        addLayers(map, layerData(), dark);
        setStyled((count) => count + 1);
      });
    });
    return () => {
      current = false;
    };
  }, [dark]);

  // Results
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styled) return;
    let current = true;
    const all = [...places, ...outside];
    const categories = new Map(all.map(({ category }) => [pinId(category.icon, category.color), category]));
    void Promise.all(
      [...categories].map(async ([id, { icon, color }]) => {
        const image = await pinImage(icon, color);
        if (mapRef.current === map && !map.hasImage(id)) map.addImage(id, image, { pixelRatio: PIN_RATIO });
      }),
    ).then(() => {
      if (current && mapRef.current === map) map.getSource<GeoJSONSource>('places')?.setData(toGeoJson(places, outside));
    });
    return () => {
      current = false;
    };
  }, [places, outside, styled]);

  // Selection
  const selected = [...places, ...outside].find((place) => place.id === selectedId);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !styled) return;
    map.getSource<GeoJSONSource>('selected')?.setData(toGeoJson(selected ? [selected] : [], []));
    // The large pin replaces the normal one.
    map.setFilter('pins', selected ? ['all', IS_PIN, ['!=', ['get', 'id'], selected.id]] : IS_PIN);
  }, [selected, styled]);

  // Apart from the above: a refreshed result is no reason to move the map again.
  const { lat: selectedLat, lon: selectedLon } = selected ?? {};
  const isStyled = styled > 0;
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !isStyled || selectedLat === undefined || selectedLon === undefined) return;
    const target: [number, number] = [selectedLon, selectedLat];
    // Going back to the list should find the map where it was, so it only moves if needed.
    const box = map.getContainer().getBoundingClientRect();
    if (box.width === 0) return;
    const { x, y } = map.project(target);
    const visible = x > 40 && y > 60 && x < box.width - 40 && y < box.height - 40;
    if (!visible || map.getZoom() < 12) map.easeTo({ center: target, zoom: Math.max(map.getZoom(), 14), animate: mayAnimate() });
  }, [selected?.id, selectedLat, selectedLon, isStyled]);

  const fit = useEffectEvent((moving: boolean) => {
    const points = [...places, ...(origin ? [origin] : [])];
    if (points.length === 0) return;
    const bounds = new LngLatBounds();
    points.forEach(({ lon, lat }) => bounds.extend([lon, lat]));
    mapRef.current?.fitBounds(bounds, { padding, maxZoom: 15, animate: moving && mayAnimate(), linear: true, absolutePadding: true });
  });
  const isAnyInView = useEffectEvent(() => {
    const map = mapRef.current;
    if (!map) return false;
    const { clientWidth, clientHeight } = map.getContainer();
    const { top = 0, bottom = 0, left = 0, right = 0 } = padding;
    return places.some(({ lon, lat }) => {
      const { x, y } = map.project([lon, lat]);
      return x >= left && x <= clientWidth - right && y >= top && y <= clientHeight - bottom;
    });
  });

  // A new area moves the view. Other filters leave it where the user put it, unless that shows nothing.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || fitted.current === fitKey) return;
    const first = fitted.current === undefined;
    fitted.current = fitKey;
    const isNewArea = areaKey !== '' && areaKey !== fittedArea.current;
    fittedArea.current = areaKey;
    // Opened without filters: the view of last time is the better start.
    if ((first && fitKey === '' && savedView()) || selectedId) return;
    if (!isNewArea && !(first && !savedView()) && isAnyInView()) return;
    fit(!first);
  }, [ready, fitKey, areaKey, places, selectedId]);

  useEffect(() => {
    if (showAll > 0) fit(true);
  }, [showAll]);

  // Own position
  const { lat, lon } = position ?? {};
  useEffect(() => {
    const map = mapRef.current;
    if (!map || lat === undefined || lon === undefined) return;
    const element = document.createElement('div');
    element.className = 'own-position';
    element.setAttribute('role', 'img');
    element.setAttribute('aria-label', 'Your position');
    const marker = new Marker({ element }).setLngLat([lon, lat]).addTo(map);
    return () => void marker.remove();
  }, [lat, lon]);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !following || lat === undefined || lon === undefined) return;
    map.easeTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), 14), padding: currentPadding(), animate: mayAnimate() });
  }, [following, lat, lon]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !origin) return;
    const element = document.createElement('div');
    element.className = 'origin-point';
    element.setAttribute('role', 'img');
    element.setAttribute('aria-label', 'Starting point');
    const marker = new Marker({ element }).setLngLat([origin.lon, origin.lat]).addTo(map);
    return () => void marker.remove();
  }, [origin?.lat, origin?.lon]);

  if (broken) return <p className="flex h-full items-center justify-center p-8 text-center text-muted">{NO_MAP}</p>;
  return <div ref={container} className="results-map h-full w-full" data-testid="map" data-styled={styled > 0} />;
}
