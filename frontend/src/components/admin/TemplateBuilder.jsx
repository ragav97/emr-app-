import React, { useState, useEffect } from 'react';
import { Plus, Trash, Eye, Save, ArrowLeft, Copy, PencilSimple } from '@phosphor-icons/react';
import { api } from '../../lib/api';

/**
 * TemplateBuilder — Admin component for creating and managing dynamic form templates.
 * 
 * Features:
 *  - Create new templates from scratch
 *  - Edit existing templates
 *  - Add/remove/reorder fields
 *  - Live preview of form
 *  - Copy existing templates
 */
export default function TemplateBuilder() {
  const [mode, setMode] = useState('list'); // list | create | edit | preview
  const [templates, setTemplates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  // Form state
  const [currentTemplate, setCurrentTemplate] = useState(null);
  const [editingFieldIdx, setEditingFieldIdx] = useState(null);
  const [previewMode, setPreviewMode] = useState(false);

  useEffect(() => {
    loadTemplates();
  }, []);

  const loadTemplates = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get('/dynamic/templates?limit=1000');
      setTemplates(res.data || []);
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to load templates');
    } finally {
      setLoading(false);
    }
  };

  const resetForm = () => {
    setCurrentTemplate({
      name: '',
      kind: 'clinical_note',
      specialty_tags: [],
      fields: [],
    });
    setEditingFieldIdx(null);
  };

  const handleCreateNew = () => {
    resetForm();
    setMode('create');
  };

  const handleEdit = (template) => {
    setCurrentTemplate(JSON.parse(JSON.stringify(template)));
    setMode('edit');
  };

  const handleCopy = (template) => {
    const copied = JSON.parse(JSON.stringify(template));
    copied.name = `${copied.name} (Copy)`;
    delete copied.id;
    delete copied.created_by;
    delete copied.created_by_name;
    delete copied.created_at;
    setCurrentTemplate(copied);
    setMode('create');
  };

  const handleAddField = () => {
    if (!currentTemplate) return;
    currentTemplate.fields.push({
      field_id: `field_${Date.now()}`,
      label: '',
      type: 'text',
      required: false,
    });
    setCurrentTemplate({ ...currentTemplate });
  };

  const handleUpdateField = (idx, updates) => {
    currentTemplate.fields[idx] = {
      ...currentTemplate.fields[idx],
      ...updates,
    };
    setCurrentTemplate({ ...currentTemplate });
  };

  const handleRemoveField = (idx) => {
    currentTemplate.fields.splice(idx, 1);
    setCurrentTemplate({ ...currentTemplate });
  };

  const handleSave = async () => {
    if (!currentTemplate.name.trim()) {
      setError('Template name is required');
      return;
    }

    if (currentTemplate.fields.length === 0) {
      setError('Add at least one field to the template');
      return;
    }

    // Validate all fields have labels
    if (currentTemplate.fields.some(f => !f.label.trim())) {
      setError('All fields must have a label');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      if (currentTemplate.id) {
        // Update existing
        const { id, ...updatePayload } = currentTemplate;
        await api.put(`/dynamic/templates/${id}`, updatePayload);
        setSuccess('Template updated successfully');
      } else {
        // Create new
        const res = await api.post('/dynamic/templates', currentTemplate);
        setSuccess('Template created successfully');
      }

      setMode('list');
      loadTemplates();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to save template');
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (templateId) => {
    if (!window.confirm('Delete this template? This action cannot be undone.')) {
      return;
    }

    setLoading(true);
    try {
      await api.delete(`/dynamic/templates/${templateId}`);
      setSuccess('Template deleted successfully');
      loadTemplates();
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to delete template');
    } finally {
      setLoading(false);
    }
  };

  // ═══════════════════════════════════════════════════════════════════════════
  // LIST VIEW
  // ═══════════════════════════════════════════════════════════════════════════
  if (mode === 'list') {
    return (
      <div className="max-w-6xl mx-auto p-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-3xl font-bold text-gray-900">Template Manager</h1>
          <button
            onClick={handleCreateNew}
            className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 font-medium transition-colors"
          >
            <Plus size={20} />
            New Template
          </button>
        </div>

        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {error}
          </div>
        )}

        {success && (
          <div className="p-4 bg-green-50 border border-green-200 rounded-lg text-green-700">
            {success}
          </div>
        )}

        {loading ? (
          <div className="text-center py-12">Loading templates...</div>
        ) : templates.length === 0 ? (
          <div className="text-center py-12 text-gray-500">
            <p>No templates yet. Create one to get started.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {templates.map(tpl => (
              <div key={tpl.id} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow">
                <div className="space-y-3">
                  <div>
                    <h3 className="font-semibold text-lg text-gray-900">{tpl.name}</h3>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="inline-block px-2 py-1 bg-gray-100 text-gray-700 text-xs rounded font-medium">
                        {tpl.kind === 'clinical_note' ? 'Note' : 'Metric'}
                      </span>
                      <span className="text-xs text-gray-500">{tpl.fields?.length || 0} fields</span>
                    </div>
                  </div>

                  {tpl.specialty_tags?.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {tpl.specialty_tags.map(tag => (
                        <span key={tag} className="inline-block px-2 py-1 bg-blue-100 text-blue-700 text-xs rounded">
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}

                  <div className="flex gap-2 pt-2">
                    <button
                      onClick={() => handleEdit(tpl)}
                      className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-blue-50 text-blue-600 rounded hover:bg-blue-100 font-medium text-sm transition-colors"
                    >
                      <PencilSimple size={16} />
                      Edit
                    </button>
                    <button
                      onClick={() => handleCopy(tpl)}
                      className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-gray-50 text-gray-600 rounded hover:bg-gray-100 font-medium text-sm transition-colors"
                    >
                      <Copy size={16} />
                      Copy
                    </button>
                    <button
                      onClick={() => handleDelete(tpl.id)}
                      className="flex items-center justify-center gap-2 px-3 py-2 bg-red-50 text-red-600 rounded hover:bg-red-100 font-medium text-sm transition-colors"
                    >
                      <Trash size={16} />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  // ═══════════════════════════════════════════════════════════════════════════
  // CREATE/EDIT VIEW
  // ═══════════════════════════════════════════════════════════════════════════
  if (mode === 'create' || mode === 'edit') {
    return (
      <div className="max-w-6xl mx-auto p-6 space-y-6">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setMode('list')}
            className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <ArrowLeft size={24} />
          </button>
          <h1 className="text-3xl font-bold text-gray-900">
            {mode === 'create' ? 'New Template' : `Edit: ${currentTemplate?.name}`}
          </h1>
        </div>

        {error && (
          <div className="p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Form Builder */}
          <div className="lg:col-span-2 space-y-6">
            {/* Basic Info */}
            <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-4">
              <h2 className="text-lg font-semibold text-gray-900">Basic Information</h2>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Template Name *
                </label>
                <input
                  type="text"
                  value={currentTemplate?.name || ''}
                  onChange={(e) => setCurrentTemplate({ ...currentTemplate, name: e.target.value })}
                  placeholder="e.g., Neurosurgery Post-Op Note"
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Kind *
                </label>
                <select
                  value={currentTemplate?.kind || 'clinical_note'}
                  onChange={(e) => setCurrentTemplate({ ...currentTemplate, kind: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="clinical_note">Clinical Note</option>
                  <option value="vitals_metric">Vitals Metric</option>
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Specialty Tags (comma-separated)
                </label>
                <input
                  type="text"
                  value={currentTemplate?.specialty_tags?.join(', ') || ''}
                  onChange={(e) => {
                    const tags = e.target.value.split(',').map(t => t.trim()).filter(Boolean);
                    setCurrentTemplate({ ...currentTemplate, specialty_tags: tags });
                  }}
                  placeholder="e.g., Neurosurgery, ICU, Cardiology"
                  className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            {/* Fields */}
            <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-gray-900">Fields</h2>
                <button
                  onClick={handleAddField}
                  className="flex items-center gap-2 px-3 py-1 bg-green-50 text-green-600 rounded hover:bg-green-100 font-medium text-sm transition-colors"
                >
                  <Plus size={16} />
                  Add Field
                </button>
              </div>

              {currentTemplate?.fields?.length === 0 ? (
                <p className="text-gray-500 text-sm py-4">Add fields to build your template.</p>
              ) : (
                <div className="space-y-3">
                  {currentTemplate?.fields?.map((field, idx) => (
                    <div key={field.field_id} className="border border-gray-200 rounded-lg p-4 space-y-3 bg-gray-50">
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-medium text-gray-600 mb-1">Field Label *</label>
                          <input
                            type="text"
                            value={field.label}
                            onChange={(e) => handleUpdateField(idx, { label: e.target.value })}
                            placeholder="e.g., Motor Response"
                            className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-gray-600 mb-1">Type *</label>
                          <select
                            value={field.type}
                            onChange={(e) => handleUpdateField(idx, { type: e.target.value })}
                            className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                          >
                            <option value="text">Text</option>
                            <option value="number">Number</option>
                            <option value="textarea">Text Area</option>
                            <option value="select">Dropdown</option>
                            <option value="multiselect">Multi-Select</option>
                            <option value="boolean">Checkbox</option>
                          </select>
                        </div>
                      </div>

                      {(field.type === 'select' || field.type === 'multiselect') && (
                        <div>
                          <label className="block text-xs font-medium text-gray-600 mb-1">
                            Options (comma-separated) *
                          </label>
                          <input
                            type="text"
                            value={field.options?.join(', ') || ''}
                            onChange={(e) => {
                              const opts = e.target.value.split(',').map(o => o.trim()).filter(Boolean);
                              handleUpdateField(idx, { options: opts });
                            }}
                            placeholder="Option 1, Option 2, Option 3"
                            className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                          />
                        </div>
                      )}

                      <div className="grid grid-cols-2 gap-3">
                        {field.type === 'number' && (
                          <>
                            <div>
                              <label className="block text-xs font-medium text-gray-600 mb-1">Min Value</label>
                              <input
                                type="number"
                                value={field.min_val ?? ''}
                                onChange={(e) => handleUpdateField(idx, { min_val: e.target.value ? parseFloat(e.target.value) : null })}
                                placeholder="Min"
                                className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                              />
                            </div>
                            <div>
                              <label className="block text-xs font-medium text-gray-600 mb-1">Max Value</label>
                              <input
                                type="number"
                                value={field.max_val ?? ''}
                                onChange={(e) => handleUpdateField(idx, { max_val: e.target.value ? parseFloat(e.target.value) : null })}
                                placeholder="Max"
                                className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                              />
                            </div>
                          </>
                        )}
                        {field.type === 'number' && (
                          <div>
                            <label className="block text-xs font-medium text-gray-600 mb-1">Unit</label>
                            <input
                              type="text"
                              value={field.unit || ''}
                              onChange={(e) => handleUpdateField(idx, { unit: e.target.value })}
                              placeholder="e.g., mmHg"
                              className="w-full px-2 py-1 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                            />
                          </div>
                        )}
                      </div>

                      <div className="flex items-center">
                        <input
                          type="checkbox"
                          checked={field.required}
                          onChange={(e) => handleUpdateField(idx, { required: e.target.checked })}
                          className="w-4 h-4 border-gray-300 rounded"
                        />
                        <label className="ml-2 text-sm text-gray-700">Required field</label>
                      </div>

                      <button
                        onClick={() => handleRemoveField(idx)}
                        className="flex items-center gap-2 px-3 py-1 text-red-600 hover:bg-red-50 rounded font-medium text-sm transition-colors"
                      >
                        <Trash size={16} />
                        Remove
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Preview/Actions Sidebar */}
          <div className="space-y-4">
            <div className="bg-white border border-gray-200 rounded-lg p-6 space-y-4 sticky top-6">
              <div className="flex gap-2">
                <button
                  onClick={() => setPreviewMode(!previewMode)}
                  className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 font-medium transition-colors"
                >
                  <Eye size={16} />
                  {previewMode ? 'Edit' : 'Preview'}
                </button>
                <button
                  onClick={handleSave}
                  disabled={loading}
                  className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 font-medium transition-colors"
                >
                  <Save size={16} />
                  Save
                </button>
              </div>

              {previewMode && (
                <div className="border-t pt-4">
                  <p className="text-xs font-medium text-gray-500 mb-3">PREVIEW</p>
                  <div className="max-h-[600px] overflow-y-auto">
                    {currentTemplate?.fields?.length > 0 ? (
                      <div className="border border-gray-300 rounded-lg p-4 bg-gray-50 text-xs">
                        <p className="font-semibold text-gray-900 mb-3">{currentTemplate.name}</p>
                        <div className="space-y-3">
                          {currentTemplate.fields.map(f => (
                            <div key={f.field_id} className="text-xs text-gray-600">
                              <div className="font-medium">{f.label}</div>
                              <div className="text-gray-500">[{f.type}{f.required ? ', required' : ''}]</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <p className="text-gray-500 text-sm">Add fields to see preview</p>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    );
  }

  return null;
}