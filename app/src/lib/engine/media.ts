async function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Failed to load image: ${src}`));
    img.src = src;
  });
}

/** Count distinct frames by hashing each 192x192 cell of the strip. */
export async function countUniqueFrames(stripSrc: string, frameCount: number): Promise<number> {
  try {
    const img = await loadImage(stripSrc);
    const canvas = document.createElement('canvas');
    canvas.width = 192;
    canvas.height = 192;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) return frameCount;
    const seen = new Set<number>();
    for (let i = 0; i < frameCount; i++) {
      ctx.clearRect(0, 0, 192, 192);
      ctx.drawImage(img, i * 196, 0, 192, 192, 0, 0, 192, 192);
      const data = ctx.getImageData(0, 0, 192, 192).data;
      let hash = 2166136261;
      for (let p = 0; p < data.length; p += 4) {
        hash ^= data[p] | (data[p + 1] << 8) | (data[p + 2] << 16) | (data[p + 3] << 24);
        hash = Math.imul(hash, 16777619);
      }
      seen.add(hash >>> 0);
    }
    return seen.size;
  } catch {
    return frameCount;
  }
}
