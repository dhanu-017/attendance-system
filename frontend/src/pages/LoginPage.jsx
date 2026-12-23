import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import PasswordInput from '../components/PasswordInput.jsx';
import { useAuth } from '../context/AuthContext.jsx';

export default function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to={user.role === 'super_admin' ? '/admin' : '/dashboard'} replace />;

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const account = await login(username, password);
      navigate(account.role === 'super_admin' ? '/admin' : '/dashboard', { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-container">
        <div className="logo" aria-hidden="true">🎓</div>
        <h1>Admin Login</h1>
        <p className="subtitle">College Event Attendance Management System</p>
        {error && <div className="message error" role="alert">{error}</div>}
        <form onSubmit={submit}>
          <label htmlFor="username">Username</label>
          <input id="username" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" required autoFocus />
          <label htmlFor="password">Password</label>
          <PasswordInput id="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
          <button className="primary-button login-button" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Login'}</button>
        </form>
        <div className="footer">College Event Attendance System</div>
      </section>
    </main>
  );
}