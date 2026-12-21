import React, { useContext, useState } from 'react';
import { MapContainer, TileLayer, Marker, useMapEvents } from 'react-leaflet';
import { AuthContext } from '../context/authContext';
import api from '../services/api';
import { compressImage } from '../utils/imageCompression';
import { saveOfflineDraft } from '../utils/offlineDrafts';

const DEFAULT_CENTER = [25.5358, 84.8511];

const LocationPickerEvents = ({ onPick }) => {
  useMapEvents({
    click(e) {
      onPick([e.latlng.lat, e.latlng.lng]);
    },
  });
  return null;
};

const ReportModal = ({ isOpen, onClose, onIssueReported }) => {
  const { user } = useContext(AuthContext);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('Road');
  const [severity, setSeverity] = useState(3);
  const [locationContext, setLocationContext] = useState('General');
  const [landmark, setLandmark] = useState('');
  const [reporterContact, setReporterContact] = useState('');

  const [coords, setCoords] = useState(null);
  const [imageFile, setImageFile] = useState(null);
  const [imagePreview, setImagePreview] = useState(null);
  const [aiSuggestion, setAiSuggestion] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);

  const [duplicates, setDuplicates] = useState([]);
  const [showDuplicateWarning, setShowDuplicateWarning] = useState(false);

  const [isLocating, setIsLocating] = useState(false);
  const [isCheckingDuplicates, setIsCheckingDuplicates] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!isOpen) return null;

  const resetForm = () => {
    setTitle('');
    setDescription('');
    setCategory('Road');
    setSeverity(3);
    setLocationContext('General');
    setLandmark('');
    setReporterContact('');
    setCoords(null);
    setImageFile(null);
    setImagePreview(null);
    setAiSuggestion(null);
    setDuplicates([]);
    setShowDuplicateWarning(false);
    setError('');
  };

  const handleClose = () => {
    resetForm();
    onClose();
  };

  const runAiAnalysis = async (fileToAnalyze = imageFile) => {
    if (!fileToAnalyze && !title.trim() && !description.trim()) {
      setError('Add a photo or short description first so AI can suggest category and severity.');
      return;
    }
    setError('');
    setIsAnalyzing(true);
    try {
      const formData = new FormData();
      formData.append('title', title);
      formData.append('description', description);
      formData.append('landmark', landmark);
      if (fileToAnalyze) {
        formData.append('file', fileToAnalyze);
      }
      const res = await api.post('/issues/analyze-preview', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      const data = res.data;
      setCategory(data.category);
      setSeverity(data.severity);
      if (!title.trim() && data.suggested_title) {
        setTitle(data.suggested_title);
      }
      setAiSuggestion(data);
    } catch {
      setError('Could not run AI suggestion. You can select category and severity manually.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  const handleImageChange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const compressed = await compressImage(file);
    setImageFile(compressed);
    setImagePreview(URL.createObjectURL(compressed));
    await runAiAnalysis(compressed);
  };

  const handleUseCurrentLocation = () => {
    setError('');
    if (!navigator.geolocation) {
      setError('Geolocation is not supported by your browser. Click on the map to pick a location.');
      return;
    }
    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setCoords([position.coords.latitude, position.coords.longitude]);
        setIsLocating(false);
      },
      () => {
        setError('Could not access GPS. You can click directly on the map to drop a pin.');
        setIsLocating(false);
      },
    );
  };

  const submitIssue = async (lat, lng) => {
    setIsSubmitting(true);
    setError('');
    const payload = {
      title,
      description,
      category,
      severity: Number(severity),
      location_context: locationContext,
      landmark,
      reporter_contact: !user && reporterContact.trim() ? reporterContact.trim() : null,
      latitude: lat,
      longitude: lng,
      image_url: null,
    };

    if (!navigator.onLine) {
      saveOfflineDraft(payload);
      resetForm();
      onClose();
      onIssueReported();
      setIsSubmitting(false);
      return;
    }

    try {
      let finalImageUrl = null;

      if (imageFile && user) {
        const formData = new FormData();
        formData.append('file', imageFile);
        const uploadRes = await api.post('/issues/upload-image', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        finalImageUrl = uploadRes.data.image_url;
      }

      await api.post('/issues/create', { ...payload, image_url: finalImageUrl });

      resetForm();
      onClose();
      onIssueReported();
    } catch (err) {
      if (!err.response) {
        saveOfflineDraft(payload);
        resetForm();
        onClose();
        onIssueReported();
      } else {
        setError(err.response?.data?.detail || 'Failed to submit issue. Please try again.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!coords) {
      setError('Please click "Use My Current Location" or click on the map to pin the issue.');
      return;
    }

    const [lat, lng] = coords;

    if (!showDuplicateWarning) {
      setIsCheckingDuplicates(true);
      try {
        const dupRes = await api.post('/issues/check-duplicates', {
          title,
          description,
          category,
          latitude: lat,
          longitude: lng,
          radius_meters: 250,
        });
        const found = dupRes.data?.duplicates || [];
        if (found.length > 0) {
          setDuplicates(found);
          setShowDuplicateWarning(true);
          setIsCheckingDuplicates(false);
          return;
        }
      } catch {
        // Proceed with creation if duplicate check fails
      } finally {
        setIsCheckingDuplicates(false);
      }
    }

    await submitIssue(lat, lng);
  };

  const handleUpvoteDuplicate = async (issueId) => {
    try {
      await api.post(`/issues/${issueId}/upvote`);
      resetForm();
      onClose();
      onIssueReported();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not upvote existing issue.');
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl p-6 sm:p-8 max-w-lg w-full shadow-2xl max-h-[92vh] overflow-y-auto">
        <div className="flex justify-between items-center mb-5">
          <h2 className="text-2xl font-bold text-slate-800">Report an Issue</h2>
          <button onClick={handleClose} className="text-slate-400 hover:text-slate-700 text-2xl font-bold leading-none">
            &times;
          </button>
        </div>

        {error && <p className="text-red-600 text-sm mb-4 bg-red-50 border border-red-100 p-3 rounded-lg">{error}</p>}

        {showDuplicateWarning && duplicates.length > 0 && (
          <div className="mb-5 bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-sm font-bold text-amber-900">
                  {duplicates.length} similar open {duplicates.length === 1 ? 'report' : 'reports'} found nearby
                </p>
                <p className="text-xs text-amber-700 mt-0.5">
                  Upvoting an existing report boosts its priority without creating duplicate tickets.
                </p>
              </div>
            </div>

            <div className="space-y-2 max-h-44 overflow-y-auto">
              {duplicates.map(({ issue, distance_meters }) => (
                <div key={issue.id} className="bg-white border border-amber-200 rounded-lg p-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-bold text-slate-800 truncate">{issue.title}</p>
                    <p className="text-xs text-slate-500">
                      {issue.category} · {issue.status} · {Math.round(distance_meters)}m away · {issue.upvote_count} upvotes
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleUpvoteDuplicate(issue.id)}
                    className="shrink-0 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-3 py-1.5 rounded-lg transition"
                  >
                    {issue.has_upvoted ? 'Already Upvoted' : 'Upvote Instead'}
                  </button>
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowDuplicateWarning(false)}
                className="text-xs font-semibold text-slate-600 hover:text-slate-900 px-3 py-1.5"
              >
                Edit Report
              </button>
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => coords && submitIssue(coords[0], coords[1])}
                className="bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold px-3 py-1.5 rounded-lg"
              >
                {isSubmitting ? 'Submitting...' : 'Submit New Report Anyway'}
              </button>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {!user && (
            <div className="bg-blue-50 border border-blue-100 rounded-lg p-3 text-xs text-blue-800 space-y-2">
              <p className="font-semibold">
                Reporting anonymously (optional login). Photo upload requires signing in.
              </p>
              <input
                type="text"
                value={reporterContact}
                onChange={(e) => setReporterContact(e.target.value)}
                placeholder="Optional email for status updates"
                className="w-full px-3 py-1.5 text-xs border border-blue-200 rounded-md bg-white text-slate-800"
              />
            </div>
          )}

          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-sm font-medium text-slate-700">Photo Evidence (Optional, auto-compressed)</label>
              {user && (
                <button
                  type="button"
                  disabled={isAnalyzing}
                  onClick={() => runAiAnalysis()}
                  className="text-xs font-bold text-indigo-600 hover:text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded-md"
                >
                  {isAnalyzing ? 'Analyzing...' : 'AI Auto-Detect'}
                </button>
              )}
            </div>
            <input
              type="file"
              accept="image/*"
              onChange={handleImageChange}
              className="block w-full text-sm text-slate-500 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            />
            {imagePreview && (
              <div className="mt-3 rounded-lg overflow-hidden border border-slate-200 h-32 w-full flex justify-center bg-slate-50">
                <img src={imagePreview} alt="Preview" className="object-cover h-full w-full" />
              </div>
            )}
            {aiSuggestion && (
              <div className="mt-2 bg-indigo-50 border border-indigo-100 rounded-lg p-2.5 text-xs text-indigo-800">
                <span className="font-bold">
                  {aiSuggestion.ai_provider === 'gemini' ? 'Gemini AI' : 'Smart Suggestion'}:
                </span>{' '}
                {aiSuggestion.category} (Severity {aiSuggestion.severity}/5) — {aiSuggestion.reasoning}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="Road">Road</option>
                <option value="Water">Water</option>
                <option value="Electricity">Electricity</option>
                <option value="Sanitation">Sanitation</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Severity (1–5)</label>
              <select
                value={severity}
                onChange={(e) => setSeverity(Number(e.target.value))}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value={1}>1 - Minor</option>
                <option value={2}>2 - Low</option>
                <option value={3}>3 - Moderate</option>
                <option value={4}>4 - High</option>
                <option value={5}>5 - Critical</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700">Nearby Context</label>
              <select
                value={locationContext}
                onChange={(e) => setLocationContext(e.target.value)}
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-blue-500 focus:border-blue-500"
              >
                <option value="General">General Area</option>
                <option value="School">Near School</option>
                <option value="Hospital">Near Hospital</option>
                <option value="Main Road">Main Road</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700">Landmark</label>
              <input
                type="text"
                required
                value={landmark}
                onChange={(e) => setLandmark(e.target.value)}
                placeholder="e.g., Near Gandhi Maidan"
                className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700">Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Massive Pothole"
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700">Description</label>
            <textarea
              required
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows="3"
              className="mt-1 w-full px-3 py-2 border border-slate-300 rounded-lg"
            />
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="block text-sm font-medium text-slate-700">Location Pin</label>
              <button
                type="button"
                onClick={handleUseCurrentLocation}
                disabled={isLocating}
                className="text-xs font-bold text-blue-600 hover:text-blue-700 bg-blue-50 px-3 py-1 rounded-md"
              >
                {isLocating ? 'Acquiring GPS...' : 'Use My Current Location'}
              </button>
            </div>
            <div className="h-44 rounded-xl overflow-hidden border border-slate-200">
              <MapContainer center={coords || DEFAULT_CENTER} zoom={13} className="h-full w-full z-0">
                <TileLayer
                  attribution="&copy; OpenStreetMap contributors"
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <LocationPickerEvents onPick={setCoords} />
                {coords && <Marker position={coords} />}
              </MapContainer>
            </div>
            <p className="text-[11px] text-slate-500">
              {coords
                ? `Pinned at ${coords[0].toFixed(5)}, ${coords[1].toFixed(5)} (click map to adjust)`
                : 'Click on the map or use your current GPS location.'}
            </p>
          </div>

          <button
            type="submit"
            disabled={isLocating || isCheckingDuplicates || isSubmitting}
            className={`w-full text-white py-2.5 px-4 rounded-lg font-semibold transition ${
              isLocating || isCheckingDuplicates || isSubmitting
                ? 'bg-blue-400 cursor-not-allowed'
                : 'bg-blue-600 hover:bg-blue-700'
            }`}
          >
            {isCheckingDuplicates
              ? 'Checking Nearby Reports...'
              : isSubmitting
                ? 'Uploading & Submitting...'
                : 'Submit Report'}
          </button>
        </form>
      </div>
    </div>
  );
};

export default ReportModal;
