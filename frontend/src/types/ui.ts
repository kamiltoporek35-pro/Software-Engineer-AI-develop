export type SubmittedUrlItem = {
  id: string;
  url: string;
  message: string;
  job_id: string | null;
  duplicate_job_id: string | null;
  created_at_ms: number;
  appliedAt?: number;
  appliedBy?: string;
  table?: 'valid' | 'invalid'; // Track which table this job belongs to
};

export type ModalState =
  | null
  | {
      kind: 'edit';
      table: 'valid' | 'invalid';
      id: string;
      currentUrl: string;
    }
  | {
      kind: 'reportInvalid';
      table: 'valid' | 'invalid';
      id: string;
      currentUrl: string;
    }
  | {
      kind: 'reportDuplicate';
      table: 'valid' | 'invalid';
      id: string;
      currentUrl: string;
    }
  | {
      kind: 'replaceInvalid';
      invalidJobId: string;
      invalidUrl: string;
      validJobId: string;
      validUrl: string;
    }
  | {
      kind: 'delete';
      table: 'valid' | 'invalid';
      id: string;
      currentUrl: string;
    };
