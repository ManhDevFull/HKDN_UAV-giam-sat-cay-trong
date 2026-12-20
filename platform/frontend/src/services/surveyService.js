import apiClient from './apiClient';
import demoSurveys from '../mock/surveys.mock.json';

function resolveApiOrigin() {
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api';
  return apiBase.replace(/\/api\/?$/, '');
}

// Xây dựng đối tượng kết quả mô tả (demo) từ một bản ghi survey mẫu, dùng khi
// Backend chưa sẵn sàng để frontend vẫn có thể xem/chuyển đổi chi tiết giữa các đợt khảo sát.
function buildDemoResults(demo) {
  const base = `${resolveApiOrigin()}/demo`;
  const completed = demo.processingStatus === 'COMPLETED';
  return {
    id: demo.id,
    surveyId: demo.id,
    surveyCode: demo.surveyCode,
    plotName: demo.plotName,
    processingStatus: demo.processingStatus,
    startedAt: demo.startedAt,
    endedAt: demo.endedAt,
    operator: demo.operator || '—',
    cameraFilter: demo.cameraFilter || '—',
    analysisUnitCount: completed ? 24 : 0,
    alertCount: completed ? 3 : 0,
    orthomosaicDownloadUrl: completed ? `${base}/${demo.id}/orthomosaic.tif` : null,
    orthoPreviewUrl: completed ? `${base}/${demo.id}/ortho-preview.png` : null,
    ndviDownloadUrl: completed ? `${base}/${demo.id}/ndvi.tif` : null,
    ndviPreviewUrl: completed ? `${base}/${demo.id}/ndvi-preview.png` : null,
    vegetationMaskDownloadUrl: null,
    gridDownloadUrl: completed ? `${base}/${demo.id}/grid.geojson` : null,
    statisticsDownloadUrl: completed ? `${base}/${demo.id}/statistics.json` : null,
    alertsDownloadUrl: completed ? `${base}/${demo.id}/alerts.geojson` : null,
    processingReportDownloadUrl: completed ? `${base}/${demo.id}/summary.json` : null,
    indexValues: completed
      ? [
          {
            id: 1,
            unitCode: 'UNIT-01',
            indexName: 'NDVI',
            meanValue: 0.62,
            medianValue: 0.61,
            stdValue: 0.08,
            minValue: 0.45,
            maxValue: 0.78,
            pixelCount: 4500,
            centerLat: 10.8,
            centerLon: 106.7,
          },
          {
            id: 2,
            unitCode: 'UNIT-02',
            indexName: 'NDVI',
            meanValue: 0.48,
            medianValue: 0.47,
            stdValue: 0.1,
            minValue: 0.3,
            maxValue: 0.65,
            pixelCount: 3800,
            centerLat: 10.82,
            centerLon: 106.72,
          },
        ]
      : [],
    processingReport: completed
      ? { summary: 'Báo cáo xử lý mẫu (demo)', units: 24, alerts: 3, generatedAt: new Date().toISOString() }
      : null,
  };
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
    try {
      const response = await apiClient.get(`/surveys/${surveyId}`);
      return response.data;
    } catch {
      const demo = demoSurveys.find((s) => s.id === surveyId);
      if (demo) return demo;
      throw new Error(`Survey ${surveyId} not found`);
    }
  },

  async getResults(surveyId) {
    try {
      const response = await apiClient.get(`/surveys/${surveyId}/results`);
      return response.data;
    } catch {
      const demo = demoSurveys.find((s) => s.id === surveyId);
      if (demo) return buildDemoResults(demo);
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
