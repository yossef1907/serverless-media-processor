import { useEffect, useRef } from 'react';
import type { JobStatus } from '../types';

/** Statuses that are still moving: the job has not finished yet. */
export const ACTIVE_STATUSES: JobStatus[] = [
  'UPLOADED',
  'PENDING',
  'PROCESSING',
  'RETRYING',
];

/** True when at least one job in the list is still processing. */
export function hasActiveJob(statuses: JobStatus[]): boolean {
  return statuses.some((s) => ACTIVE_STATUSES.includes(s));
}

/**
 * Live status updates: refetch every `intervalMs` while `active` is
 * true, and stop the moment every job reaches a terminal state
 * (COMPLETED / FAILED). The customer never has to refresh the page
 * to see a job finish — the list updates itself from UPLOADED to
 * COMPLETED — and the interval is cleared automatically afterwards,
 * so no requests are wasted once nothing is running.
 */
export function useLivePolling(
  active: boolean,
  load: () => void,
  intervalMs = 3000,
): void {
  const loadRef = useRef(load);
  loadRef.current = load;
  useEffect(() => {
    if (!active) return undefined;
    const id = setInterval(() => loadRef.current(), intervalMs);
    return () => clearInterval(id);
  }, [active, intervalMs]);
}
