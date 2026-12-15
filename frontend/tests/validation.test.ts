import { describe, expect, it } from 'vitest';
import { isSupportedMedia, validateEmail, validateFile, validatePassword } from '../src/utils/validation';
import { buildUploadTrend, formatBytes, jobDurationMs, savingsPercent, sizeChangeLabel } from '../src/utils/format';

function file(name: string, size: number, type: string): File {
  return new File([new Uint8Array(size)], name, { type });
}

describe('validateFile', () => {
  it('accepts a small JPEG', () => {
    expect(validateFile(file('photo.jpg', 1024, 'image/jpeg')).valid).toBe(true);
  });
  it('rejects unsupported types', () => {
    expect(validateFile(file('doc.pdf', 1024, 'application/pdf')).valid).toBe(false);
  });
  it('rejects images over 10 MB', () => {
    expect(validateFile(file('big.jpg', 11 * 1024 * 1024, 'image/jpeg')).valid).toBe(false);
  });
  it('accepts a video under 50 MB and rejects one over it', () => {
    expect(validateFile(file('clip.mp4', 40 * 1024 * 1024, 'video/mp4')).valid).toBe(true);
    expect(validateFile(file('clip.mp4', 60 * 1024 * 1024, 'video/mp4')).valid).toBe(false);
  });
  it('rejects empty files', () => {
    expect(validateFile(file('empty.png', 0, 'image/png')).valid).toBe(false);
  });
});

describe('isSupportedMedia', () => {
  it('recognises webp/mp4/mov and rejects exe', () => {
    expect(isSupportedMedia('a.webp')).toBe(true);
    expect(isSupportedMedia('a.mp4')).toBe(true);
    expect(isSupportedMedia('a.exe')).toBe(false);
  });
});

describe('validateEmail / validatePassword', () => {
  it('validates emails', () => {
    expect(validateEmail('yossef@example.com')).toBe(true);
    expect(validateEmail('not-an-email')).toBe(false);
  });
  it('requires an 8+ char mixed password', () => {
    expect(validatePassword('Short1').valid).toBe(false);
    expect(validatePassword('StrongPass1').valid).toBe(true);
  });
});

describe('format helpers', () => {
  it('formats bytes', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(undefined)).toBe('—');
  });
  it('computes savings percent', () => {
    expect(savingsPercent(1000, 600)).toBe(40);
    expect(savingsPercent(0, 0)).toBe(0);
  });
});

describe('sizeChangeLabel', () => {
  it('never calls a larger output smaller', () => {
    expect(sizeChangeLabel(11900, 30300)).toBe('+155% larger');
    expect(sizeChangeLabel(1000, 600)).toBe('40% smaller');
    expect(sizeChangeLabel(1000, 1000)).toBe('same size');
    expect(sizeChangeLabel(0, 10)).toBe('');
  });
});

describe('jobDurationMs', () => {
  it('uses processingDurationMs from the API', () => {
    expect(jobDurationMs({ processingDurationMs: 4200, status: 'COMPLETED' })).toBe(4200);
  });
  it('falls back to updatedAt - createdAt for completed jobs', () => {
    expect(jobDurationMs({ processingDurationMs: null, createdAt: '2026-12-15T00:00:00Z', updatedAt: '2026-12-15T00:00:07Z', status: 'COMPLETED' })).toBe(7000);
  });
  it('is null while a job is still running', () => {
    expect(jobDurationMs({ createdAt: '2026-12-15T00:00:00Z', updatedAt: '2026-12-15T00:00:07Z', status: 'PROCESSING' })).toBeNull();
  });
});

describe('buildUploadTrend', () => {
  it('counts today\'s jobs in the last bucket', () => {
    const now = new Date().toISOString();
    const trend = buildUploadTrend([
      { createdAt: now, status: 'COMPLETED' },
      { createdAt: now, status: 'COMPLETED' },
    ]);
    expect(trend).toHaveLength(14);
    expect(trend[13].uploads).toBe(2);
    expect(trend[13].completed).toBe(2);
  });
});
