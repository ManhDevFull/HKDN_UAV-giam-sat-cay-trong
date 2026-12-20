import apiClient from './apiClient';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api';

export const FIELD_CHECK_CONCLUSIONS = [
  { value: 'NORMAL', label: 'Bình thường (Không có bất thường)', color: '#10b981' },
  { value: 'WATER_STRESS', label: 'Thiếu nước / Hạn hán cục bộ', color: '#f59e0b' },
  { value: 'NUTRIENT_STRESS', label: 'Thiếu dinh dưỡng / Vàng lá', color: '#f97316' },
  { value: 'PEST_OR_DISEASE_SUSPECTED', label: 'Nghi ngờ sâu bệnh hại', color: '#ef4444' },
  { value: 'OTHER', label: 'Nguyên nhân khác', color: '#6b7280' },
];

export const CONCLUSION_LABEL_MAP = Object.fromEntries(
  FIELD_CHECK_CONCLUSIONS.map((c) => [c.value, c])
);

export const fieldCheckService = {
  async list({ alertId = '', surveyId = '', plotId = '', conclusion = '', page = 0, size = 50 } = {}) {
    const response = await apiClient.get('/field-checks', {
      params: {
        alertId: alertId || undefined,
        surveyId: surveyId || undefined,
        plotId: plotId || undefined,
        conclusion: conclusion || undefined,
        page,
        size,
      },
    });
    return {
      items: response.data?.content || [],
      total: response.data?.totalElements || 0,
    };
  },

  async create(payload, imageFile = null) {
    const formData = new FormData();
    formData.append(
      'data',
      new Blob([JSON.stringify(payload)], { type: 'application/json' })
    );
    if (imageFile) {
      formData.append('image', imageFile);
    }
    const response = await apiClient.post('/field-checks', formData, {
      headers: {
        'Content-Type': undefined,
      },
    });
    return response.data;
  },

  getImageUrl(imageUrlOrId) {
    if (!imageUrlOrId) return null;
    if (imageUrlOrId.startsWith('http')) return imageUrlOrId;
    if (imageUrlOrId.startsWith('/api/')) {
      return `${API_BASE_URL.replace(/\/api\/?$/, '')}${imageUrlOrId}`;
    }
    return `${API_BASE_URL}/field-checks/${imageUrlOrId}/image`;
  },

  async exportWorkOrder({
    format = 'xlsx',
    alertIds = [],
    surveyId = '',
    plotId = '',
    status = '',
    severity = '',
    assignee = '',
    note = '',
  } = {}) {
    const params = new URLSearchParams();
    params.set('format', format);
    if (alertIds.length > 0) {
      alertIds.forEach((id) => params.append('alertIds', id));
    }
    if (surveyId) params.set('surveyId', surveyId);
    if (plotId) params.set('plotId', plotId);
    if (status) params.set('status', status);
    if (severity) params.set('severity', severity);
    if (assignee) params.set('assignee', assignee);
    if (note) params.set('note', note);

    const response = await apiClient.get(`/alerts/work-order/export?${params.toString()}`, {
      responseType: 'blob',
    });

    const dateTag = new Date().toISOString().slice(0, 10);
    const filename = `phieu-giao-viec-${dateTag}.${format}`;
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },
};
