import React, { useState, useEffect } from 'react';
import { api } from '../lib/api';
import { CheckCircle, Warning, Spinner } from '@phosphor-icons/react';

/**
 * DynamicFormRenderer — Renders a clinical form/metric from an ehr_templates definition.
 * 
 * Props:
 *  - templateId: ID of the template to render
 *  - patientId: Patient for whom the record is being created
 *  - onSubmit: Optional callback after successful submission
 *  - className: Optional CSS class for styling
 */
const DynamicFormRenderer = ({ templateId, patientId, onSubmit, className = "" }) => {
  const [template, setTemplate] = useState(null);
  const [formData, setFormData] = useState({});
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  useEffect(() => {
    if (templateId && patientId) {
      fetchTemplate();
    }
  }, [templateId, patientId]);

  const fetchTemplate = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await api.get(`/dynamic/templates/${templateId}`);
      const tpl = response.data;
      setTemplate(tpl);
      
      // Initialize form data with empty values based on field_id keys
      const initialData = {};
      tpl.fields.forEach(field => {
        if (field.type === 'boolean') {
          initialData[field.field_id] = false;
        } else if (field.type === 'multiselect') {
          initialData[field.field_id] = [];
        } else {
          initialData[field.field_id] = '';
        }
      });
      setFormData(initialData);
    } catch (err) {
      const msg = err?.response?.data?.detail || err?.message || 'Failed to load template';
      setError(msg);
      console.error('Error fetching template:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleInputChange = (fieldId, value) => {
    setFormData(prev => ({
      ...prev,
      [fieldId]: value,
    }));
  };

  const validateForm = () => {
    const errors = [];
    template?.fields?.forEach(field => {
      if (!field.required) return;

      const val = formData[field.field_id];
      const isEmpty =
        val === undefined ||
        val === null ||
        (typeof val === 'string' && val.trim() === '') ||
        (Array.isArray(val) && val.length === 0);

      if (isEmpty) {
        errors.push(`${field.label} is required`);
      }
    });
    return errors;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    // Client-side validation
    const errors = validateForm();
    if (errors.length > 0) {
      setError(errors.join('; '));
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccess(null);

    try {
      const record = {
        template_id: templateId,
        patient_id: patientId,
        data: formData,
      };
      
      const response = await api.post('/dynamic/records', record);
      setSuccess('Record saved successfully');
      
      // Reset form
      const resetData = {};
      template.fields.forEach(field => {
        if (field.type === 'boolean') {
          resetData[field.field_id] = false;
        } else if (field.type === 'multiselect') {
          resetData[field.field_id] = [];
        } else {
          resetData[field.field_id] = '';
        }
      });
      setFormData(resetData);
      
      // Call parent callback
      if (onSubmit) {
        onSubmit(response.data);
      }
      
      // Clear success message after 3 seconds
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      const msg = err?.response?.data?.detail || err?.message || 'Failed to save record';
      setError(msg);
      console.error('Error submitting record:', err);
    } finally {
      setSubmitting(false);
    }
  };

  const renderField = (field) => {
    const value = field.type === 'boolean'
      ? Boolean(formData[field.field_id])
      : formData[field.field_id] ?? '';
    const fieldKey = `field_${field.field_id}`;

    switch (field.type) {
      case 'text':
        return (
          <div key={fieldKey} className="space-y-2">
            <label htmlFor={fieldKey} className="block text-sm font-medium text-gray-700">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <input
              id={fieldKey}
              type="text"
              value={value}
              onChange={(e) => handleInputChange(field.field_id, e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
              placeholder={field.label}
              disabled={submitting}
            />
          </div>
        );

      case 'number':
        return (
          <div key={fieldKey} className="space-y-2">
            <label htmlFor={fieldKey} className="block text-sm font-medium text-gray-700">
              {field.label}
              {field.unit && <span className="text-gray-500 ml-1">({field.unit})</span>}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <input
              id={fieldKey}
              type="number"
              value={value}
              onChange={(e) => handleInputChange(field.field_id, e.target.value)}
              min={field.min_val}
              max={field.max_val}
              className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
              placeholder={field.label}
              disabled={submitting}
            />
          </div>
        );

      case 'textarea':
        return (
          <div key={fieldKey} className="space-y-2">
            <label htmlFor={fieldKey} className="block text-sm font-medium text-gray-700">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <textarea
              id={fieldKey}
              value={value}
              onChange={(e) => handleInputChange(field.field_id, e.target.value)}
              rows={4}
              className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
              placeholder={field.label}
              disabled={submitting}
            />
          </div>
        );

      case 'select':
        return (
          <div key={fieldKey} className="space-y-2">
            <label htmlFor={fieldKey} className="block text-sm font-medium text-gray-700">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <select
              id={fieldKey}
              value={value}
              onChange={(e) => handleInputChange(field.field_id, e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-blue-500 focus:border-blue-500"
              disabled={submitting}
            >
              <option value="">— Select —</option>
              {field.options?.map(opt => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
          </div>
        );

      case 'multiselect':
        const multiValue = Array.isArray(value) ? value : [];
        return (
          <div key={fieldKey} className="space-y-2">
            <label className="block text-sm font-medium text-gray-700">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <div className="space-y-2">
              {field.options?.map(opt => (
                <label key={opt} className="flex items-center">
                  <input
                    type="checkbox"
                    checked={multiValue.includes(opt)}
                    onChange={(e) => {
                      const newVal = e.target.checked
                        ? [...multiValue, opt]
                        : multiValue.filter(x => x !== opt);
                      handleInputChange(field.field_id, newVal);
                    }}
                    className="w-4 h-4 border-gray-300 rounded"
                    disabled={submitting}
                  />
                  <span className="ml-2 text-sm text-gray-700">{opt}</span>
                </label>
              ))}
            </div>
          </div>
        );

      case 'boolean':
        return (
          <div key={fieldKey} className="flex items-center">
            <input
              id={fieldKey}
              type="checkbox"
              checked={Boolean(value)}
              onChange={(e) => handleInputChange(field.field_id, e.target.checked)}
              className="w-4 h-4 border-gray-300 rounded"
              disabled={submitting}
            />
            <label htmlFor={fieldKey} className="ml-2 text-sm font-medium text-gray-700">
              {field.label}
            </label>
          </div>
        );

      default:
        return null;
    }
  };

  if (loading) {
    return (
      <div className={`flex items-center justify-center p-8 ${className}`}>
        <Spinner size={24} className="animate-spin text-blue-500 mr-2" />
        <span className="text-gray-600">Loading template...</span>
      </div>
    );
  }

  if (!template) {
    return (
      <div className={`p-4 bg-red-50 border border-red-200 rounded-md ${className}`}>
        <div className="flex items-center gap-2 text-red-700">
          <Warning size={20} />
          <span>Template not found.</span>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className={`bg-white rounded-lg border border-gray-200 shadow-sm p-6 space-y-6 ${className}`}>
      {/* Header */}
      <div className="border-b pb-4">
        <h2 className="text-lg font-semibold text-gray-900">{template.name}</h2>
        {template.specialty_tags?.length > 0 && (
          <div className="flex gap-2 mt-2">
            {template.specialty_tags.map(tag => (
              <span key={tag} className="inline-flex items-center px-2 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-700">
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Error Alert */}
      {error && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-md">
          <div className="flex items-center gap-2 text-red-700">
            <Warning size={20} />
            <span className="text-sm">{error}</span>
          </div>
        </div>
      )}

      {/* Success Alert */}
      {success && (
        <div className="p-4 bg-green-50 border border-green-200 rounded-md">
          <div className="flex items-center gap-2 text-green-700">
            <CheckCircle size={20} weight="fill" />
            <span className="text-sm">{success}</span>
          </div>
        </div>
      )}

      {/* Fields Grid */}
      <div className="grid grid-cols-1 gap-6">
        {template.fields?.map(renderField)}
      </div>

      {/* Submit Button */}
      <div className="flex gap-3 pt-4 border-t">
        <button
          type="submit"
          disabled={submitting || loading}
          className="flex-1 px-4 py-2 bg-blue-600 text-white font-medium rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center justify-center gap-2"
        >
          {submitting ? (
            <>
              <Spinner size={16} className="animate-spin" />
              Saving...
            </>
          ) : (
            'Save Record'
          )}
        </button>
        <button
          type="reset"
          disabled={submitting}
          className="px-4 py-2 bg-gray-100 text-gray-700 font-medium rounded-md hover:bg-gray-200 disabled:opacity-50 transition-colors"
        >
          Clear
        </button>
      </div>
    </form>
  );
};

export default DynamicFormRenderer;