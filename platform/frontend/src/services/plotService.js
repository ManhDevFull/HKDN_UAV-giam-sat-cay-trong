import apiClient from './apiClient';

export const plotService = {
  async list({ keyword = '', page = 0, size = 20 } = {}) {
    const response = await apiClient.get('/plots', {
      params: { keyword: keyword || undefined, page, size },
    });
    return {
      items: response.data?.content || [],
      total: response.data?.totalElements || 0,
      isDemo: false,
    };
  },

  async create(payload) {
    const response = await apiClient.post('/plots', payload);
    return response.data;
  },

  async remove(id) {
    await apiClient.delete(`/plots/${id}`);
  },
};
