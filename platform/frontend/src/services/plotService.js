import apiClient from './apiClient';
import demoPlots from '../mock/plots.mock.json';

export const plotService = {
  async list({ keyword = '', page = 0, size = 20 } = {}) {
    try {
      const response = await apiClient.get('/plots', {
        params: { keyword: keyword || undefined, page, size },
      });
      return {
        items: response.data?.content || [],
        total: response.data?.totalElements || 0,
        isDemo: false,
      };
    } catch {
      const filtered = demoPlots.filter((plot) => {
        if (!keyword) return true;
        const q = keyword.toLowerCase();
        return (
          plot.name.toLowerCase().includes(q) ||
          plot.cropType.toLowerCase().includes(q) ||
          (plot.ownerName || '').toLowerCase().includes(q)
        );
      });
      return {
        items: filtered,
        total: filtered.length,
        isDemo: true,
      };
    }
  },

  async create(payload) {
    const response = await apiClient.post('/plots', payload);
    return response.data;
  },

  async remove(id) {
    await apiClient.delete(`/plots/${id}`);
  },
};
