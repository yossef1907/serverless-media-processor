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
}

export interface Job {
  jobId: string;
  userId: string;
  originalFilename: string;
  mediaType: 'image' | 'video';
  contentType: string;
  originalSizeBytes: number;
  processedSizeBytes?: number;
  status: JobStatus;
  createdAt: string;
  startedAt?: string;
  completedAt?: string;
  durationMs?: number;
  errorMessage?: string;
  outputs?: JobOutput[];
  settings?: ProcessingSettings;
}

export interface ProcessingSettings {
  preset?: 'thumbnail' | 'medium' | 'large' | 'custom';
  width?: number;
  height?: number;
  quality?: number;
  format?: 'jpeg' | 'png' | 'webp' | 'original';
  /** Video output container: MP4 (H.264) or WebM (VP9). */
  videoFormat?: 'mp4' | 'webm';
  watermarkText?: string;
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
  totalOriginalBytes: number;
  totalProcessedBytes: number;
  totalSavingsBytes: number;
  savingsPercent: number;
}

export interface SystemStats {
  lambdaInvocations?: number;
  lambdaErrors?: number;
  lambdaDurationAvgMs?: number;
  lambdaThrottles?: number;
  sqsMessagesAvailable?: number;
  sqsMessagesInFlight?: number;
  sqsOldestMessageAgeSeconds?: number;
  jobsByStatus?: Record<string, number>;
  generatedAt?: string;
}

export interface ApiError {
  message: string;
  status?: number;
}
