/** File validation — mirrors backend/shared/validation.py limits (PROJECT_STATUS.md). */
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024; // 10 MB
export const MAX_VIDEO_BYTES = 50 * 1024 * 1024; // 50 MB
export const MAX_VIDEO_DURATION_SECONDS = 60;

export const IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff'];
export const VIDEO_EXTENSIONS = ['mp4', 'mov', 'webm', 'mkv', 'avi'];

export const IMAGE_MIME_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp', 'image/tiff'];
export const VIDEO_MIME_TYPES = ['video/mp4', 'video/quicktime', 'video/webm', 'video/x-matroska', 'video/x-msvideo'];

export function getExtension(filename: string): string {
  const parts = filename.toLowerCase().split('.');
  return parts.length > 1 ? (parts[parts.length - 1] ?? '') : '';
}

export function isImageFile(filename: string, mimeType = ''): boolean {
  return IMAGE_EXTENSIONS.includes(getExtension(filename)) || IMAGE_MIME_TYPES.includes(mimeType);
}

export function isVideoFile(filename: string, mimeType = ''): boolean {
  return VIDEO_EXTENSIONS.includes(getExtension(filename)) || VIDEO_MIME_TYPES.includes(mimeType);
}

export function isSupportedMedia(filename: string, mimeType = ''): boolean {
  return isImageFile(filename, mimeType) || isVideoFile(filename, mimeType);
}

export function maxBytesFor(filename: string, mimeType = ''): number {
  return isVideoFile(filename, mimeType) ? MAX_VIDEO_BYTES : MAX_IMAGE_BYTES;
}

export interface ValidationResult { valid: boolean; error?: string }

export function validateFile(file: File): ValidationResult {
  if (!file || !file.name) return { valid: false, error: 'No file selected.' };
  if (!isSupportedMedia(file.name, file.type)) {
    return { valid: false, error: `Unsupported file type: ${file.name}. Supported: images (JPG, PNG, WebP, GIF) and videos (MP4, MOV, WebM).` };
  }
  const max = maxBytesFor(file.name, file.type);
  if (file.size === 0) return { valid: false, error: `${file.name} is empty.` };
  if (file.size > max) {
    return { valid: false, error: `${file.name} exceeds the ${max / (1024 * 1024)} MB limit for ${isVideoFile(file.name, file.type) ? 'video' : 'images'}.` };
  }
  return { valid: true };
}

export function validateEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
}

export function validatePassword(password: string): ValidationResult {
  if (password.length < 8) return { valid: false, error: 'Password must be at least 8 characters.' };
  if (!/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/[0-9]/.test(password)) {
    return { valid: false, error: 'Password must contain upper-case, lower-case and a number.' };
  }
  return { valid: true };
}

export function safeFilename(filename: string): string {
  return filename.replace(/[^a-zA-Z0-9._-]/g, '_').slice(0, 200);
}
