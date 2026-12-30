import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../services/api';
import { compressImage } from '../utils/imageCompression';

const STATUS_BADGE = {
  Resolved: 'bg-green-100 text-green-700',
  'In Progress': 'bg-blue-100 text-blue-700',
  Acknowledged: 'bg-indigo-100 text-indigo-700',
  Reopened: 'bg-orange-100 text-orange-700',
  Reported: 'bg-yellow-100 text-yellow-700',
  Withdrawn: 'bg-slate-200 text-slate-600',
};

const IssueDetailModal = ({ issue, user, onClose, onUpdated, onDeleted }) => {
  const queryClient = useQueryClient();
  const [commentText, setCommentText] = useState('');
  const [nextStatus, setNextStatus] = useState(issue?.status || 'Acknowledged');
  const [statusNote, setStatusNote] = useState('');
  const [proofFile, setProofFile] = useState(null);
  const [reopenNote, setReopenNote] = useState('');
  const [withdrawNote, setWithdrawNote] = useState('');
  const [actionError, setActionError] = useState('');

  const issueId = issue?.id;

  const { data: timeline = [] } = useQuery({
    queryKey: ['issue-timeline', issueId],
    enabled: Boolean(issueId),
    queryFn: async () => {
      const res = await api.get(`/issues/${issueId}/timeline`);
      return res.data;
    },
  });

  const { data: comments = [] } = useQuery({
    queryKey: ['issue-comments', issueId],
    enabled: Boolean(issueId),
    queryFn: async () => {
      const res = await api.get(`/issues/${issueId}/comments`);
      return res.data;
    },
  });

  const commentMutation = useMutation({
    mutationFn: (content) => api.post(`/issues/${issueId}/comments`, { content }),
    onSuccess: () => {
      setCommentText('');
      setActionError('');
      queryClient.invalidateQueries({ queryKey: ['issue-comments', issueId] });
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Failed to post comment.');
    },
  });

  const statusMutation = useMutation({
    mutationFn: async () => {
      let proofUrl = null;
      if (proofFile) {
        const compressed = await compressImage(proofFile);
        const formData = new FormData();
        formData.append('file', compressed);
        const uploadRes = await api.post('/issues/upload-image', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        proofUrl = uploadRes.data.image_url;
      }
      return api.patch(`/issues/${issueId}/status`, {
        status: nextStatus,
        note: statusNote.trim() || null,
        proof_image_url: proofUrl,
      });
    },
    onSuccess: (res) => {
      setStatusNote('');
      setProofFile(null);
      setActionError('');
      queryClient.invalidateQueries({ queryKey: ['issue-timeline', issueId] });
      onUpdated(res.data);
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Failed to update status.');
    },
  });

  const reopenMutation = useMutation({
    mutationFn: () => api.post(`/issues/${issueId}/reopen`, { note: reopenNote.trim() || null }),
    onSuccess: (res) => {
      setReopenNote('');
      setActionError('');
      queryClient.invalidateQueries({ queryKey: ['issue-timeline', issueId] });
      onUpdated(res.data);
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Could not reopen issue.');
    },
  });

  const confirmFixMutation = useMutation({
    mutationFn: () => api.post(`/issues/${issueId}/confirm-fix`, { note: 'Citizen confirmed the fix.' }),
    onSuccess: (res) => {
      setActionError('');
      queryClient.invalidateQueries({ queryKey: ['issue-timeline', issueId] });
      onUpdated(res.data);
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Could not confirm fix.');
    },
  });

  const withdrawMutation = useMutation({
    mutationFn: () => api.post(`/issues/${issueId}/withdraw`, { note: withdrawNote.trim() || null }),
    onSuccess: (res) => {
      setWithdrawNote('');
      setActionError('');
      queryClient.invalidateQueries({ queryKey: ['issue-timeline', issueId] });
      onUpdated(res.data);
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Could not withdraw issue.');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.delete(`/issues/${issueId}`),
    onSuccess: () => {
      setActionError('');
      if (onDeleted) onDeleted(issueId);
      onClose();
    },
    onError: (err) => {
      setActionError(err.response?.data?.detail || 'Could not delete issue.');
    },
  });

  if (!issue) return null;

  const isReporter = user?.id === issue.reporter_id;
  const isAdmin = user?.role === 'admin';
  const isInAssignedCrew =
    issue.assigned_to_id === user?.id ||
    (issue.assigned_workers || []).some((w) => w.id === user?.id);
  const canWithdraw =
    isReporter &&
    issue.status === 'Reported' &&
    !issue.assigned_to_id &&
    (issue.assigned_workers || []).length === 0;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl max-w-3xl w-full shadow-2xl max-h-[92vh] overflow-y-auto p-6 sm:p-8 space-y-6">
        {/* Header */}
        <div className="flex justify-between items-start gap-4 border-b border-slate-100 pb-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="bg-slate-100 text-slate-700 px-2.5 py-1 rounded text-[10px] font-black uppercase tracking-wider">
                {issue.category}
              </span>
              <span className={`px-2.5 py-1 rounded text-[10px] font-black uppercase tracking-wider ${STATUS_BADGE[issue.status] || 'bg-slate-100 text-slate-700'}`}>
                {issue.status}
              </span>
            </div>
            <h2 className="text-2xl font-extrabold text-slate-900">{issue.title}</h2>
            {issue.landmark && <p className="text-xs text-slate-500 mt-1">📍 {issue.landmark}</p>}
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700 text-2xl font-bold leading-none">
            &times;
          </button>
        </div>

        {actionError && (
          <p className="text-sm text-red-600 bg-red-50 border border-red-100 rounded-lg p-3">{actionError}</p>
        )}

        <p className="text-sm text-slate-700 leading-relaxed">{issue.description}</p>

        {(issue.supervising_authority_name || (issue.assigned_workers && issue.assigned_workers.length > 0)) && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3 flex flex-wrap gap-3 text-xs">
            {issue.supervising_authority_name && (
              <div>
                <span className="font-bold text-slate-500 uppercase text-[10px] block">Supervising Authority</span>
                <span className="font-semibold text-slate-800">{issue.supervising_authority_name}</span>
              </div>
            )}
            {issue.assigned_workers && issue.assigned_workers.length > 0 && (
              <div>
                <span className="font-bold text-slate-500 uppercase text-[10px] block">Assigned Field Crew</span>
                <div className="flex flex-wrap gap-1.5 mt-0.5">
                  {issue.assigned_workers.map((w) => (
                    <span key={w.id} className="bg-blue-100 text-blue-800 px-2 py-0.5 rounded-full font-semibold">
                      {w.full_name}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Before & After Photos */}
        {(issue.image_url || issue.proof_image_url) && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {issue.image_url && (
              <div className="space-y-1.5">
                <p className="text-xs font-bold uppercase tracking-wider text-slate-400">Before (Reported)</p>
                <div className="rounded-xl overflow-hidden border border-slate-200 h-48 bg-slate-50">
                  <img src={issue.image_url} alt="Reported issue" className="w-full h-full object-cover" />
                </div>
              </div>
            )}
            {issue.proof_image_url && (
              <div className="space-y-1.5">
                <p className="text-xs font-bold uppercase tracking-wider text-green-600">After (Proof of Fix)</p>
                <div className="rounded-xl overflow-hidden border border-green-200 h-48 bg-slate-50">
                  <img src={issue.proof_image_url} alt="Proof of fix" className="w-full h-full object-cover" />
                </div>
              </div>
            )}
          </div>
        )}

        {/* Citizen Confirm / Reopen when Resolved */}
        {isReporter && issue.status === 'Resolved' && (
          <div className="bg-green-50 border border-green-200 rounded-xl p-4 space-y-3">
            <p className="text-sm font-bold text-green-900">This issue was marked Resolved. Was the problem fixed?</p>
            <div className="flex flex-col sm:flex-row gap-2">
              <button
                type="button"
                disabled={confirmFixMutation.isPending}
                onClick={() => confirmFixMutation.mutate()}
                className="bg-green-600 hover:bg-green-700 text-white text-xs font-bold px-4 py-2 rounded-lg"
              >
                Confirm Fix
              </button>
              <input
                type="text"
                value={reopenNote}
                onChange={(e) => setReopenNote(e.target.value)}
                placeholder="Optional reason to reopen..."
                className="flex-1 px-3 py-1.5 text-xs border border-green-200 rounded-lg bg-white"
              />
              <button
                type="button"
                disabled={reopenMutation.isPending}
                onClick={() => reopenMutation.mutate()}
                className="bg-orange-600 hover:bg-orange-700 text-white text-xs font-bold px-4 py-2 rounded-lg"
              >
                Reopen Issue
              </button>
            </div>
          </div>
        )}

        {/* Citizen Withdraw (before crew assignment) */}
        {canWithdraw && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2.5">
            <p className="text-xs font-bold text-slate-700">
              Reported by mistake? You can withdraw this issue before a crew is assigned.
            </p>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="text"
                value={withdrawNote}
                onChange={(e) => setWithdrawNote(e.target.value)}
                placeholder="Optional reason for withdrawing..."
                className="flex-1 px-3 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              />
              <button
                type="button"
                disabled={withdrawMutation.isPending}
                onClick={() => {
                  if (window.confirm('Withdraw this report? It will be hidden from the public feed.')) {
                    withdrawMutation.mutate();
                  }
                }}
                className="bg-slate-700 hover:bg-slate-900 text-white text-xs font-bold px-4 py-2 rounded-lg shrink-0"
              >
                {withdrawMutation.isPending ? 'Withdrawing...' : 'Withdraw Issue'}
              </button>
            </div>
          </div>
        )}

        {/* Admin Permanent Delete (spam / duplicate / privacy) */}
        {isAdmin && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-3 flex items-center justify-between gap-3">
            <p className="text-xs font-semibold text-red-800">
              Admin moderation: permanently remove spam, duplicate, or privacy-violating reports.
            </p>
            <button
              type="button"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (window.confirm(`Permanently delete issue #${issue.id}? This cannot be undone.`)) {
                  deleteMutation.mutate();
                }
              }}
              className="bg-red-600 hover:bg-red-700 text-white text-xs font-bold px-3.5 py-2 rounded-lg shrink-0"
            >
              {deleteMutation.isPending ? 'Deleting...' : 'Delete Permanently'}
            </button>
          </div>
        )}

        {/* Authority / Assigned Field Worker Status & Proof-of-Fix Form */}
        {issue.status !== 'Withdrawn' &&
          (user?.is_authority || (user?.role === 'field_worker' && isInAssignedCrew)) && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
            <h3 className="text-xs font-black uppercase tracking-wider text-slate-500">Authority Update</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <select
                value={nextStatus}
                onChange={(e) => setNextStatus(e.target.value)}
                className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              >
                <option value="Acknowledged">Acknowledged</option>
                <option value="In Progress">In Progress</option>
                <option value="Resolved">Resolved</option>
              </select>
              <input
                type="file"
                accept="image/*"
                onChange={(e) => setProofFile(e.target.files[0] || null)}
                className="text-xs text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border-0 file:font-semibold file:bg-blue-50 file:text-blue-700"
              />
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={statusNote}
                onChange={(e) => setStatusNote(e.target.value)}
                placeholder="Add status / resolution note..."
                className="flex-1 px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
              />
              <button
                type="button"
                disabled={statusMutation.isPending}
                onClick={() => statusMutation.mutate()}
                className="bg-slate-900 hover:bg-blue-600 text-white text-xs font-bold px-4 py-2 rounded-lg shrink-0"
              >
                {statusMutation.isPending ? 'Saving...' : 'Save Update'}
              </button>
            </div>
          </div>
        )}

        {/* Status Timeline */}
        <div className="space-y-3">
          <h3 className="text-xs font-black uppercase tracking-wider text-slate-400">Status Timeline</h3>
          <div className="space-y-3 border-l-2 border-slate-200 pl-4 ml-1">
            {timeline.map((ev) => (
              <div key={ev.id} className="relative">
                <span className="absolute -left-[21px] top-1.5 h-2.5 w-2.5 rounded-full bg-blue-600 border-2 border-white" />
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-bold text-slate-800">{ev.new_status}</span>
                  <span className="text-[11px] text-slate-400">
                    by {ev.actor_name} · {new Date(ev.created_at).toLocaleString()}
                  </span>
                </div>
                {ev.note && <p className="text-xs text-slate-600 mt-0.5">{ev.note}</p>}
              </div>
            ))}
          </div>
        </div>

        {/* Community Comments */}
        <div className="space-y-3 pt-2 border-t border-slate-100">
          <h3 className="text-xs font-black uppercase tracking-wider text-slate-400">
            Community Comments ({comments.length})
          </h3>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {comments.length === 0 ? (
              <p className="text-xs text-slate-400 italic">No comments yet.</p>
            ) : (
              comments.map((c) => (
                <div key={c.id} className="bg-slate-50 border border-slate-100 rounded-lg p-3">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-800">{c.author_name}</span>
                    {c.author_is_authority && (
                      <span className="bg-blue-100 text-blue-700 text-[9px] font-black uppercase px-1.5 py-0.5 rounded">
                        Authority
                      </span>
                    )}
                    <span className="text-[10px] text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                  </div>
                  <p className="text-xs text-slate-700 mt-1">{c.content}</p>
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (commentText.trim()) commentMutation.mutate(commentText.trim());
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder="Write a comment..."
              className="flex-1 px-3 py-2 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
            <button
              type="submit"
              disabled={commentMutation.isPending}
              className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold px-4 py-2 rounded-lg"
            >
              Post
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};

export default IssueDetailModal;
