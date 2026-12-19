import apiClient from './apiClient';
import demoSurveys from '../mock/surveys.mock.json';

function resolveApiOrigin() {
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api';
  return apiBase.replace(/\/api\/?$/, '');
}

export const surveyService = {
  async list({ plotId = '', status = '', page = 0, size = 50 } = {}) {
    try {
      const response = await apiClient.get('/surveys', {
        params: {
          plotId: plotId || undefined,
          status: status || undefined,
          page,
          size,
        },
      });
      return {
        items: response.data?.content || [],
        total: response.data?.totalElements || 0,
        isDemo: false,
      };
    } catch {
      const filtered = demoSurveys.filter((s) => {
        if (plotId && s.plotId !== plotId) return false;
        if (status && s.processingStatus !== status) return false;
        return true;
      });
      return {
        items: filtered,
        total: filtered.length,
        isDemo: true,
      };
    }
  },

  async listByPlot(plotId) {
    try {
      const response = await apiClient.get(`/plots/${plotId}/surveys`);
      return {
        items: response.data || [],
        isDemo: false,
      };
    } catch {
      return {
        items: demoSurveys.filter((s) => !plotId || s.plotId === plotId),
        isDemo: true,
      };
    }
  },

  async getById(surveyId) {
    const response = await apiClient.get(`/surveys/${surveyId}`);
    return response.data;
  },

  async getResults(surveyId) {
    try {
      const response = await apiClient.get(`/surveys/${surveyId}/results`);
      return response.data;
    } catch {
      return null;
    }
  },

  async getAlertsGeoJson(surveyId) {
    try {
      const response = await apiClient.get(`/surveys/${surveyId}/files/alerts`);
      const data = typeof response.data === 'string' ? JSON.parse(response.data) : response.data;
      return data?.type === 'FeatureCollection' ? data : null;
    } catch {
      return null;
    }
  },

  async create(payload) {
    const response = await apiClient.post('/surveys', payload);
    return response.data;
  },

  async update(surveyId, payload) {
    const response = await apiClient.put(`/surveys/${surveyId}`, payload);
    return response.data;
  },

  async remove(surveyId) {
    await apiClient.delete(`/surveys/${surveyId}`);
  },

  async uploadProcessingResults(surveyId, files, { replace = false, onProgress } = {}) {
    const formData = new FormData();
    const fields = [
      'orthomosaic',
      'ndvi',
      'vegetationMask',
      'ndviPreview',
      'orthoPreview',
      'grid',
      'statistics',
      'alerts',
      'processingReport',
    ];
    for (const field of fields) {
      if (files[field]) {
        formData.append(field, files[field]);
      }
    }

    const response = await apiClient.post(
      `/surveys/${surveyId}/processing-results`,
      formData,
      {
        params: { replace },
        timeout: 120000,
        headers: {
          'Content-Type': 'multipart/form-data',
        },
        onUploadProgress: (evt) => {
          if (onProgress && evt.total) {
            onProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        },
      }
    );
    return response.data;
  },

  resolveFileUrl(pathOrUrl) {
    if (!pathOrUrl) return null;
    if (pathOrUrl.startsWith('http://') || pathOrUrl.startsWith('https://')) {
      return pathOrUrl;
    }
    return `${resolveApiOrigin()}${pathOrUrl}`;
  },
};
