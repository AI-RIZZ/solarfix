const MAX_INPUT_BYTES = 16 * 1024 * 1024;
const MAX_PHOTO_BYTES = 200_000;
const PHOTO_TYPES: Record<string, string> = {
  jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp',
  heic: 'image/heic', heif: 'image/heif',
};

export interface PreviewPhoto {
  mime_type: 'image/jpeg';
  data: string;
}

function jpeg(canvas: HTMLCanvasElement, quality: number): Promise<Blob | null> {
  return new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', quality));
}

export async function resizePhoto(file: File): Promise<PreviewPhoto> {
  if (!file.size || file.size > MAX_INPUT_BYTES) throw new Error('Unsupported photo size');
  const extension = file.name.match(/\.([a-z]+)$/i)?.[1].toLowerCase() ?? '';
  const type = Object.values(PHOTO_TYPES).includes(file.type) ? file.type :
    Object.hasOwn(PHOTO_TYPES, extension) ? PHOTO_TYPES[extension] : undefined;
  if (!type) throw new Error('Unsupported photo');
  const heic = type === 'image/heic' || type === 'image/heif';
  const source = file.type === type ? file : file.slice(0, file.size, type);
  let image: ImageBitmap | HTMLImageElement;
  let url: string | undefined;
  try { image = await createImageBitmap(source); }
  catch {
    const fallback = new Image();
    url = URL.createObjectURL(source);
    fallback.src = url;
    try { await fallback.decode(); }
    catch {
      URL.revokeObjectURL(url);
      throw new Error(heic ? 'HEIC decode unavailable' : 'Photo decode unavailable');
    }
    image = fallback;
  }
  try {
    const canvas = document.createElement('canvas');
    for (const maxEdge of [1280, 900, 640]) {
      const scale = Math.min(1, maxEdge / Math.max(image.width, image.height));
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const context = canvas.getContext('2d');
      if (!context) throw new Error('Photo resize unavailable');
      context.fillStyle = '#fff';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      for (const quality of [.84, .7, .55, .4]) {
        const blob = await jpeg(canvas, quality);
        if (!blob || blob.size >= MAX_PHOTO_BYTES) continue;
        const data = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(',')[1]);
          reader.onerror = () => reject(reader.error);
          reader.readAsDataURL(blob);
        });
        return { mime_type: 'image/jpeg', data };
      }
    }
    throw new Error('Photo is too large');
  } finally {
    if ('close' in image) image.close();
    if (url) URL.revokeObjectURL(url);
  }
}

// The example pictures are already small JPEGs. They are sent unchanged so the server can recognise them.
export async function examplePhoto(file: Blob): Promise<PreviewPhoto> {
  if (file.type !== 'image/jpeg' || !file.size || file.size >= MAX_PHOTO_BYTES) throw new Error('Unsupported photo');
  const data = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
  return { mime_type: 'image/jpeg', data };
}
