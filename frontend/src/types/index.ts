export type JobStatus = 'UPLOADED' | 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'RETRYING';

export interface JobOutput {
  key: string;
  label: string;
  sizeBytes?: number;
  contentType?: string;
}

export interface DownloadFile {
  label: string;
  filename: string;
  url: string;
  sizeBytes?: number;
  contentType?: string;
}

export interface Job {
  jobId: string;
  userId: string;
  originalFilename: string;
  mediaType: 'image' | 'video' | 'audio' | 'pdf' | 'document' | 'spreadsheet' | 'archive' | 'presentation';
  contentType: string;
  originalSizeBytes: number;
  processedSizeBytes?: number;
  status: JobStatus;
  createdAt: string;
  updatedAt?: string;
  processingStartedAt?: string | null;
  processingDurationMs?: number | null;
  errorMessage?: string;
  outputs?: JobOutput[];
  settings?: ProcessingSettings;
  /** Raw processing options from the API (includes conversion). */
  processingOptions?: ProcessingSettings;
}

export interface ConversionSpec {
  category: string;
  target: string;
  params?: Record<string, string | number>;
}

export interface ProcessingSettings {
  preset?: 'thumbnail' | 'medium' | 'large' | 'custom';
  width?: number;
  height?: number;
  quality?: number;
  format?: 'jpeg' | 'png' | 'webp' | 'original';
  /** Video output container: MP4 (H.264) or WebM (VP9). */
  videoFormat?: 'mp4' | 'webm';
  /** Video output height: 144/240/360/480/512/720/1080/2160 (default 720). */
  videoResolution?: number;
  watermarkText?: string;
  /** Conversion Center job: category + target format/operation. */
  conversion?: ConversionSpec;
}

export interface ConversionEntry {
  category: string;
  source: string;
  target: string;
  status: 'supported' | 'needs_engine' | 'planned';
  engine: string;
  note: string;
}

export interface ConversionCategory {
  id: string;
  label: string;
  description: string;
}

export interface ConversionCatalog {
  categories: ConversionCategory[];
  conversions: ConversionEntry[];
  limits: {
    max_file_mb: number;
    max_video_seconds: number;
    max_image_mb: number;
    max_pdf_pages_converted: number;
    max_frames_extracted: number;
    lambda_timeout_seconds: number;
    upscaling_note: string;
  };
}

export interface PresignedUpload {
  jobId: string;
  uploadUrl: string;
  key: string;
  expiresInSeconds?: number;
}

export interface DashboardStats {
  totalJobs: number;
  completedJobs: number;
  pendingJobs: number;
  failedJobs: number;
  processingJobs: number;
  originalBytes: number;
  processedBytes: number;
  savedBytes: number;
  savedPercent: number;
}

export interface SystemStats {
  lambdaInvocations?: number | null;
  lambdaErrors?: number | null;
  lambdaDurationAvgMs?: number | null;
  lambdaThrottles?: number | null;
  sqsMessagesAvailable?: number | null;
  sqsMessagesInFlight?: number | null;
  sqsOldestMessageAgeSeconds?: number | null;
  jobsByStatus?: Record<string, number>;
  generatedAt?: string;
}

export interface ApiError {
  message: string;
  status?: number;
}
