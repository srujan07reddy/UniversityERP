const MAX_PROOF_SIZE = 1024 * 1024;
const ALLOWED_PROOF_EXTENSIONS = new Set(['pdf', 'jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'tif', 'tiff']);

export function validateOnDutyProofFile(file: File | null): string | null {
  if (!file) return 'Attach a proof file for On Duty.';
  if (file.size === 0) return 'The proof file cannot be empty.';
  if (file.size > MAX_PROOF_SIZE) return 'The proof file must be 1 MB or smaller.';
  const extension = file.name.split('.').pop()?.toLowerCase();
  if (!extension || !ALLOWED_PROOF_EXTENSIONS.has(extension)) {
    return 'Proof must be a PDF or a supported image.';
  }
  return null;
}

export function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}
