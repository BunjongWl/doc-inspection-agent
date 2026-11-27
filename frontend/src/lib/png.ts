export const PNG_SIGNATURE = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a] as const;

export const PDF_SIGNATURE = [0x25, 0x50, 0x44, 0x46, 0x2d] as const;

export type DocumentKind = "png" | "pdf";

export type DocumentPayload = {
  name: string;
  bytes: Uint8Array<ArrayBuffer>;
  base64: string;
  kind: DocumentKind;
  mimeType: "image/png" | "application/pdf";
};

export class DocumentFileError extends Error {}

export function hasPngSignature(bytes: Uint8Array): boolean {
  if (bytes.length < PNG_SIGNATURE.length) {
    return false;
  }
  return PNG_SIGNATURE.every((value, index) => bytes[index] === value);
}

export function hasPdfSignature(bytes: Uint8Array): boolean {
  if (bytes.length < PDF_SIGNATURE.length) {
    return false;
  }
  return PDF_SIGNATURE.every((value, index) => bytes[index] === value);
}

export function documentKindOf(bytes: Uint8Array): DocumentKind | null {
  if (hasPngSignature(bytes)) {
    return "png";
  }
  if (hasPdfSignature(bytes)) {
    return "pdf";
  }
  return null;
}

export function toBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunkSize = 0x8000;
  for (let index = 0; index < bytes.length; index += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize));
  }
  return btoa(binary);
}

export function toDataUrl(payload: DocumentPayload): string {
  return `data:${payload.mimeType};base64,${payload.base64}`;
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

export async function readDocumentBlob(blob: Blob, name: string): Promise<DocumentPayload> {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  const kind = documentKindOf(bytes);
  if (!kind) {
    throw new DocumentFileError(
      `${name} is not a PDF or PNG document. Choose a file that starts with the PNG signature or the %PDF- header.`,
    );
  }
  if (bytes.length <= PDF_SIGNATURE.length) {
    throw new DocumentFileError(`${name} holds no document data. Choose a PDF or PNG document with visible content.`);
  }
  if (kind === "png" && bytes.length <= PNG_SIGNATURE.length) {
    throw new DocumentFileError(`${name} holds no image data. Choose a PNG document with visible content.`);
  }
  return {
    name,
    bytes,
    base64: toBase64(bytes),
    kind,
    mimeType: kind === "png" ? "image/png" : "application/pdf",
  };
}

export async function readDocumentFile(file: File): Promise<DocumentPayload> {
  return readDocumentBlob(file, file.name);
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

function slugFor(label: string) {
  return label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

export async function createDemoPng(label: string): Promise<DocumentPayload> {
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
  return {
    name: `mock-demo-${slugFor(label)}.png`,
    bytes,
    base64: toBase64(bytes),
    kind: "png",
    mimeType: "image/png",
  };
}

function escapePdfText(value: string) {
  return value.replaceAll("\\", "\\\\").replaceAll("(", "\\(").replaceAll(")", "\\)");
}

function buildDemoPdfText(label: string): string {
  const encoder = new TextEncoder();
  const content = `BT\n/F1 14 Tf\n24 150 Td\n(${escapePdfText(label)}) Tj\nET\n`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
    `<< /Length ${encoder.encode(content).length} >>\nstream\n${content}endstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets: number[] = [];
  objects.forEach((body, index) => {
    offsets.push(encoder.encode(pdf).length);
    pdf += `${index + 1} 0 obj\n${body}\nendobj\n`;
  });
  const xrefOffset = encoder.encode(pdf).length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) {
    pdf += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return pdf;
}

export async function createDemoPdf(label: string): Promise<DocumentPayload> {
  const bytes = new TextEncoder().encode(buildDemoPdfText(label));
  return {
    name: `mock-demo-${slugFor(label)}.pdf`,
    bytes,
    base64: toBase64(bytes),
    kind: "pdf",
    mimeType: "application/pdf",
  };
}
