// Convenience aliases over the generated OpenAPI types so application code
// never reaches into components['schemas'] directly.

import type { components } from './types.gen';

type Schemas = components['schemas'];

export type MapStart = Schemas['MapStart'];
export type MeRead = Schemas['MeRead'];
export type AuthSessionRead = Schemas['AuthSessionRead'];
export type PlaceSummary = Schemas['PlaceSummary'];
export type PlaceResult = Schemas['PlaceResult'];
export type PlaceRead = Schemas['PlaceRead'];
export type SimilarPlace = Schemas['SimilarPlace'];
export type SearchResponse = Schemas['SearchResponse'];
export type TravelInfo = Schemas['TravelInfo'];
export type HoursInUse = Schemas['HoursInUse'];
export type HoursVersion = Schemas['HoursVersion'];
export type UnclearMatch = Schemas['UnclearMatch'];
export type OpeningHours = Schemas['OpeningHours-Output'];
export type CategoryRef = Schemas['CategoryRef'];
export type CategoryRead = Schemas['CategoryRead'];
export type TagRead = Schemas['TagRead'];
export type VisitRead = Schemas['VisitRead'];
export type VisitLogged = Schemas['VisitLogged'];
export type DishRead = Schemas['DishRead'];
export type PhotoRead = Schemas['PhotoRead'];
export type CollectionSummary = Schemas['CollectionSummary'];
export type CollectionRead = Schemas['CollectionRead'];
export type AreaListing = Schemas['AreaListing'];
export type AreaRead = Schemas['AreaRead'];
export type Candidate = Schemas['Candidate'];
export type ImportPreview = Schemas['ImportPreview'];
export type ImportEntry = Schemas['ImportEntry'];
export type ImportResult = Schemas['ImportResult'];

// The generator marks fields with a default as required, which is only true for responses.
export type PlaceInput = Partial<Schemas['PlaceUpdate']>;
export type VisitInput = Partial<Schemas['VisitCreate']>;
export type ImportItem = Partial<Schemas['ImportItem']>;
