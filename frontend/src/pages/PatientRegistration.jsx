import React, { useState } from "react";
import { api } from "../lib/api";
import { UserPlus, IdentificationCard, Phone, Drop, ShieldCheck } from "@phosphor-icons/react";

export default function PatientRegistration({ onSuccess }) {
  const [form, setForm] = useState({
    first_name: "", last_name: "", dob: "", gender: "male",
    phone_number: "", email: "", address_line: "", city: "", state: "", pincode: "",
    blood_group: "", abha_number: "", abha_address: "",
    emergency_contact_name: "", emergency_contact_number: ""
  });
  
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [success, setSuccess] = useState(null);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr(""); setSuccess(null);
    try {
      const { data } = await api.post("/patients/register", form);
      setSuccess(`Patient registered successfully! UHID: ${data.uhid}`);
      if (onSuccess) setTimeout(() => onSuccess(data.patient_id), 1500);
      
      setForm({
        first_name: "", last_name: "", dob: "", gender: "male", phone_number: "", email: "", 
        address_line: "", city: "", state: "", pincode: "", blood_group: "", 
        abha_number: "", abha_address: "", emergency_contact_name: "", emergency_contact_number: ""
      });
    } catch (error) {
      setErr(error?.response?.data?.detail || "Failed to register patient.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6 p-4 md:p-6 pb-24">
      <div className="border-b pb-4" style={{ borderColor: "var(--border)" }}>
        <h1 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
          <UserPlus weight="duotone" className="text-[var(--brand)]" />
          Patient Registration
        </h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-3)" }}>
          Register a new patient. ABHA linking is highly recommended for ABDM compliance.
        </p>
      </div>

      {success && (
        <div className="p-4 bg-green-50 text-green-900 border border-green-200 rounded-lg flex items-center gap-2 font-medium">
          <ShieldCheck size={20} className="text-green-600" /> {success}
        </div>
      )}
      
      {err && (
        <div className="p-4 bg-red-50 text-red-900 border border-red-200 rounded-lg text-sm font-medium">
          {err}
        </div>
      )}

      <form onSubmit={submit} className="space-y-8">
        {/* Section 1: Basic Demographics */}
        <section className="card-flat p-6 space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-2)] border-b pb-2">Personal Details</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div><label className="label-micro block mb-1">First Name *</label><input required name="first_name" value={form.first_name} onChange={handleChange} className="input-field" placeholder="e.g. Rahul" /></div>
            <div><label className="label-micro block mb-1">Last Name *</label><input required name="last_name" value={form.last_name} onChange={handleChange} className="input-field" placeholder="e.g. Sharma" /></div>
            <div><label className="label-micro block mb-1">Date of Birth *</label><input required type="date" name="dob" value={form.dob} onChange={handleChange} className="input-field" /></div>
            <div>
              <label className="label-micro block mb-1">Gender *</label>
              <select required name="gender" value={form.gender} onChange={handleChange} className="input-field">
                <option value="male">Male</option><option value="female">Female</option><option value="other">Other</option>
              </select>
            </div>
          </div>
        </section>

        {/* Section 2: ABDM / Government IDs */}
        <section className="card-flat p-6 space-y-4 bg-blue-50/30 border-blue-100">
          <div className="flex items-center gap-2 border-b pb-2" style={{ borderColor: "var(--border)" }}>
            <IdentificationCard size={18} className="text-blue-600" />
            <h3 className="text-sm font-semibold uppercase tracking-wider text-blue-900">ABDM / Government IDs</h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="label-micro block mb-1 text-blue-800">ABHA Number</label>
              <input name="abha_number" value={form.abha_number} onChange={handleChange} className="input-field border-blue-200 focus:ring-blue-500" placeholder="e.g. 91-XXXX-XXXX-XXXX" />
              <p className="text-[10px] mt-1 text-blue-600">14-digit Ayushman Bharat Health Account number</p>
            </div>
            <div>
              <label className="label-micro block mb-1 text-blue-800">ABHA Address</label>
              <input name="abha_address" value={form.abha_address} onChange={handleChange} className="input-field border-blue-200 focus:ring-blue-500" placeholder="e.g. rahulsharma@abdm" />
            </div>
          </div>
        </section>

        {/* Section 3: Contact & Location */}
        <section className="card-flat p-6 space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-2)] border-b pb-2 flex items-center gap-2"><Phone size={16} /> Contact & Address</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="md:col-span-1"><label className="label-micro block mb-1">Mobile Number *</label><input required name="phone_number" value={form.phone_number} onChange={handleChange} className="input-field" placeholder="10-digit number" /></div>
            <div className="md:col-span-2"><label className="label-micro block mb-1">Email Address</label><input type="email" name="email" value={form.email} onChange={handleChange} className="input-field" placeholder="patient@example.com" /></div>
            <div className="md:col-span-3"><label className="label-micro block mb-1">Residential Address</label><input name="address_line" value={form.address_line} onChange={handleChange} className="input-field" placeholder="Street name, flat number..." /></div>
            <div><label className="label-micro block mb-1">City</label><input name="city" value={form.city} onChange={handleChange} className="input-field" /></div>
            <div><label className="label-micro block mb-1">State</label><input name="state" value={form.state} onChange={handleChange} className="input-field" /></div>
            <div><label className="label-micro block mb-1">Pincode</label><input name="pincode" value={form.pincode} onChange={handleChange} className="input-field" /></div>
          </div>
        </section>

        {/* Section 4: Clinical Basics */}
        <section className="card-flat p-6 space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--ink-2)] border-b pb-2 flex items-center gap-2"><Drop size={16} /> Clinical Profile & Emergency</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="label-micro block mb-1">Blood Group</label>
              <select name="blood_group" value={form.blood_group} onChange={handleChange} className="input-field">
                <option value="">Select...</option><option value="A+">A+</option><option value="A-">A-</option><option value="B+">B+</option><option value="B-">B-</option><option value="O+">O+</option><option value="O-">O-</option><option value="AB+">AB+</option><option value="AB-">AB-</option>
              </select>
            </div>
            <div><label className="label-micro block mb-1">Emergency Contact Name</label><input name="emergency_contact_name" value={form.emergency_contact_name} onChange={handleChange} className="input-field" /></div>
            <div><label className="label-micro block mb-1">Emergency Phone</label><input name="emergency_contact_number" value={form.emergency_contact_number} onChange={handleChange} className="input-field" /></div>
          </div>
        </section>

        <div className="flex justify-end gap-3 pt-4 border-t" style={{ borderColor: "var(--border)" }}>
          <button type="button" className="btn-secondary py-2.5 px-6" onClick={() => window.history.back()}>Cancel</button>
          <button type="submit" disabled={busy} className="btn-primary py-2.5 px-8 flex items-center gap-2"><UserPlus size={18} weight="bold" />{busy ? "Registering..." : "Register Patient"}</button>
        </div>
      </form>
    </div>
  );
}
