import apiClient from './apiClient';
import demoSurveys from '../mock/surveys.mock.json';

export const surveyService = {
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

  /**
   * Optional endpoint for Week 2 backend integration (GET /api/surveys/{id}/results).
   * Returns null gracefully if the backend endpoint is not implemented yet.
   */
  async getResults(surveyId) {
    try {
      const response = await apiClient.get(`/surveys/${surveyId}/results`);
      return response.data;
    } catch {
      return null;
    }
  },

  async create(payload) {
    const response = await apiClient.post('/surveys', payload);
    return response.data;
  },
};
