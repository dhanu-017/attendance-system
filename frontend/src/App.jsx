import { Navigate, Route, Routes } from 'react-router-dom';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import { useAuth } from './context/AuthContext.jsx';
import AdminDashboard from './pages/AdminDashboard.jsx';
import CreateEvent from './pages/CreateEvent.jsx';
import EventAttendance from './pages/EventAttendance.jsx';
import LoginPage from './pages/LoginPage.jsx';
import Reports from './pages/Reports.jsx';
import Scanner from './pages/Scanner.jsx';
import UserDashboard from './pages/UserDashboard.jsx';
import UserDetails from './pages/UserDetails.jsx';

function LoadingHome() {
  const { user, loading } = useAuth();
  if (loading) return <main className="loading-state">Loading attendance system…</main>;
  return <Navigate to={user?.role === 'super_admin' ? '/admin' : user ? '/dashboard' : '/login'} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LoadingHome />} />
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute role="super_admin" />}>
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/admin/users/:userId" element={<UserDetails />} />
      </Route>
      <Route element={<ProtectedRoute role="user" />}>
        <Route path="/dashboard" element={<UserDashboard />} />
        <Route path="/events/new" element={<CreateEvent />} />
        <Route path="/events/:eventId" element={<EventAttendance />} />
        <Route path="/events/:eventId/scan" element={<Scanner />} />
        <Route path="/events/:eventId/reports" element={<Reports />} />
      </Route>
      <Route element={<ProtectedRoute role="super_admin" />}>
        <Route path="/admin-events/:eventId" element={<EventAttendance />} />
        <Route path="/admin-events/:eventId/reports" element={<Reports />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}