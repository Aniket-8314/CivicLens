import React, { Suspense, lazy, useContext, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AuthContext } from '../context/authContext';
import { LanguageContext } from '../context/languageContext';
import api from '../services/api';
import ReportModal from '../components/ReportModal';
import IssueDetailModal from '../components/IssueDetailModal';
import { clearOfflineDrafts, getOfflineDrafts } from '../utils/offlineDrafts';

const MapWidget = lazy(() => import('../components/MapWidget'));

const CATEGORIES = ['All', 'Road', 'Water', 'Electricity', 'Sanitation'];
const STATUSES = ['All', 'Reported', 'Acknowledged', 'In Progress', 'Resolved', 'Reopened', 'Withdrawn'];

const FilterBar = ({
  search,
  setSearch,
  category,
  setCategory,
  statusFilter,
  setStatusFilter,
  sort,
  setSort,
}) => (
  <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3">
    <div className="space-y-2.5">
      <input
        type="text"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search by title, description, or landmark..."
        className="w-full min-w-0 px-3.5 py-2 text-sm border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="w-full min-w-0 px-3 py-2 text-sm border border-slate-200 rounded-xl bg-white text-slate-700 font-medium"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s === 'All' ? 'All Statuses' : s}
            </option>
          ))}
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="w-full min-w-0 px-3 py-2 text-sm border border-slate-200 rounded-xl bg-white text-slate-700 font-medium"
        >
          <option value="priority">Highest Priority</option>
          <option value="upvotes">Top Upvoted</option>
          <option value="newest">Newest First</option>
        </select>
      </div>
    </div>

    <div className="flex flex-wrap gap-2">
      {CATEGORIES.map((cat) => (
        <button
          key={cat}
          type="button"
          onClick={() => setCategory(cat)}
          className={`px-3 py-1 rounded-full text-xs font-bold transition ${
            category === cat
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          {cat}
        </button>
      ))}
    </div>
  </div>
);

const CitizenView = ({
  issues,
  analytics,
  selectedPosition,
  setSelectedPosition,
  handleUpvote,
  setIsModalOpen,
  onSelectIssue,
  filterProps,
  hasMore,
  onLoadMore,
  isFetching,
  t,
}) => {
  const pending =
    (analytics?.by_status?.['Reported'] || 0) +
    (analytics?.by_status?.['Acknowledged'] || 0) +
    (analytics?.by_status?.['In Progress'] || 0) +
    (analytics?.by_status?.['Reopened'] || 0);
  const resolved = analytics?.by_status?.['Resolved'] || 0;

  return (
    <div className="flex-1 overflow-y-auto bg-[#F8FAFC] custom-scrollbar">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* LEFT COLUMN */}
        <div className="lg:col-span-3 space-y-6">
          <div className="sticky top-8 space-y-6">
            <button
              onClick={() => setIsModalOpen(true)}
              className="w-full bg-slate-900 hover:bg-blue-600 text-white font-bold py-3.5 px-4 rounded-xl shadow-md hover:shadow-xl transition-all hover:-translate-y-1 flex items-center justify-center gap-2"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
              </svg>
              {t('reportNewIssue')}
            </button>

            {analytics && (
              <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 space-y-4">
                <h3 className="text-xs font-black text-slate-400 uppercase tracking-widest">{t('neighborhoodStats')}</h3>
                <div className="flex items-center justify-between p-3 bg-slate-50 rounded-lg border border-slate-100">
                  <span className="text-sm font-semibold text-slate-600">{t('totalReports')}</span>
                  <span className="text-lg font-black text-slate-800">{analytics.total}</span>
                </div>
                <div className="flex items-center justify-between p-3 bg-yellow-50 rounded-lg border border-yellow-100">
                  <span className="text-sm font-semibold text-yellow-700">{t('actionRequired')}</span>
                  <span className="text-lg font-black text-yellow-600">{pending}</span>
                </div>
                <div className="flex items-center justify-between p-3 bg-green-50 rounded-lg border border-green-100">
                  <span className="text-sm font-semibold text-green-700">{t('resolved')}</span>
                  <span className="text-lg font-black text-green-600">{resolved}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* CENTER COLUMN */}
        <div className="lg:col-span-5 space-y-5">
          <div className="flex items-center justify-between pb-2 border-b-2 border-slate-100">
            <h2 className="text-2xl font-extrabold text-slate-800 tracking-tight">{t('communityFeed')}</h2>
            <span className="bg-white text-slate-500 text-xs font-bold px-3 py-1 rounded-full border border-slate-200 shadow-sm">
              {issues.length} {isFetching ? 'Loading...' : 'Updates'}
            </span>
          </div>

          <FilterBar {...filterProps} />

          <div className="space-y-5 pb-10">
            {issues.length === 0 ? (
              <div className="text-center py-16 bg-white rounded-3xl border border-dashed border-slate-300">
                <span className="text-4xl block mb-3">🌿</span>
                <p className="text-slate-500 font-bold">No matching issues</p>
                <p className="text-slate-400 text-sm mt-1">Try adjusting your filters or report a new issue.</p>
              </div>
            ) : (
              issues.map((issue) => (
                <div
                  key={issue.id}
                  onClick={() => setSelectedPosition([issue.latitude, issue.longitude])}
                  className="bg-white rounded-2xl p-5 shadow-sm border border-slate-200 hover:border-blue-300 hover:shadow-md transition-all cursor-pointer group"
                >
                  <div className="flex justify-between items-start mb-3">
                    <span className="bg-slate-100 text-slate-700 px-2.5 py-1 rounded text-[10px] font-black uppercase tracking-wider">
                      {issue.category}
                    </span>
                    <span
                      className={`px-2.5 py-1 text-[10px] font-black uppercase tracking-wider rounded ${
                        issue.status === 'Resolved'
                          ? 'bg-green-100 text-green-700'
                          : issue.status === 'In Progress'
                            ? 'bg-blue-100 text-blue-700'
                            : issue.status === 'Withdrawn'
                              ? 'bg-slate-200 text-slate-600'
                              : 'bg-yellow-100 text-yellow-700'
                      }`}
                    >
                      {issue.status}
                    </span>
                  </div>

                  <h3 className="font-bold text-slate-900 text-lg group-hover:text-blue-600 transition-colors">
                    {issue.title}
                  </h3>
                  <p className="text-sm text-slate-600 mt-2 leading-relaxed">{issue.description}</p>

                  {issue.image_url && (
                    <div className="mt-4 rounded-xl overflow-hidden h-48 w-full bg-slate-100 border border-slate-200">
                      <img
                        src={issue.image_url}
                        alt="Evidence"
                        className="object-cover h-full w-full hover:scale-105 transition-transform duration-500"
                      />
                    </div>
                  )}

                  <div className="mt-5 flex justify-between items-center pt-4 border-t border-slate-100 gap-2">
                    <div className="flex items-center gap-3 min-w-0">
                      <p className="text-xs font-medium text-slate-500 flex items-center group-hover:text-blue-500 transition-colors truncate">
                        <span className="mr-1.5">📍</span>
                        {issue.landmark ? issue.landmark : 'View location'}
                      </p>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectIssue(issue);
                        }}
                        className="text-xs font-bold text-blue-600 hover:underline shrink-0"
                      >
                        Timeline & Comments
                      </button>
                    </div>

                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleUpvote(issue.id);
                      }}
                      className={`flex items-center gap-1.5 text-xs font-bold border px-3 py-1.5 rounded-lg transition-all shrink-0 ${
                        issue.has_upvoted
                          ? 'text-blue-700 bg-blue-50 border-blue-300'
                          : 'text-slate-500 hover:text-blue-600 bg-slate-50 hover:bg-blue-50 border-slate-200'
                      }`}
                    >
                      <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                        <path
                          fillRule="evenodd"
                          d="M14.707 12.707a1 1 0 01-1.414 0L10 9.414l-3.293 3.293a1 1 0 01-1.414-1.414l4-4a1 1 0 011.414 0l4 4a1 1 0 010 1.414z"
                          clipRule="evenodd"
                        />
                      </svg>
                      {issue.upvote_count}
                    </button>
                  </div>
                </div>
              ))
            )}

            {hasMore && (
              <button
                type="button"
                onClick={onLoadMore}
                className="w-full py-2.5 text-sm font-bold text-slate-700 bg-white border border-slate-200 rounded-xl hover:bg-slate-50 transition"
              >
                Load More Reports
              </button>
            )}
          </div>
        </div>

        {/* RIGHT COLUMN */}
        <div className="lg:col-span-4">
          <div className="sticky top-8 bg-white rounded-2xl shadow-sm border border-slate-200 p-4 h-[520px] flex flex-col">
            <h3 className="text-xs font-black text-slate-400 uppercase tracking-widest mb-3 px-1">Location Radar</h3>
            <div className="flex-1 rounded-xl overflow-hidden bg-slate-100 border border-slate-200 relative">
              <Suspense fallback={<div className="h-full w-full flex items-center justify-center text-xs text-slate-400">Loading map...</div>}>
                <MapWidget issues={issues} selectedPosition={selectedPosition} />
              </Suspense>
            </div>
            <p className="text-[10px] text-center text-slate-400 mt-3 font-medium">
              Markers are clustered by area. Click any feed item to zoom to its location.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

const AuthorityView = ({
  issues,
  analytics,
  fieldWorkers,
  handleStatusChange,
  handleAssign,
  handleExportCsv,
  selectedPosition,
  setSelectedPosition,
  onSelectIssue,
  filterProps,
  hasMore,
  onLoadMore,
}) => (
  <div className="flex-1 overflow-y-auto bg-[#F8FAFC] p-4 lg:p-8">
    <div className="max-w-[1600px] mx-auto space-y-6">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-end mb-2 gap-3">
        <div>
          <h2 className="text-3xl font-black text-slate-800 tracking-tight">Authority Workspace</h2>
          <p className="text-slate-500 font-medium mt-1">Manage, assign, and resolve civic reports within SLA.</p>
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          className="bg-slate-900 hover:bg-blue-600 text-white text-xs font-bold px-4 py-2.5 rounded-xl shadow-sm transition"
        >
          Export CSV Report
        </button>
      </div>

      {analytics && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex items-center justify-between">
            <div>
              <p className="text-xs font-black text-slate-400 uppercase tracking-widest">Total Reports</p>
              <p className="text-4xl font-black text-slate-800 mt-2">{analytics.total}</p>
            </div>
            <div className="h-14 w-14 bg-slate-50 rounded-xl border border-slate-100 flex items-center justify-center text-2xl">📊</div>
          </div>
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex items-center justify-between">
            <div>
              <p className="text-xs font-black text-yellow-500 uppercase tracking-widest">Requires Action</p>
              <p className="text-4xl font-black text-slate-800 mt-2">
                {(analytics.by_status?.['Reported'] || 0) +
                  (analytics.by_status?.['Acknowledged'] || 0) +
                  (analytics.by_status?.['In Progress'] || 0) +
                  (analytics.by_status?.['Reopened'] || 0)}
              </p>
            </div>
            <div className="h-14 w-14 bg-yellow-50 rounded-xl border border-yellow-100 flex items-center justify-center text-2xl">⚠️</div>
          </div>
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200 flex items-center justify-between">
            <div>
              <p className="text-xs font-black text-green-500 uppercase tracking-widest">Resolved</p>
              <p className="text-4xl font-black text-slate-800 mt-2">{analytics.by_status?.['Resolved'] || 0}</p>
            </div>
            <div className="h-14 w-14 bg-green-50 rounded-xl border border-green-100 flex items-center justify-center text-2xl">✅</div>
          </div>
        </div>
      )}

      <FilterBar {...filterProps} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div className="lg:col-span-4">
          <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-4 h-[600px] flex flex-col sticky top-8">
            <h3 className="text-sm font-bold text-slate-800 mb-3 px-1">Live Locator</h3>
            <div className="flex-1 rounded-xl overflow-hidden bg-slate-100 border border-slate-200">
              <Suspense fallback={<div className="h-full w-full flex items-center justify-center text-xs text-slate-400">Loading map...</div>}>
                <MapWidget issues={issues} selectedPosition={selectedPosition} />
              </Suspense>
            </div>
          </div>
        </div>

        <div className="lg:col-span-8">
          <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden flex flex-col h-[600px]">
            <div className="p-5 border-b border-slate-200 bg-white/80 backdrop-blur-sm z-10 flex items-center justify-between">
              <h3 className="text-lg font-bold text-slate-800">Triage Queue</h3>
              {hasMore && (
                <button
                  type="button"
                  onClick={onLoadMore}
                  className="text-xs font-bold text-blue-600 hover:underline"
                >
                  Load More
                </button>
              )}
            </div>
            <div className="overflow-y-auto flex-1 custom-scrollbar">
              <table className="w-full text-left border-collapse table-fixed">
                <thead className="sticky top-0 bg-slate-50 z-10 shadow-sm border-b border-slate-200">
                  <tr className="text-slate-400 text-[10px] font-black uppercase tracking-widest">
                    <th className="p-4 w-1/4">Issue Details</th>
                    <th className="p-4 text-center w-20">Evidence</th>
                    <th className="p-4 w-32">Category / SLA</th>
                    <th className="p-4 w-36">Assignee</th>
                    <th className="p-4 w-28">Status</th>
                    <th className="p-4 text-right w-48">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {issues.length === 0 ? (
                    <tr>
                      <td colSpan="6" className="p-12 text-center text-slate-500 font-medium">
                        Queue is empty.
                      </td>
                    </tr>
                  ) : (
                    issues.map((issue) => (
                      <tr
                        key={issue.id}
                        onClick={() => setSelectedPosition([issue.latitude, issue.longitude])}
                        className="hover:bg-slate-50 cursor-pointer transition-colors group"
                      >
                        <td className="p-4">
                          <p className="font-bold text-slate-800 truncate group-hover:text-blue-600 transition-colors">
                            {issue.title}
                          </p>
                          <p className="text-xs text-slate-500 line-clamp-2 mt-1">{issue.description}</p>
                          {issue.landmark && (
                            <p className="text-[11px] text-slate-400 mt-1 truncate">📍 {issue.landmark}</p>
                          )}
                        </td>

                        <td className="p-4 text-center" onClick={(e) => e.stopPropagation()}>
                          {issue.image_url ? (
                            <a
                              href={issue.image_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-block hover:opacity-80 transition-opacity"
                            >
                              <img
                                src={issue.image_url}
                                alt="Evidence"
                                className="h-10 w-10 object-cover rounded-lg border border-slate-200 shadow-sm mx-auto"
                              />
                            </a>
                          ) : (
                            <span className="text-xs text-slate-400 italic">None</span>
                          )}
                        </td>

                        <td className="p-4">
                          <span className="bg-slate-100 text-slate-600 px-2 py-1 rounded text-[10px] font-bold block truncate">
                            {issue.category}
                          </span>
                          <span className="text-[10px] font-bold text-indigo-600 mt-1 block">
                            Priority {Math.round(issue.priority_score || 0)} · Sev {issue.severity || 3}/5
                          </span>
                          {issue.is_overdue && (
                            <span className="inline-block mt-1 bg-red-100 text-red-700 text-[9px] font-black uppercase px-1.5 py-0.5 rounded">
                              SLA Overdue
                            </span>
                          )}
                        </td>

                        <td className="p-4" onClick={(e) => e.stopPropagation()}>
                          <div className="space-y-1.5">
                            {issue.supervising_authority_name && (
                              <p className="text-[10px] font-bold text-slate-500 truncate">
                                Lead: {issue.supervising_authority_name}
                              </p>
                            )}
                            <div className="flex flex-wrap gap-1">
                              {(issue.assigned_workers || []).map((w) => (
                                <button
                                  key={w.id}
                                  type="button"
                                  title="Click to remove from crew"
                                  onClick={() => {
                                    const nextIds = (issue.assigned_workers || [])
                                      .filter((item) => item.id !== w.id)
                                      .map((item) => item.id);
                                    handleAssign(issue.id, nextIds);
                                  }}
                                  className="bg-blue-50 hover:bg-red-50 text-blue-700 hover:text-red-700 border border-blue-200 px-2 py-0.5 rounded-full text-[10px] font-bold transition"
                                >
                                  {w.full_name} &times;
                                </button>
                              ))}
                            </div>
                            <select
                              value=""
                              onChange={(e) => {
                                const selectedId = Number(e.target.value);
                                if (!selectedId) return;
                                const currentIds = (issue.assigned_workers || []).map((w) => w.id);
                                if (!currentIds.includes(selectedId)) {
                                  handleAssign(issue.id, [...currentIds, selectedId]);
                                }
                              }}
                              className="w-full px-2 py-1 text-[11px] border border-slate-200 rounded-lg bg-white text-slate-700"
                            >
                              <option value="">+ Add crew member</option>
                              {fieldWorkers
                                .filter((fw) => fw.role === 'field_worker' || !fw.is_authority)
                                .map((fw) => (
                                  <option key={fw.id} value={fw.id}>
                                    {fw.full_name}
                                  </option>
                                ))}
                            </select>
                          </div>
                        </td>

                        <td className="p-4">
                          <span
                            className={`px-2 py-1 text-[10px] font-black uppercase tracking-wider rounded inline-block ${
                              issue.status === 'Resolved'
                                ? 'bg-green-100 text-green-700'
                                : issue.status === 'In Progress'
                                  ? 'bg-blue-100 text-blue-700'
                                  : issue.status === 'Withdrawn'
                                    ? 'bg-slate-200 text-slate-600'
                                    : 'bg-yellow-100 text-yellow-700'
                            }`}
                          >
                            {issue.status}
                          </span>
                        </td>

                        <td className="p-4" onClick={(e) => e.stopPropagation()}>
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => onSelectIssue(issue)}
                              className="bg-slate-100 hover:bg-slate-200 text-slate-700 px-2.5 py-1.5 rounded-lg text-xs font-bold transition-all whitespace-nowrap"
                            >
                              Details
                            </button>
                            {issue.status === 'Reported' && (
                              <button
                                onClick={() => handleStatusChange(issue.id, 'In Progress')}
                                className="bg-yellow-50 hover:bg-yellow-100 text-yellow-700 border border-yellow-200 px-3 py-1.5 rounded-lg text-xs font-bold transition-all hover:shadow-sm whitespace-nowrap"
                              >
                                Start Work
                              </button>
                            )}
                            {issue.status !== 'Resolved' && issue.status !== 'Withdrawn' && (
                              <button
                                onClick={() => handleStatusChange(issue.id, 'Resolved')}
                                className="bg-green-50 hover:bg-green-100 text-green-700 border border-green-200 px-3 py-1.5 rounded-lg text-xs font-bold transition-all hover:shadow-sm whitespace-nowrap"
                              >
                                Resolve
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
);

const Dashboard = () => {
  const { user, logout } = useContext(AuthContext);
  const { lang, toggleLanguage, t } = useContext(LanguageContext);
  const queryClient = useQueryClient();

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedPosition, setSelectedPosition] = useState(null);
  const [activeIssue, setActiveIssue] = useState(null);
  const [offlineCount, setOfflineCount] = useState(() => getOfflineDrafts().length);

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sort, setSort] = useState(() => (user?.is_authority ? 'priority' : 'upvotes'));
  const [assignedToMe, setAssignedToMe] = useState(false);
  const [limit, setLimit] = useState(25);

  const { data: issues = [], isFetching } = useQuery({
    queryKey: ['issues', { search, category, statusFilter, sort, assignedToMe, limit }],
    queryFn: async () => {
      const params = { limit, sort };
      if (category !== 'All') params.category = category;
      if (statusFilter !== 'All') params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      if (assignedToMe) params.assigned_to_me = true;
      const response = await api.get('/issues/fetch', { params });
      return response.data;
    },
  });

  const { data: fieldWorkers = [] } = useQuery({
    queryKey: ['field-workers'],
    enabled: Boolean(user?.is_authority),
    queryFn: async () => {
      const res = await api.get('/users/field-workers');
      return res.data;
    },
  });

  const { data: analytics = null } = useQuery({
    queryKey: ['analytics'],
    queryFn: async () => {
      const response = await api.get('/analytics/summary');
      return response.data;
    },
  });

  const upvoteMutation = useMutation({
    mutationFn: (issueId) => api.post(`/issues/${issueId}/upvote`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['issues'] });
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ issueId, newStatus }) => api.patch(`/issues/${issueId}/status`, { status: newStatus }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['issues'] });
      queryClient.invalidateQueries({ queryKey: ['analytics'] });
    },
    onError: (error) => {
      alert(error.response?.data?.detail || 'Failed to update status.');
    },
  });

  const assignMutation = useMutation({
    mutationFn: ({ issueId, workerIds }) =>
      api.patch(`/issues/${issueId}/assign`, { assigned_worker_ids: workerIds }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['issues'] });
    },
    onError: (error) => {
      alert(error.response?.data?.detail || 'Failed to assign issue.');
    },
  });

  const handleExportCsv = async () => {
    try {
      const res = await api.get('/issues/export/csv', { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'civiclens-issues.csv');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      alert('Failed to export CSV.');
    }
  };

  const refreshDashboard = () => {
    setOfflineCount(getOfflineDrafts().length);
    queryClient.invalidateQueries({ queryKey: ['issues'] });
    queryClient.invalidateQueries({ queryKey: ['analytics'] });
  };

  const handleSyncOfflineDrafts = async () => {
    const drafts = getOfflineDrafts();
    if (!drafts.length) return;
    try {
      for (const draft of drafts) {
        const { savedAt: _savedAt, ...payload } = draft;
        await api.post('/issues/create', payload);
      }
      clearOfflineDrafts();
      refreshDashboard();
    } catch {
      alert('Still offline or unable to sync drafts right now.');
    }
  };

  const filterProps = {
    search,
    setSearch,
    category,
    setCategory,
    statusFilter,
    setStatusFilter,
    sort,
    setSort,
  };

  const hasMore = issues.length >= limit && limit < 100;

  return (
    <div className="h-screen w-screen flex flex-col bg-[#F8FAFC] overflow-hidden font-sans">
      <header className="bg-slate-900 text-white px-6 py-4 flex justify-between items-center z-20 shadow-md">
        <div className="flex items-center gap-4">
          <h1 className="text-2xl font-black tracking-tight text-white">{t('appName')}</h1>
          {user?.is_authority && (
            <span className="bg-blue-600 text-white text-[10px] uppercase font-black px-2.5 py-1 rounded-md tracking-widest whitespace-nowrap">
              Authority
            </span>
          )}
          {user?.role === 'field_worker' && (
            <button
              type="button"
              onClick={() => setAssignedToMe((prev) => !prev)}
              className={`text-[11px] font-bold px-3 py-1 rounded-md transition ${
                assignedToMe ? 'bg-amber-500 text-slate-900' : 'bg-slate-800 text-slate-200 hover:bg-slate-700'
              }`}
            >
              {assignedToMe ? 'Showing My Tasks' : 'My Assigned Tasks'}
            </button>
          )}
          {offlineCount > 0 && (
            <button
              type="button"
              onClick={handleSyncOfflineDrafts}
              className="bg-amber-500 hover:bg-amber-400 text-slate-900 text-xs font-bold px-3 py-1 rounded-md transition"
            >
              {t('syncDrafts')} ({offlineCount})
            </button>
          )}
        </div>

        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={toggleLanguage}
            className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-2.5 py-1.5 rounded-lg text-xs font-bold transition"
          >
            {lang === 'en' ? 'हिं / EN' : 'EN / हिं'}
          </button>

          <Link
            to="/analytics"
            className="flex items-center gap-2 text-slate-300 hover:text-white text-sm font-bold transition-colors whitespace-nowrap"
          >
            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"
              />
            </svg>
            {t('dataPortal')}
          </Link>

          <div className="h-5 w-px bg-slate-700 hidden sm:block" />

          {user ? (
            <>
              <span className="font-bold hidden sm:block text-slate-300 text-sm whitespace-nowrap">
                {user?.full_name}
              </span>
              <button
                onClick={logout}
                className="bg-slate-800 hover:bg-red-500 text-slate-200 hover:text-white px-4 py-2 rounded-lg text-xs font-bold transition-all whitespace-nowrap"
              >
                {t('signOut')}
              </button>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                to="/login"
                className="bg-blue-600 hover:bg-blue-700 text-white px-3 py-1.5 rounded-lg text-xs font-bold transition"
              >
                {t('signIn')}
              </Link>
              <Link
                to="/register"
                className="bg-slate-800 hover:bg-slate-700 text-slate-200 px-3 py-1.5 rounded-lg text-xs font-bold transition"
              >
                {t('register')}
              </Link>
            </div>
          )}
        </div>
      </header>

      {user?.is_authority ? (
        <AuthorityView
          issues={issues}
          analytics={analytics}
          fieldWorkers={fieldWorkers}
          handleStatusChange={(issueId, newStatus) => statusMutation.mutate({ issueId, newStatus })}
          handleAssign={(issueId, workerIds) => assignMutation.mutate({ issueId, workerIds })}
          handleExportCsv={handleExportCsv}
          selectedPosition={selectedPosition}
          setSelectedPosition={setSelectedPosition}
          onSelectIssue={setActiveIssue}
          filterProps={filterProps}
          hasMore={hasMore}
          onLoadMore={() => setLimit((prev) => Math.min(100, prev + 25))}
        />
      ) : (
        <CitizenView
          issues={issues}
          analytics={analytics}
          selectedPosition={selectedPosition}
          setSelectedPosition={setSelectedPosition}
          handleUpvote={(issueId) => upvoteMutation.mutate(issueId)}
          setIsModalOpen={setIsModalOpen}
          onSelectIssue={setActiveIssue}
          filterProps={filterProps}
          hasMore={hasMore}
          onLoadMore={() => setLimit((prev) => Math.min(100, prev + 25))}
          isFetching={isFetching}
          t={t}
        />
      )}

      <ReportModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        onIssueReported={refreshDashboard}
      />

      <IssueDetailModal
        issue={activeIssue}
        user={user}
        onClose={() => setActiveIssue(null)}
        onUpdated={(updated) => {
          setActiveIssue(updated);
          refreshDashboard();
        }}
        onDeleted={() => {
          setActiveIssue(null);
          refreshDashboard();
        }}
      />
    </div>
  );
};

export default Dashboard;
