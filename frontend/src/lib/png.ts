export const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a] as const;

export type PngPayload = {
  name: string;
  bytes: Uint8Array<ArrayBuffer>;
  base64: string;
};

export class PngFileError extends Error {}

export function hasPngSignature(bytes: Uint8Array): boolean {
  if (bytes.length < PNG_SIGNATURE.length) {
    return false;
  }
  return PNG_SIGNATURE.every((value, index) => bytes[index] === value);
}

export function toBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunkSize = 0x8000;
  for (let index = 0; index < bytes.length; index += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize));
  }
  return btoa(binary);
}

export function toDataUrl(payload: PngPayload): string {
  return `data:image/png;base64,${payload.base64}`;
}

export function describeByteLength(byteLength: number): string {
  if (byteLength < 1024) {
    return `${byteLength} B`;
  }
  if (byteLength < 1024 * 1024) {
    return `${Math.round(byteLength / 102.4) / 10} KB`;
  }
  return `${Math.round(byteLength / 104857.6) / 10} MB`;
}

export async function readPngBlob(blob: Blob, name: string): Promise<PngPayload> {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  if (!hasPngSignature(bytes)) {
    throw new PngFileError(`${name} is not a PNG image. Choose a file that starts with the PNG signature.`);
  }
  if (bytes.length <= PNG_SIGNATURE.length) {
    throw new PngFileError(`${name} holds no image data. Choose a PNG document with visible content.`);
  }
  return { name, bytes, base64: toBase64(bytes) };
}

export async function readPngFile(file: File): Promise<PngPayload> {
  return readPngBlob(file, file.name);
}

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit += 1) {
      crc = crc & 1 ? (crc >>> 1) ^ 0xedb88320 : crc >>> 1;
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function buildChunk(type: string, data: Uint8Array): Uint8Array {
  const typeBytes = new TextEncoder().encode(type);
  const body = new Uint8Array(typeBytes.length + data.length);
  body.set(typeBytes, 0);
  body.set(data, typeBytes.length);
  const chunk = new Uint8Array(12 + data.length);
  const view = new DataView(chunk.buffer);
  view.setUint32(0, data.length);
  chunk.set(body, 4);
  view.setUint32(8 + data.length, crc32(body));
  return chunk;
}

async function deflate(bytes: Uint8Array<ArrayBuffer>): Promise<Uint8Array<ArrayBuffer>> {
  const stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function createDemoPng(label: string): Promise<PngPayload> {
  const header = new Uint8Array(13);
  const headerView = new DataView(header.buffer);
  headerView.setUint32(0, 1);
  headerView.setUint32(4, 1);
  header.set([8, 6, 0, 0, 0], 8);
  const text = new TextEncoder().encode(label);
  const textData = new Uint8Array(8 + text.length);
  textData.set(new TextEncoder().encode("Comment"), 0);
  textData.set(text, 8);
  const pixel = new Uint8Array([0x00, 0x0f, 0x17, 0x2a, 0xff]);
  const imageData = await deflate(pixel);
  const chunks = [
    PNG_SIGNATURE,
    buildChunk("IHDR", header),
    buildChunk("tEXt", textData),
    buildChunk("IDAT", imageData),
    buildChunk("IEND", new Uint8Array(0)),
  ];
  const bytes = new Uint8Array(chunks.reduce((total, chunk) => total + chunk.length, 0));
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  const name = `mock-demo-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.png`;
  return { name, bytes, base64: toBase64(bytes) };
}
