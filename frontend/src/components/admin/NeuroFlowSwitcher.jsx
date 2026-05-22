import React, { useState, useEffect } from 'react';
import { api } from '../../lib/api';
import { Database, FileArrowUp, CheckCircle, Warning, MagnifyingGlass, Check, X } from '@phosphor-icons/react';

export default function NeuroFlowSwitcher() {
  const [activeTab, setActiveTab] = useState('upload'); // upload | resolution
  const [file, setFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [stats, setStats] = useState(null);
  
  const [queue, setQueue] = useState([]);
  const [loadingQueue, setLoadingQueue] = useState(false);

  useEffect(() => {
    if (activeTab === 'resolution') fetchQueue();
  }, [activeTab]);

  const fetchQueue = async () => {
    setLoadingQueue(true);
    try {
      const { data } = await api.get('/migration/resolution-queue');
      setQueue(data.queue || []);
    } finally {
      setLoadingQueue(false);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setIsUploading(true);
    const formData = new FormData();
    formData.append("file", file);

    try {
      const { data } = await api.post('/migration/upload-dump', formData);
      setStats(data.stats);
      setFile(null);
    } catch (e) {
      alert("Upload failed: " + e.message);
    } finally {
      setIsUploading(false);
    }
  };

  const handleApprove = async (queueId, proposedData) => {
    try {
      await api.post('/migration/resolve', {
        queue_id: queueId,
        approved_data: proposedData,
        approved_by: "AdminUser" // In prod, pull from AuthContext
      });
      // Remove from UI instantly
      setQueue(prev => prev.filter(q => q.id !== queueId));
    } catch (e) {
      alert("Approval failed");
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-6 space-y-8">
      <div>
        <h1 className="text-3xl font-serif">NeuroFlow Switcher</h1>
        <p className="text-gray-500 mt-1">Enterprise Data Migration & Entity Resolution Engine</p>
      </div>

      {/* Tabs */}
      <div className="flex gap-4 border-b">
        <button onClick={() => setActiveTab('upload')} className={`pb-3 font-medium ${activeTab === 'upload' ? 'border-b-2 border-blue-600 text-blue-600' : 'text-gray-500 hover:text-gray-900'}`}>
          1. Data Ingestion
        </button>
        <button onClick={() => setActiveTab('resolution')} className={`pb-3 font-medium flex items-center gap-2 ${activeTab === 'resolution' ? 'border-b-2 border-orange-500 text-orange-600' : 'text-gray-500 hover:text-gray-900'}`}>
          2. Resolution Desk
          {queue.length > 0 && <span className="bg-orange-100 text-orange-700 text-[10px] px-2 py-0.5 rounded-full">{queue.length}</span>}
        </button>
      </div>

      {/* TABS CONTENT */}
      {activeTab === 'upload' && (
        <div className="card-flat p-8 border-dashed border-2 text-center bg-gray-50">
          <Database size={48} className="mx-auto text-gray-400 mb-4" />
          <h3 className="text-lg font-medium">Upload Legacy Database Export</h3>
          <p className="text-sm text-gray-500 mb-6">Supported formats: CSV, SQL dumps. AI will automatically map fields to the NeuroFlow ontology.</p>
          
          <div className="max-w-md mx-auto flex items-center gap-4">
            <input 
              type="file" 
              accept=".csv"
              onChange={(e) => setFile(e.target.files[0])}
              className="flex-1 text-sm file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            />
            <button 
              onClick={handleUpload} 
              disabled={!file || isUploading}
              className="btn-primary flex items-center gap-2"
            >
              {isUploading ? <MagnifyingGlass className="animate-spin" /> : <FileArrowUp size={16} />}
              {isUploading ? "Processing ETL..." : "Run Migration"}
            </button>
          </div>

          {stats && (
            <div className="mt-8 grid grid-cols-2 gap-4 max-w-lg mx-auto">
              <div className="bg-green-50 text-green-800 p-4 rounded-xl text-left border border-green-200">
                <div className="flex items-center gap-2 font-bold mb-1"><CheckCircle size={18} /> Auto-Mapped</div>
                <div className="text-2xl">{stats.auto_mapped} records</div>
              </div>
              <div className="bg-orange-50 text-orange-800 p-4 rounded-xl text-left border border-orange-200">
                <div className="flex items-center gap-2 font-bold mb-1"><Warning size={18} /> Flagged</div>
                <div className="text-2xl">{stats.flagged_for_resolution} records</div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'resolution' && (
        <div className="space-y-4">
          <div className="bg-orange-50 p-4 rounded-xl flex items-start gap-3 border border-orange-200">
            <Warning size={20} className="text-orange-600 mt-0.5" />
            <p className="text-sm text-orange-800">
              <strong>Human-in-the-Loop Required:</strong> The AI engine could not confidently map these legacy records to the NeuroFlow ontology. Please review the proposed mapping against the raw legacy data to ensure clinical safety.
            </p>
          </div>

          {loadingQueue ? (
            <div className="text-center p-8 text-gray-500 animate-pulse">Loading resolution queue...</div>
          ) : queue.length === 0 ? (
            <div className="text-center p-12 bg-gray-50 rounded-xl border">
              <CheckCircle size={48} className="mx-auto text-green-500 mb-2" />
              <h3 className="font-medium text-gray-900">Queue Clear</h3>
              <p className="text-sm text-gray-500">All legacy data has been mapped and verified.</p>
            </div>
          ) : (
            <div className="space-y-4">
              {queue.map(item => (
                <div key={item.id} className="border rounded-xl bg-white overflow-hidden shadow-sm">
                  <div className="bg-gray-50 px-4 py-2 border-b flex justify-between items-center text-xs">
                    <span className="font-mono text-gray-500">Legacy ID: {item.legacy_raw.pat_id || 'UNKNOWN'}</span>
                    <span className="text-orange-600 font-medium">Reason: {item.flag_reason}</span>
                  </div>
                  
                  <div className="grid md:grid-cols-2 divide-x">
                    {/* Left: Raw Legacy Data */}
                    <div className="p-4">
                      <div className="text-[10px] uppercase font-bold text-gray-400 mb-3 tracking-wider">Raw Legacy Data</div>
                      <pre className="text-xs font-mono bg-gray-100 p-3 rounded-lg overflow-x-auto text-gray-700">
                        {JSON.stringify(item.legacy_raw, null, 2)}
                      </pre>
                    </div>

                    {/* Right: Proposed NeuroFlow Data */}
                    <div className="p-4">
                      <div className="text-[10px] uppercase font-bold text-blue-500 mb-3 tracking-wider">Proposed NeuroFlow Mapping</div>
                      <div className="space-y-2 text-sm">
                        <div className="flex justify-between border-b pb-1">
                          <span className="text-gray-500">Name</span>
                          <span className="font-medium">{item.proposed_mapping.name}</span>
                        </div>
                        <div className="flex justify-between border-b pb-1">
                          <span className="text-gray-500">Legacy Meds (Raw)</span>
                          <span className="text-red-500 font-medium text-right">{item.proposed_mapping.legacy_meds}</span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-gray-500">Mapped RxNorm</span>
                          <div className="text-right">
                            {item.proposed_mapping.proposed_meds.length > 0 ? (
                              item.proposed_mapping.proposed_meds.map((m, i) => (
                                <span key={i} className="bg-blue-50 text-blue-700 px-2 py-0.5 rounded text-xs ml-1 border border-blue-200">
                                  {m.drug}
                                </span>
                              ))
                            ) : (
                              <span className="text-gray-400 italic">No matches found</span>
                            )}
                          </div>
                        </div>
                      </div>

                      {/* Action Buttons */}
                      <div className="mt-6 flex gap-2 justify-end">
                        <button className="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1">
                          <X size={14} /> Edit Mapping
                        </button>
                        <button 
                          onClick={() => handleApprove(item.id, item.proposed_mapping)}
                          className="bg-green-600 hover:bg-green-700 text-white rounded-md text-xs font-medium py-1.5 px-3 flex items-center gap-1 transition-colors"
                        >
                          <Check size={14} weight="bold" /> Approve & Merge
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}