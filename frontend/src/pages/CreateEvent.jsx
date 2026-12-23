import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { api } from '../services/api.js';

const eventTypes = ['Workshops', 'Guest Lecture', 'Cultural', 'CCA', 'AWAAZ', 'NCC', 'NSS', 'Other'];

export default function CreateEvent() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ event_name: '', event_type: 'Workshops', custom_event_type: '', event_date: '', venue: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const isOther = form.event_type === 'Other';

  function update(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.post('/api/events', form);
      navigate('/dashboard', { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return <div className="app-page">
    <PageHeader>College Event Attendance</PageHeader>
    <main className="narrow-content">
      <section className="content-section form-surface">
        <h1 className="page-title">Create New Event</h1>
        <p className="subheading">Add the event details to start recording attendance.</p>
        {error && <div className="notice error-notice" role="alert">{error}</div>}
        <form onSubmit={submit}>
          <div className="field spaced-field"><label htmlFor="event-name">Event Name</label><input className="form-control" id="event-name" name="event_name" value={form.event_name} onChange={update} required placeholder="Enter event name" /></div>
          <div className="field spaced-field"><label htmlFor="event-type">Event Type</label><select className="form-control" id="event-type" name="event_type" value={form.event_type} onChange={update}>{eventTypes.map((type) => <option key={type}>{type}</option>)}</select></div>
          {isOther && <div className="field spaced-field"><label htmlFor="custom-event-type">Custom Event Type</label><input className="form-control" id="custom-event-type" name="custom_event_type" value={form.custom_event_type} onChange={update} required placeholder="Enter event type" /></div>}
          <div className="field spaced-field"><label htmlFor="event-date">Event Date</label><input className="form-control" id="event-date" name="event_date" type="date" value={form.event_date} onChange={update} required /></div>
          <div className="field spaced-field"><label htmlFor="venue">Place / Venue</label><input className="form-control" id="venue" name="venue" value={form.venue} onChange={update} required placeholder="Enter venue" /></div>
          <div className="form-actions"><button className="button green-button" type="submit" disabled={busy}>{busy ? 'Creating…' : 'Create Event'}</button><Link className="button gray-button" to="/dashboard">Back</Link></div>
        </form>
      </section>
    </main>
  </div>;
}