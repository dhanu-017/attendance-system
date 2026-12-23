import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

export default function PageHeader({ children, actions }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    try {
      await logout();
    } finally {
      navigate('/login', { replace: true });
    }
  }

  return (
    <header className="page-header">
      <div className="brand">{children || `College Event Attendance · ${user?.username || ''}`}</div>
      <div className="header-actions">
        {actions}
        <button className="logout-button" type="button" onClick={handleLogout}>Logout</button>
      </div>
    </header>
  );
}

export function BackLink({ to, children = 'Back' }) {
  return <Link className="header-link" to={to}>{children}</Link>;
}