import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import PageHeader, { BackLink } from '../components/PageHeader.jsx';
import PasswordInput from '../components/PasswordInput.jsx';
import { api } from '../services/api.js';

function dateText(value) {
  return value ? new Date(value).toLocaleDateString() : '';
}

export default function UserDetails() {
  const { userId } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [active, setActive] = useState(true);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadUser() {
    const result = await api.get(`/api/admin/users/${userId}`);
    setData(result);
    setUsername(result.user.username);
    setActive(result.user.is_active);
  }

  useEffect(() => {
    loadUser().catch((error) => setMessage(error.message));
  }, [userId]);

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      const result = await api.patch(`/api/admin/users/${userId}`, { username, password, is_active: active });
      setMessage(result.message);
      setPassword('');
      await loadUser();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function deleteUser() {
    if (!window.confirm('Delete this user and all of their events, students, and attendance records?')) return;
    try {
      await api.delete(`/api/admin/users/${userId}`);
      navigate('/admin', { replace: true });
    } catch (error) {
      setMessage(error.message);
    }
  }

  return <div className="app-page">
    <PageHeader actions={<BackLink to="/admin">Admin Dashboard</BackLink>}>User Details{data ? ` · ${data.user.username}` : ''}</PageHeader>
    <main className="content-wrap">
      {message && <div className="notice" role="status">{message}</div>}
      {data ? <>
        <section className="content-section">
          <h2>Account Information</h2>
          <form onSubmit={save}>
            <div className="form-grid"><div className="field"><label htmlFor="username">Username</label><input className="form-control" id="username" value={username} onChange={(event) => setUsername(event.target.value)} required /></div><div className="field"><label htmlFor="new-password">New Password (leave blank to keep)</label><PasswordInput id="new-password" value={password} onChange={(event) => setPassword(event.target.value)} minLength={password ? 8 : undefined} autoComplete="new-password" /></div></div>
            <label className="checkbox-row"><input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} /> Account active</label>
            <p><strong>Created:</strong> {dateText(data.user.created_at)}</p>
            <button className="button green-button" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save Changes'}</button>
          </form>
        </section>
        <section className="stats-grid three-stats"><div className="stat-item"><strong>{data.stats.event_count}</strong><span>Events</span></div><div className="stat-item"><strong>{data.stats.student_count}</strong><span>Students</span></div><div className="stat-item"><strong>{data.stats.attendance_count}</strong><span>Attendance records</span></div></section>
        <section className="content-section"><h2>Events</h2><div className="table-scroll"><table><thead><tr><th>Event</th><th>Date</th><th>Venue</th><th>Status</th><th>Attendance</th></tr></thead><tbody>{data.events.map((event) => <tr key={event.id}><td><Link to={`/admin-events/${event.id}`}>{event.event_name}</Link></td><td>{dateText(event.event_date)}</td><td>{event.venue}</td><td>{event.status}</td><td>{event.attendance_count}</td></tr>)}{!data.events.length && <tr><td colSpan="5">No events.</td></tr>}</tbody></table></div></section>
        <section className="content-section"><h2>Recent Attendance</h2><div className="table-scroll"><table><thead><tr><th>Event</th><th>Register Number</th><th>Student</th><th>Branch</th><th>Year</th><th>Time</th></tr></thead><tbody>{data.attendance.map((row, index) => <tr key={`${row.event_id}-${row.register_number}-${index}`}><td>{row.event_name}</td><td>{row.register_number}</td><td>{row.student_name}</td><td>{row.branch}</td><td>{row.year}</td><td>{new Date(row.check_in_time).toLocaleString()}</td></tr>)}{!data.attendance.length && <tr><td colSpan="6">No attendance records.</td></tr>}</tbody></table></div></section>
        <section className="content-section"><button className="button danger-button" type="button" onClick={deleteUser}>Delete User Account</button></section>
      </> : <p className="muted">Loading user details…</p>}
    </main>
  </div>;
}