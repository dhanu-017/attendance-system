import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { api } from '../services/api.js';

function displayDate(value) {
  return value ? new Date(`${String(value).slice(0, 10)}T00:00:00`).toLocaleDateString() : '';
}

export default function UserDashboard() {
  const [data, setData] = useState(null);
  const [message, setMessage] = useState('');

  async function loadDashboard() {
    setData(await api.get('/api/dashboard'));
  }

  useEffect(() => {
    loadDashboard().catch((error) => setMessage(error.message));
  }, []);

  async function deleteEvent(eventId) {
    if (!window.confirm('Delete this event and all its attendance records?')) return;
    try {
      await api.delete(`/api/events/${eventId}`);
      await loadDashboard();
      setMessage('Event and its attendance records deleted.');
    } catch (error) {
      setMessage(error.message);
    }
  }

  return (
    <div className="app-page">
      <PageHeader />
      <main className="content-wrap">
        <div className="page-heading-row"><div><h1 className="page-title">{data?.username ? `${data.username}'s Dashboard` : 'Dashboard'}</h1><p className="subheading">Manage events and attendance reports</p></div><Link className="button green-button" to="/events/new">+ Create New Event</Link></div>
        {message && <div className="notice" role="status">{message}</div>}
        {data ? data.events.length ? <div className="event-grid">
          {data.events.map((event) => <article className="event-card" key={event.id}>
            <h2>{event.event_name}</h2>
            <dl className="event-meta"><div><dt>Date</dt><dd>{displayDate(event.event_date)}</dd></div><div><dt>Venue</dt><dd>{event.venue}</dd></div><div><dt>Status</dt><dd><span className={`status-pill ${event.status === 'active' ? 'is-active' : 'is-neutral'}`}>{event.status}</span></dd></div></dl>
            <p className="attendance-count">{event.total_attendees} attendee{event.total_attendees === 1 ? '' : 's'}</p>
            <div className="event-actions"><Link className="button blue-button" to={`/events/${event.id}/scan`}>Scan ID</Link><Link className="button cyan-button" to={`/events/${event.id}`}>Attendance</Link><Link className="button purple-button" to={`/events/${event.id}/reports`}>Report</Link></div>
            <button className="button danger-button full-button" type="button" onClick={() => deleteEvent(event.id)}>Delete Event</button>
          </article>)}
        </div> : <section className="empty-state"><h2>No Events Created</h2><p>Create your first event to start recording attendance.</p><Link className="button green-button" to="/events/new">Create Event</Link></section> : <p className="muted">Loading events…</p>}
      </main>
    </div>
  );
}