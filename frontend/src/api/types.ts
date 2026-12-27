// Convenience aliases over the generated OpenAPI types so application code
// never reaches into components['schemas'] directly.

import type { components } from './types.gen';

export type UserRead = components['schemas']['UserRead'];
