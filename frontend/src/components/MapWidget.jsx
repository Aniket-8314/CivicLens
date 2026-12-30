import React, { useEffect } from 'react';
import { MapContainer, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import 'leaflet.markercluster/dist/MarkerCluster.Default.css';
import L from 'leaflet';
import { MarkerClusterGroup } from 'leaflet.markercluster';

const STATUS_COLORS = {
  Resolved: '#16a34a',
  'In Progress': '#2563eb',
  Acknowledged: '#4f46e5',
  Reopened: '#ea580c',
  Reported: '#e11d48',
  Withdrawn: '#64748b',
};

const createStatusIcon = (status) => {
  const color = STATUS_COLORS[status] || '#e11d48';
  return L.divIcon({
    className: 'civiclens-marker',
    html: `<span style="display:block;width:18px;height:18px;border-radius:9999px;background:${color};border:3px solid #ffffff;box-shadow:0 2px 6px rgba(0,0,0,0.35);"></span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
    popupAnchor: [0, -10],
  });
};

const escapeHtml = (value) =>
  String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

const FlyToLocation = ({ position }) => {
  const map = useMap();

  useEffect(() => {
    if (position) {
      map.flyTo(position, 16, { animate: true, duration: 1.5 });
    }
  }, [position, map]);

  return null;
};

const ClusteredMarkers = ({ issues }) => {
  const map = useMap();

  useEffect(() => {
    const clusterGroup = new MarkerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 45,
    });

    issues.forEach((issue) => {
      const marker = L.marker([issue.latitude, issue.longitude], {
        icon: createStatusIcon(issue.status),
      });

      const landmarkLine = issue.landmark
        ? `<div style="font-size:11px;color:#64748b;margin-top:2px;">📍 ${escapeHtml(issue.landmark)}</div>`
        : '';

      marker.bindPopup(
        `<div style="min-width:160px;">
          <div style="font-weight:700;color:#1e293b;font-size:13px;">${escapeHtml(issue.title)}</div>
          <div style="font-size:11px;color:#475569;margin-top:2px;">${escapeHtml(issue.category)} · <b>${escapeHtml(issue.status)}</b></div>
          ${landmarkLine}
          <div style="font-size:11px;color:#2563eb;font-weight:600;margin-top:4px;">▲ ${issue.upvote_count} upvotes</div>
        </div>`,
      );

      clusterGroup.addLayer(marker);
    });

    map.addLayer(clusterGroup);
    return () => {
      map.removeLayer(clusterGroup);
    };
  }, [issues, map]);

  return null;
};

const HeatmapLayer = ({ points = [] }) => {
  const map = useMap();

  useEffect(() => {
    const group = L.layerGroup();
    points.forEach(([lat, lng, intensity = 0.6]) => {
      const radius = 180 + intensity * 260;
      const color = intensity >= 0.8 ? '#dc2626' : intensity >= 0.6 ? '#f97316' : '#eab308';
      L.circle([lat, lng], {
        radius,
        color: 'transparent',
        fillColor: color,
        fillOpacity: 0.35,
      }).addTo(group);
    });
    map.addLayer(group);
    return () => {
      map.removeLayer(group);
    };
  }, [points, map]);

  return null;
};

const MapWidget = ({ issues = [], selectedPosition, showHeatmap = false, heatmapPoints = [] }) => {
  const centerPosition = [25.5358, 84.8511];

  return (
    <MapContainer center={centerPosition} zoom={13} className="h-full w-full z-0">
      <TileLayer
        attribution="&copy; OpenStreetMap contributors"
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FlyToLocation position={selectedPosition} />
      {showHeatmap ? <HeatmapLayer points={heatmapPoints} /> : <ClusteredMarkers issues={issues} />}
    </MapContainer>
  );
};

export default MapWidget;
