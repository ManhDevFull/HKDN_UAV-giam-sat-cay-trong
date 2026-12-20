import { Navigate, Route, Routes } from 'react-router-dom';
import MainLayout from '../components/layout/MainLayout';
import DashboardPage from '../pages/Dashboard/DashboardPage';
import PlotsPage from '../pages/Plots/PlotsPage';
import SurveysPage from '../pages/Surveys/SurveysPage';
import AlertsPage from '../pages/Alerts/AlertsPage';
import FieldChecksPage from '../pages/FieldChecks/FieldChecksPage';
import MapPage from '../pages/Map/MapPage';

export default function AppRoutes() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/plots" element={<PlotsPage />} />
        <Route path="/surveys" element={<SurveysPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/field-checks" element={<FieldChecksPage />} />
        <Route path="/map" element={<MapPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
