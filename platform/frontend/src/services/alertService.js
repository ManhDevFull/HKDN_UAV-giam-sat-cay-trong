import apiClient from './apiClient';

export const alertService = {
  async list({ surveyId = '', plotId = '', status = '', severity = '', page = 0, size = 50 } = {}) {
    const response = await apiClient.get('/alerts', {
      params: {
        surveyId: surveyId || undefined,
        plotId: plotId || undefined,
        status: status || undefined,
        severity: severity || undefined,
        page,
        size,
      },
    });
    return {
      items: response.data?.content || [],
      total: response.data?.totalElements || 0,
      isDemo: false,
    };
  },

  async updateStatus(alertId, status) {
    const response = await apiClient.patch(`/alerts/${alertId}/status`, { status });
    return response.data;
  },
};
