import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import PageHeader, { BackLink } from '../components/PageHeader.jsx';
import { useAuth } from '../context/AuthContext.jsx';
import { api } from '../services/api.js';

function dateText(value) {
  return value ? new Date(`${String(value).slice(0, 10)}T00:00:00`).toLocaleDateString() : '';
}

export default function Reports() {
  const { eventId } = useParams();
  const { user } = useAuth();
  const admin = user?.role === 'super_admin';
  const attendancePath = admin ? `/admin-events/${eventId}` : `/events/${eventId}`;
  const [data, setData] = useState(null);
  const [branch, setBranch] = useState('');
  const [year, setYear] = useState('');
  const [error, setError] = useState('');
  const [downloading, setDownloading] = useState('');

  useEffect(() => {
    api.get(`/api/events/${eventId}/reports/options`).then(setData).catch((requestError) => setError(requestError.message));
  }, [eventId]);

  function reportPath(type) {
    const params = new URLSearchParams();
    if (branch) params.set('branch', branch);
    if (year) params.set('year', year);
    const query = params.toString();
    return `/api/events/${eventId}/reports/${type}${query ? `?${query}` : ''}`;
  }

  async function download(type) {
    setDownloading(type);
    setError('');
    try {
      const response = await api.request(reportPath(type));
      const blob = await response.blob();
      const contentDisposition = response.headers.get('Content-Disposition') || '';
      const encodedName = contentDisposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
      const plainName = contentDisposition.match(/filename="?([^";]+)"?/i)?.[1];
      const filename = encodedName ? decodeURIComponent(encodedName) : plainName || `attendance-report.${type === 'excel' ? 'xlsx' : type}`;
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setDownloading('');
    }
  }

  const selection = !branch && !year ? 'All scanned students will be included.' : [branch && `Branch: ${branch}`, year && `Year: ${year} Year`].filter(Boolean).join(' · ');

  return <div className="app-page">
    <PageHeader actions={<BackLink to={attendancePath}>Attendance</BackLink>}>College Event Attendance · Report</PageHeader>
    <main className="narrow-content">
      {error && <div className="notice error-notice" role="alert">{error}</div>}
      {data ? <>
        <section className="content-section report-summary"><h1 className="page-title">{data.event.event_name}</h1><p className="subheading">Choose a category and generate the report.</p><div className="detail-grid three-columns"><div><span>Date</span><strong>{dateText(data.event.event_date)}</strong></div><div><span>Venue</span><strong>{data.event.venue}</strong></div><div><span>Report</span><strong>Event details + student list</strong></div></div></section>
        <section className="content-section">
          <h2>Categorize Students</h2><p className="subheading">Select a branch and/or year. The generated report will contain only matching students after the event details.</p>
          <div className="filter-grid"><div className="field"><label htmlFor="branch">Branch</label><select className="form-control" id="branch" value={branch} onChange={(event) => setBranch(event.target.value)}><option value="">All branches</option>{data.branches.map((value) => <option key={value}>{value}</option>)}</select></div><div className="field"><label htmlFor="year">Year</label><select className="form-control" id="year" value={year} onChange={(event) => setYear(event.target.value)}><option value="">All years</option>{data.years.map((value) => <option key={value} value={value}>{value} Year</option>)}</select></div></div>
          <div className="selection-box">{selection}</div>
          <div className="action-row"><button className="button red-button" type="button" onClick={() => download('pdf')} disabled={Boolean(downloading)}>{downloading === 'pdf' ? 'Generating…' : 'Generate PDF'}</button><button className="button green-button" type="button" onClick={() => download('excel')} disabled={Boolean(downloading)}>{downloading === 'excel' ? 'Generating…' : 'Generate Excel'}</button><button className="button cyan-button" type="button" onClick={() => download('csv')} disabled={Boolean(downloading)}>{downloading === 'csv' ? 'Generating…' : 'Generate CSV'}</button><Link className="button gray-button" to={attendancePath}>Back to Attendance</Link></div>
        </section>
      </> : !error && <p className="muted">Loading report options…</p>}
    </main>
  </div>;
}