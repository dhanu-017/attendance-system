import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import PasswordInput from '../components/PasswordInput.jsx';
import { api } from '../services/api.js';

const statLabels = [
  ['total_users', 'Total users'],
  ['active_users', 'Active users'],
  ['inactive_users', 'Inactive users'],
  ['total_events', 'Total events'],
  ['total_students', 'Total students'],
  ['total_attendance', 'Attendance records'],
];

function dateText(value) {
  return value ? new Date(value).toLocaleDateString() : '';
}

export default function AdminDashboard() {
  const [data, setData] = useState(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadDashboard() {
    const result = await api.get('/api/admin/dashboard');
    setData(result);
  }

  useEffect(() => {
    loadDashboard().catch((error) => setMessage(error.message));
  }, []);

  async function createUser(event) {
    event.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      const result = await api.post('/api/admin/users', { username, password });
      setMessage(result.message);
      setUsername('');
      setPassword('');
      await loadDashboard();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-page">
      <PageHeader>College Event Attendance · Super Admin</PageHeader>
      <main className="content-wrap">
        <h1 className="page-title">Admin Dashboard</h1>
        {message && <div className="notice" role="status">{message}</div>}
        {data && <section className="stats-grid" aria-label="Overall statistics">
          {statLabels.map(([key, label]) => <div className="stat-item" key={key}><strong>{data.overall[key]}</strong><span>{label}</span></div>)}
        </section>}
        <section className="content-section">
          <h2>Create Normal User</h2>
          <form className="create-user-form" onSubmit={createUser}>
            <div className="field"><label htmlFor="new-username">Username</label><input id="new-username" value={username} onChange={(event) => setUsername(event.target.value)} required /></div>
            <div className="field"><label htmlFor="new-password">Password</label><PasswordInput id="new-password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required autoComplete="new-password" /></div>
            <button className="button green-button" type="submit" disabled={busy}>{busy ? 'Creating…' : 'Create User'}</button>
          </form>
        </section>
        <section className="content-section">
          <h2>User Management</h2>
          {data ? <div className="table-scroll"><table><thead><tr><th>Username</th><th>Status</th><th>Created</th><th>Events</th><th>Attendance</th><th>Actions</th></tr></thead>
            <tbody>{data.users.map((user) => <tr key={user.id}><td>{user.username}</td><td><span className={`status-pill ${user.is_active ? 'is-active' : 'is-inactive'}`}>{user.is_active ? 'Active' : 'Inactive'}</span></td><td>{dateText(user.created_at)}</td><td>{user.event_count}</td><td>{user.attendance_count}</td><td><Link className="button blue-button" to={`/admin/users/${user.id}`}>View / Edit</Link></td></tr>)}
              {!data.users.length && <tr><td colSpan="6">No normal users created.</td></tr>}
            </tbody></table></div> : <p className="muted">Loading users…</p>}
        </section>
      </main>
    </div>
  );
}