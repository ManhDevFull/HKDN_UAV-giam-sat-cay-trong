import { useCallback, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import './MainLayout.css';

const NAV_ITEMS = [
  { to: '/', label: 'Tổng quan', end: true },
  { to: '/plots', label: 'Quản lý Plot' },
  { to: '/surveys', label: 'Quản lý Survey' },
  { to: '/alerts', label: 'Danh sách cảnh báo' },
  { to: '/field-checks', label: 'Xác minh thực địa' },
  { to: '/map', label: 'Bản đồ giám sát' },
];

export default function MainLayout() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const toggleSidebar = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      setTimeout(() => {
        window.dispatchEvent(new Event('agriscan:resize'));
      }, 120);
      return next;
    });
  }, []);

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <aside className="sidebar">
        <div className="brand">
          <button
            type="button"
            className="sidebar-toggle"
            aria-label={sidebarCollapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar'}
            onClick={toggleSidebar}
            title={sidebarCollapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar'}
          >
            {sidebarCollapsed ? '»' : '«'}
          </button>

          <div className="brand-badge">AS</div>
          <div className="brand-text">
            <h1>AgriScan</h1>
            <p>Nền tảng GIS &amp; NDVI</p>
          </div>
        </div>

        <nav className="nav-list">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={item.label}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <span className="nav-icon" aria-hidden="true">
                {item.label.charAt(0)}
              </span>
              <span className="nav-label">{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <small className="footer-text">EPSG:4326 · PostGIS + Leaflet</small>
        </div>
      </aside>

      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
