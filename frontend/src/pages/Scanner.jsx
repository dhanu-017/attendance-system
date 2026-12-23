import { useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import PageHeader, { BackLink } from '../components/PageHeader.jsx';
import { api } from '../services/api.js';

export default function Scanner() {
  const { eventId } = useParams();
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const trackRef = useRef(null);
  const detectingRef = useRef(false);
  const busyRef = useRef(false);
  const waitForRemovalRef = useRef(false);
  const animationRef = useRef(0);
  const lastDetectionTimeRef = useRef(0);
  const audioRef = useRef(null);
  const [data, setData] = useState(null);
  const [status, setStatus] = useState('Click Open Camera. Scanning starts automatically.');
  const [statusType, setStatusType] = useState('');
  const [cameraOpen, setCameraOpen] = useState(false);
  const [latest, setLatest] = useState(null);
  const [toast, setToast] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api.get(`/api/events/${eventId}`).then(setData).catch((requestError) => setError(requestError.message));
    if (!window.cv) {
      const script = document.createElement('script');
      script.src = 'https://docs.opencv.org/4.x/opencv.js';
      script.async = true;
      script.dataset.attendanceOpenCv = 'true';
      document.head.append(script);
    }
    return () => stopCamera();
  }, [eventId]);

  function setStatusMessage(message, type = '') {
    setStatus(message);
    setStatusType(type);
  }

  function notify(message) {
    setToast(message);
    window.setTimeout(() => setToast(''), 3500);
  }

  function prepareAudio() {
    try {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) return;
      if (!audioRef.current) audioRef.current = new AudioContextClass();
      if (audioRef.current.state === 'suspended') audioRef.current.resume();
    } catch (audioError) {
      console.warn('Scan audio unavailable:', audioError);
    }
  }

  function playTone(frequency, delay, duration, type, volume) {
    const context = audioRef.current;
    if (!context) return;
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const startsAt = context.currentTime + delay;
    oscillator.type = type;
    oscillator.frequency.setValueAtTime(frequency, startsAt);
    gain.gain.setValueAtTime(0.0001, startsAt);
    gain.gain.exponentialRampToValueAtTime(volume, startsAt + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, startsAt + duration);
    oscillator.connect(gain);
    gain.connect(context.destination);
    oscillator.start(startsAt);
    oscillator.stop(startsAt + duration + 0.02);
  }

  function waitForOpenCV(timeout = 15000) {
    const started = Date.now();
    return new Promise((resolve) => {
      const check = () => {
        if (window.cv && typeof window.cv.Mat === 'function' && typeof window.cv.imread === 'function') return resolve(true);
        if (Date.now() - started >= timeout) return resolve(false);
        window.setTimeout(check, 100);
      };
      check();
    });
  }

  function detectCardRectangle() {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    const cv = window.cv;
    if (!streamRef.current || !video?.videoWidth || !video?.videoHeight || !cv?.Mat) return false;
    const width = 480;
    const height = 360;
    canvas.width = width;
    canvas.height = height;
    canvas.getContext('2d', { willReadFrequently: true }).drawImage(video, 0, 0, width, height);
    let frame;
    let gray;
    let blurred;
    let edges;
    let contours;
    let hierarchy;
    try {
      frame = cv.imread(canvas);
      gray = new cv.Mat();
      blurred = new cv.Mat();
      edges = new cv.Mat();
      contours = new cv.MatVector();
      hierarchy = new cv.Mat();
      cv.cvtColor(frame, gray, cv.COLOR_RGBA2GRAY);
      cv.GaussianBlur(gray, blurred, new cv.Size(3, 3), 0, 0, cv.BORDER_DEFAULT);
      cv.Canny(blurred, edges, 40, 120);
      cv.findContours(edges, contours, hierarchy, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE);
      for (let index = 0; index < contours.size(); index += 1) {
        const contour = contours.get(index);
        const area = Math.abs(cv.contourArea(contour));
        if (area < 1200) {
          contour.delete();
          continue;
        }
        const approximation = new cv.Mat();
        cv.approxPolyDP(contour, approximation, 0.04 * cv.arcLength(contour, true), true);
        let found = false;
        if (approximation.rows === 4 && cv.isContourConvex(approximation)) {
          const bounds = cv.boundingRect(approximation);
          const ratio = bounds.width / Math.max(1, bounds.height);
          const allowedRatio = (ratio >= 0.85 && ratio <= 1.15) || (ratio >= 1.2 && ratio <= 1.95) || (ratio >= 0.52 && ratio <= 0.83);
          found = bounds.width * bounds.height >= 3500 && allowedRatio;
        }
        approximation.delete();
        contour.delete();
        if (found) return true;
      }
      return false;
    } catch (detectorError) {
      console.warn('Fast card detection error:', detectorError);
      return false;
    } finally {
      [frame, gray, blurred, edges, contours, hierarchy].forEach((matrix) => {
        if (matrix) {
          try { matrix.delete(); } catch { /* OpenCV may already have released the matrix. */ }
        }
      });
    }
  }

  function captureOriginalPhoto() {
    const video = videoRef.current;
    if (!trackRef.current || !video?.videoWidth || !video?.videoHeight) return Promise.reject(new Error('Camera frame is unavailable.'));
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d', { alpha: false }).drawImage(video, 0, 0, video.videoWidth, video.videoHeight);
    return new Promise((resolve, reject) => canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error('Could not capture the camera frame.')), 'image/jpeg', 0.9));
  }

  async function sendScan() {
    if (!streamRef.current || busyRef.current) return;
    busyRef.current = true;
    setStatusMessage('Card detected. Capturing original camera photo…', 'busy');
    try {
      const photo = await captureOriginalPhoto();
      setStatusMessage('Sending the captured image directly to OpenRouter…', 'busy');
      const result = await api.request(`/api/scan-image/${eventId}`, {
        method: 'POST',
        headers: { 'Content-Type': photo.type || 'image/jpeg' },
        body: photo,
      });
      const student = result.student;
      setLatest(student);
      setData((current) => ({ ...current, attendance: [{ ...student, student_name: student.name, check_in_time: new Date().toISOString() }, ...current.attendance] }));
      playTone(660, 0, 0.11, 'sine', 0.055);
      playTone(880, 0.09, 0.16, 'sine', 0.065);
      setStatusMessage(`Scan successful: ${student.name}. Waiting for the next card…`, 'success');
      notify(`Scan successful: ${student.name}`);
      waitForRemovalRef.current = true;
    } catch (scanError) {
      playTone(240, 0, 0.14, 'square', 0.035);
      playTone(180, 0.12, 0.18, 'square', 0.03);
      setStatusMessage(scanError.message, 'fail');
      notify(scanError.message);
      window.setTimeout(() => { waitForRemovalRef.current = false; }, 1500);
    } finally {
      busyRef.current = false;
    }
  }

  async function detectionLoop() {
    if (!detectingRef.current) return;
    const now = performance.now();
    if (now - lastDetectionTimeRef.current < 33) {
      animationRef.current = window.requestAnimationFrame(detectionLoop);
      return;
    }
    lastDetectionTimeRef.current = now;
    const detected = detectCardRectangle();
    if (!detected && waitForRemovalRef.current) waitForRemovalRef.current = false;
    if (detected && !busyRef.current && !waitForRemovalRef.current) {
      await sendScan();
    }
    if (detectingRef.current) animationRef.current = window.requestAnimationFrame(detectionLoop);
  }

  async function startCamera() {
    try {
      prepareAudio();
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('Camera is unavailable. Open this page using localhost or HTTPS.');
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 640, max: 640 }, height: { ideal: 480, max: 480 }, frameRate: { ideal: 30, max: 30 } },
        audio: false,
      });
      streamRef.current = stream;
      trackRef.current = stream.getVideoTracks()[0];
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
      setCameraOpen(true);
      setStatusMessage('Camera ready. Looking automatically for an ID card…', 'success');
      if (!(await waitForOpenCV())) throw new Error('The card detector could not be loaded. Check your internet connection and reload.');
      detectingRef.current = true;
      lastDetectionTimeRef.current = 0;
      waitForRemovalRef.current = false;
      animationRef.current = window.requestAnimationFrame(detectionLoop);
    } catch (cameraError) {
      stopCamera();
      setStatusMessage(`Camera setup failed: ${cameraError.message}`, 'fail');
      notify(`Camera setup failed: ${cameraError.message}`);
    }
  }

  function stopCamera() {
    detectingRef.current = false;
    busyRef.current = false;
    window.cancelAnimationFrame(animationRef.current);
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    trackRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraOpen(false);
  }

  const attendancePath = `/events/${eventId}`;

  return <div className="app-page">
    <PageHeader actions={<><BackLink to="/dashboard">Dashboard</BackLink><BackLink to={attendancePath}>Event attendance</BackLink><BackLink to={`${attendancePath}/reports`}>Reports</BackLink></>} />
    <main className="scanner-wrap">
      {error && <div className="notice error-notice" role="alert">{error}</div>}
      {data && <div className="scanner-event-title"><h1>Live Attendance Scanner</h1><strong>{data.event.event_name}</strong><span>{data.event.event_date} · {data.event.venue}</span></div>}
      <div className="scanner-grid">
        <section className="content-section camera-panel"><h2>Camera</h2><div className="camera-wrap"><video ref={videoRef} autoPlay playsInline muted /><div className="guide"><span>Place the ID card / square inside the frame</span></div></div><canvas ref={canvasRef} hidden /><div className="form-actions"><button className="button green-button" type="button" onClick={startCamera} disabled={cameraOpen || !data || data.event.status !== 'active'}>Open Camera</button><button className="button danger-button" type="button" onClick={stopCamera} disabled={!cameraOpen}>Stop Camera</button></div><div className={`scan-status ${statusType}`} aria-live="polite">{status}</div></section>
        <aside className="content-section"><h2>Latest scan result</h2><div className="scan-result">{latest ? <>{[['Name', latest.name], ['Register number', latest.register_number], ['Branch', latest.branch], ['Year', `Year ${latest.year}`]].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}</> : <p>Student details and scan status will appear here automatically.</p>}</div><p className="subheading">Scanning is automatic. Keep the ID card inside the guide until it is captured.</p></aside>
      </div>
      <section className="content-section"><h2>Scanned students <span className="count-pill">{data?.attendance.length || 0}</span></h2><div className="table-scroll"><table><thead><tr><th>Register No.</th><th>Name</th><th>Branch</th><th>Year</th><th>Time</th></tr></thead><tbody>{data?.attendance.map((student, index) => <tr key={`${student.register_number}-${index}`}><td>{student.register_number}</td><td>{student.student_name}</td><td>{student.branch}</td><td>{student.year}</td><td>{new Date(student.check_in_time).toLocaleString()}</td></tr>)}</tbody></table></div></section>
    </main>
    {toast && <div className="toast-message" role="status">{toast}</div>}
  </div>;
}