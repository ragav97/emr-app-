import React from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import "@/App.css";
import { AuthProvider, useAuth } from "./lib/AuthContext";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Overview from "./pages/Overview";
import { Wards, WardDetail, PatientList } from "./pages/Wards";
import PatientDetail from "./pages/PatientDetail";
import PatientRegistration from "./pages/PatientRegistration";
import VoiceParser from "./pages/VoiceParser";
import HandoverBoard from "./pages/Handover";
import ChatConsole from "./pages/Chat";
import OfflineSync from "./pages/OfflineSync";
import AuditTrail from "./pages/AuditTrail";
import Abbreviations from "./pages/Abbreviations";
import WhatsAppConfig from "./pages/WhatsAppConfig";
import EscalationRules from "./pages/EscalationRules";
import SessionContext from "./pages/SessionContext";
import OpdCaseSheet from "./pages/OpdCaseSheet";
import PatientProfileMasterV2 from "./components/patientMaster/v2";
import PharmacistDashboard from "./pages/PharmacistDashboard";

function Protected({ children, adminOnly = false }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: "var(--bg)" }}>
      <div style={{ fontFamily: "Instrument Serif", fontSize: 28 }}>NeuroAlert</div>
    </div>
  );
  if (!user) return <Navigate to="/login" state={{ from: loc }} replace />;
  if (adminOnly && user.role !== "admin") return <Navigate to="/" replace />;
  return <Layout>{children}</Layout>;
}

function RequireRole({ children, allowedRoles = [] }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: "var(--bg)" }}>
      <div style={{ fontFamily: "Instrument Serif", fontSize: 28 }}>NeuroAlert</div>
    </div>
  );
  if (!user) return <Navigate to="/login" state={{ from: loc }} replace />;
  if (!allowedRoles.includes(user.role)) return <Navigate to="/" replace />;
  return <Layout>{children}</Layout>;
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/" element={<Protected><Overview /></Protected>} />
          <Route path="/wards" element={<Protected><Wards /></Protected>} />
          <Route path="/wards/:ward_id" element={<Protected><WardDetail /></Protected>} />
          <Route path="/patients" element={<Protected><PatientList /></Protected>} />
          <Route path="/patients/register" element={<Protected><PatientRegistration /></Protected>} />
          <Route path="/patients/:id" element={<Protected><PatientProfileMasterV2 /></Protected>} />
          <Route path="/patients/:id/master" element={<Navigate to=".." relative="path" replace />} />
          <Route path="/patients/:id/legacy" element={<Protected><PatientDetail /></Protected>} />
          <Route path="/voice" element={<Protected><VoiceParser /></Protected>} />
          <Route path="/handover" element={<Protected><HandoverBoard /></Protected>} />
          <Route path="/chat" element={<Protected><ChatConsole /></Protected>} />
          <Route path="/offline" element={<Protected><OfflineSync /></Protected>} />
          <Route path="/audit" element={<Protected adminOnly><AuditTrail /></Protected>} />
          <Route path="/admin/abbreviations" element={<Protected adminOnly><Abbreviations /></Protected>} />
          <Route path="/admin/whatsapp" element={<Protected adminOnly><WhatsAppConfig /></Protected>} />
          <Route path="/escalation" element={<Protected><EscalationRules /></Protected>} />
          <Route path="/session" element={<Protected><SessionContext /></Protected>} />
          <Route path="/opd" element={<Protected><OpdCaseSheet /></Protected>} />
          <Route path="/opd/:patient_id" element={<Protected><OpdCaseSheet /></Protected>} />
          <Route path="/pharmacy" element={<RequireRole allowedRoles={["admin","pharmacist"]}><PharmacistDashboard /></RequireRole>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
