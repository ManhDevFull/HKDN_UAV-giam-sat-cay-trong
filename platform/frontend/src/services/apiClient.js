import axios from 'axios';

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const data = error.response?.data;
    const message =
      data?.message ||
      error.message ||
      'Không thể kết nối đến máy chủ AgriScan';
    const err = new Error(message);
    if (Array.isArray(data?.rowErrors)) {
      err.rowErrors = data.rowErrors;
    }
    return Promise.reject(err);
  }
);

export default apiClient;
