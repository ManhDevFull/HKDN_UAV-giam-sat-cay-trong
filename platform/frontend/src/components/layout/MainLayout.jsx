import { NavLink, Outlet } from 'react-router-dom';
import './MainLayout.css';

const NAV_ITEMS = [
  { to: '/', label: 'Tổng quan', end: true },
  { to: '/plots', label: 'Quản lý Plot' },
  { to: '/surveys', label: 'Quản lý Survey' },
  { to: '/alerts', label: 'Danh sách cảnh báo' },
  { to: '/map', label: 'Bản đồ giám sát' },
];

export default function MainLayout() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-badge">AS</div>
          <div>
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
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <small>EPSG:4326 · PostGIS + Leaflet</small>
        </div>
      </aside>

      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
