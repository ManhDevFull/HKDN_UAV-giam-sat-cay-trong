import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { plotService } from '../../services/plotService';
import { alertService } from '../../services/alertService';

export default function DashboardPage() {
  const [plots, setPlots] = useState([]);
  const [alertCount, setAlertCount] = useState(0);
  const [isDemo, setIsDemo] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    setError('');
    plotService
      .list({ size: 50 })
      .then((res) => {
        setPlots(res.items);
        setIsDemo(res.isDemo);
      })
      .catch((err) => setError(err.message || 'Không thể kết nối Backend API.'));
    alertService
      .list({ size: 1 })
      .then((res) => {
        setAlertCount(res.total);
      })
      .catch((err) => setError((prev) => prev || err.message || 'Không thể tải danh sách cảnh báo.'));
  }, []);

  const totalAreaHa =
    plots.reduce((sum, p) => sum + (Number(p.areaM2) || 0), 0) / 10000;

  return (
    <div>
      <div className="page-header">
        <h2>Tổng quan hệ thống AgriScan</h2>
        <Link to="/map" className="btn btn-primary" style={{ textDecoration: 'none' }}>
          Mở bản đồ giám sát
        </Link>
      </div>

      {error && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b' }}>
          <strong>Lỗi kết nối API:</strong> {error}
        </div>
      )}

      {isDemo && (
        <div className="demo-banner">
          <strong>Chế độ DEMO:</strong> Chưa kết nối được Backend API — đang hiển thị dữ liệu mẫu từ{' '}
          <code>src/mock/</code>.
        </div>
      )}

      <div className="card-grid">
        <div className="card">
          <h3>Tổng số vùng trồng (Plots)</h3>
          <div className="stat-value">{plots.length}</div>
        </div>
        <div className="card">
          <h3>Tổng diện tích giám sát</h3>
          <div className="stat-value">{totalAreaHa.toFixed(2)} ha</div>
        </div>
        <div className="card">
          <h3>Cảnh báo bất thường {isDemo ? '(DEMO)' : ''}</h3>
          <div className="stat-value">{alertCount}</div>
        </div>
      </div>

      <div className="card">
        <h3>Trạng thái nền tảng</h3>
        <p style={{ margin: 0, color: '#4b5563' }}>
          Hệ quy chiếu chuẩn: <strong>EPSG:4326 (WGS 84)</strong>. Sẵn sàng đồng bộ dữ liệu vùng trồng,
          đợt khảo sát đa phổ và bản đồ chỉ số NDVI từ Backend Spring Boot + PostGIS.
        </p>
      </div>
    </div>
  );
}
