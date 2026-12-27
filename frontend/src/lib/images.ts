// Shrinks photos before the upload: a phone photo has several megabytes, and
// mobile reception in a restaurant is often poor.

const MAX_EDGE = 2048;

export async function shrink(file: File): Promise<Blob> {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 1_000_000) return file;
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext('2d');
    if (!context) return file;
    // JPEG has no transparency, which would turn black.
    context.fillStyle = 'white';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.88));
    return blob ?? file;
  } catch {
    // The server decides about files that this browser can't read.
    return file;
  }
}

export const thumbnailUrl = (id: string) => `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1/photos/${id}/thumbnail`;
export const imageUrl = (id: string) => `${import.meta.env.VITE_API_BASE_URL ?? ''}/api/v1/photos/${id}/image`;
