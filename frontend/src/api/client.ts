import axios from 'axios';
import { ResumeExtraction } from '../types/resume';

export const API_BASE_URL = 'http://localhost:8000/api/v1';

export const apiClient = axios.create({ 
  baseURL: API_BASE_URL,
  withCredentials: true 
});

/**
 * Upload PDF resume and extract profile data
 */
export async function uploadResume(file: File): Promise<ResumeExtraction> {
  const formData = new FormData();
  formData.append('file', file);

  const response = await apiClient.post<ResumeExtraction>(
    '/profile/upload-resume',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    }
  );

  return response.data;
}
