import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import PageHeader, { BackLink } from '../components/PageHeader.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { api } from '../services/api.js';

function dateText(value) {
  return value ? new Date(`${String(value).slice(0, 10)}T00:00:00`).toLocaleDateString() : '';
}

export default function EventAttendance() {
  const { eventId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const admin = user?.role === 'super_admin';
  const base = admin ? `/admin-events/${eventId}` : `/events/${eventId}`;
  const [data, setData] = useState(null);
  const [message, setMessage] = useState('');

  async function loadEvent() {
    setData(await api.get(`/api/events/${eventId}`));
  }

  useEffect(() => {
    loadEvent().catch((error) => setMessage(error.message));
  }, [eventId]);

  async function removeAttendance(registerNumber) {
    if (!window.confirm('Remove this student from attendance?')) return;
    try {
      await api.delete(`/api/events/${eventId}/attendance/${encodeURIComponent(registerNumber)}`);
      await loadEvent();
      setMessage('Student attendance removed from this event.');
    } catch (error) {
      setMessage(error.message);
    }
  }

  return <div className="app-page">
    <PageHeader actions={<BackLink to={admin ? '/admin' : '/dashboard'}>{admin ? 'Admin Dashboard' : 'Dashboard'}</BackLink>} />
    <main className="content-wrap">
      {message && <div className="notice" role="status">{message}</div>}
      {data ? <>
        <section className="content-section event-summary">
          <h1 className="page-title">{data.event.event_name}</h1><p className="subheading">Event attendance</p>
          <div className="detail-grid"><div><span>Date</span><strong>{dateText(data.event.event_date)}</strong></div><div><span>Venue</span><strong>{data.event.venue}</strong></div><div><span>Status</span><strong>{data.event.status}</strong></div><div><span>Total attendees</span><strong className="green-text">{data.attendance.length}</strong></div></div>
        </section>
        <div className="action-row"><Link className="button blue-button" to={`${base}/scan`}>Scan More Students</Link><Link className="button purple-button" to={`${base}/reports`}>Generate Report</Link><Link className="button gray-button" to={admin ? '/admin' : '/dashboard'}>Back to Dashboard</Link></div>
        <section className="content-section">
          <h2>Student Attendance List</h2>
          {data.attendance.length ? <div className="table-scroll attendance-table"><table><thead><tr><th>S.No.</th><th>Register Number</th><th>Student Name</th><th>Branch</th><th>Year</th><th>Check-in Time</th><th>Action</th></tr></thead><tbody>
            {data.attendance.map((student, index) => <tr key={`${student.register_number}-${student.check_in_time}`}><td>{index + 1}</td><td>{student.register_number}</td><td>{student.student_name}</td><td>{student.branch}</td><td>{student.year} Year</td><td>{new Date(student.check_in_time).toLocaleString()}</td><td><button className="button danger-button compact-button" type="button" onClick={() => removeAttendance(student.register_number)}>Delete</button></td></tr>)}
          </tbody></table></div> : <div className="empty-inline">No students have been recorded for this event yet.</div>}
        </section>
      </> : <p className="muted">Loading attendance…</p>}
    </main>
  </div>;
}