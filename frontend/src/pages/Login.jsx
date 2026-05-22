import React, { useState, useEffect, useRef } from "react";
import { useNavigate, Navigate } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";
import { formatApiError } from "../lib/api";
import { extractDescriptor, loadFaceModels, descriptorStats } from "../lib/faceApi";
import { motion } from "framer-motion";
import { FirstAidKit, MapPin, Camera, CheckCircle, Warning, Fingerprint, IdentificationCard } from "@phosphor-icons/react";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@neuroalert.in");
  const [password, setPassword] = useState("Admin@NeuroAlert2026");
  const [aadhaar, setAadhaar] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [coords, setCoords] = useState(null);
  const [gpsStatus, setGpsStatus] = useState("idle");
  const [faceStep, setFaceStep] = useState(false);
  const [faceModelStatus, setFaceModelStatus] = useState("idle"); // idle|loading|ready|error
  const [lastDescriptor, setLastDescriptor] = useState(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);

  useEffect(() => {
    if (navigator.geolocation) {
      setGpsStatus("requesting");
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setCoords({ lat: pos.coords.latitude, lng: pos.coords.longitude });
          setGpsStatus("granted");
        },
        () => setGpsStatus("denied"),
        { timeout: 8000, maximumAge: 300000 }
      );
    } else {
      setGpsStatus("unsupported");
    }
  }, []);

  const openCamera = async () => {
    try {
      setFaceStep(true);
      setFaceModelStatus("loading");
      loadFaceModels().then(() => setFaceModelStatus("ready")).catch(() => setFaceModelStatus("error"));
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
      streamRef.current = stream;
      if (videoRef.current) { videoRef.current.srcObject = stream; }
    } catch (e) {
      setErr("Camera access denied. You can still login with password.");
      setFaceStep(false);
    }
  };

  const closeCamera = () => {
    if (streamRef.current) { streamRef.current.getTracks().forEach((t) => t.stop()); streamRef.current = null; }
    setFaceStep(false);
  };

  // face-api.js 128-d descriptor. Falls back to null if no face detected — backend
  // will simply skip face verification when descriptor is missing for an enrolled user.
  const captureDescriptor = async () => {
    if (!videoRef.current) return null;
    try {
      const d = await extractDescriptor(videoRef.current);
      setLastDescriptor(d);
      return d;
    } catch (e) {
      setLastDescriptor(null);
      return null;
    }
  };

  const submit = async (useFace) => {
    setErr("");
    setBusy(true);
    try {
      let face_descriptor = null;
      if (useFace) {
        face_descriptor = await captureDescriptor();
        if (!face_descriptor) {
          setErr("No face detected. Center your face in the frame and try again.");
          setBusy(false);
          return;
        }
      }
      await login({ email, password, lat: coords?.lat, lng: coords?.lng,
                    face_descriptor, aadhaar_last4: aadhaar || undefined,
                    device: navigator.userAgent });
      closeCamera();
      navigate("/");
    } catch (e) {
      setErr(formatApiError(e?.response?.data?.detail) || "Login failed");
    } finally {
      setBusy(false);
    }
  };

  if (user) return <Navigate to="/" replace />;

  return (
    <div className="min-h-screen flex flex-col md:flex-row paper-bg">
      {/* Left visual */}
      <div
        className="hidden md:flex md:w-5/12 relative overflow-hidden"
        style={{
          background: `linear-gradient(135deg, #0B3B40 0%, #0F4A52 60%, #1A6B73 100%)`,
        }}
      >
        <div
          className="absolute inset-0 opacity-20 mix-blend-overlay"
          style={{
            backgroundImage:
              "url(https://images.unsplash.com/photo-1601662528567-526cd06f6582?crop=entropy&cs=srgb&fm=jpg&q=70)",
            backgroundSize: "cover",
          }}
        />
        <div className="relative z-10 flex flex-col justify-between p-12 text-white w-full">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-md bg-white/10 backdrop-blur flex items-center justify-center">
              <FirstAidKit weight="fill" size={24} />
            </div>
            <div>
              <div style={{ fontFamily: "Instrument Serif", fontSize: 28, lineHeight: 1 }}>NeuroAlert</div>
              <div className="text-[10px] tracking-[0.25em] uppercase opacity-70">Neurology · Ward Ops</div>
            </div>
          </div>

          <div>
            <h1 style={{ fontFamily: "Instrument Serif", fontSize: "56px", lineHeight: 1.05 }}>
              Calm under<br /> pressure.<br />
              <span style={{ fontStyle: "italic", color: "#9CCBD0" }}>Signed, stamped,<br /> audit-ready.</span>
            </h1>
            <p className="mt-6 text-white/75 max-w-md text-[15px] leading-relaxed">
              A ward tool designed for the moment before handover, inside the ICU, past midnight —
              where every tap is a commitment and every record is inspectable.
            </p>
          </div>

          <div className="flex gap-6 text-xs uppercase tracking-[0.2em] text-white/60">
            <span>Voice → Structured</span>
            <span>AES-GCM</span>
            <span>Chain-Audited</span>
          </div>
        </div>
      </div>

      {/* Right form */}
      <div className="flex-1 flex items-center justify-center p-6 md:p-12">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: "easeOut" }}
          className="w-full max-w-md"
        >
          <div className="md:hidden flex items-center gap-2 mb-8">
            <div className="w-10 h-10 rounded-md flex items-center justify-center" style={{ background: "var(--primary)", color: "var(--inverse)" }}>
              <FirstAidKit weight="fill" size={20} />
            </div>
            <div style={{ fontFamily: "Instrument Serif", fontSize: 26 }}>NeuroAlert</div>
          </div>

          <h2 style={{ fontFamily: "Instrument Serif", fontSize: "40px", lineHeight: 1.1 }} className="mb-2">
            Secure clinical<br /> sign-in.
          </h2>
          <p className="text-sm mb-8" style={{ color: "var(--ink-2)" }}>
            Password + optional face biometric. Location validated against hospital geofence.
          </p>

          <div className="space-y-4">
            <div>
              <label className="label-micro block mb-1.5">Hospital Email</label>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                     className="input-field" data-testid="login-email" placeholder="dr.mehta@neuroalert.in" />
            </div>
            <div>
              <label className="label-micro block mb-1.5">Password</label>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                     className="input-field" data-testid="login-password" />
            </div>

            {/* GPS status */}
            <div className="flex items-center justify-between px-3 py-2 rounded-md text-xs" style={{ background: "var(--surface)" }}>
              <div className="flex items-center gap-2">
                <MapPin size={14} weight={gpsStatus === "granted" ? "fill" : "regular"}
                        color={gpsStatus === "granted" ? "var(--safe)" : "var(--ink-3)"} />
                <span>
                  {gpsStatus === "granted" && coords
                    ? <>GPS: <span className="font-mono">{coords.lat.toFixed(4)}, {coords.lng.toFixed(4)}</span></>
                    : gpsStatus === "requesting" ? "Requesting location..."
                    : gpsStatus === "denied" ? "Location denied — consultant-only remote access"
                    : "Location unsupported"}
                </span>
              </div>
              {gpsStatus === "granted" && <CheckCircle size={14} weight="fill" color="var(--safe)" />}
            </div>

            {/* Face capture (optional) */}
            {faceStep && (
              <div className="card-flat p-3 text-center" data-testid="face-panel">
                <video ref={videoRef} autoPlay playsInline muted className="w-full max-w-[280px] mx-auto rounded-md bg-black" />
                <div className="text-xs mt-2" style={{ color: "var(--ink-2)" }}>
                  Center your face, keep lighting steady.
                </div>
                <div className="text-[10px] mt-1 flex items-center justify-center gap-2" style={{ color: "var(--ink-3)" }}>
                  {faceModelStatus === "loading" && <span>Loading face-api.js models…</span>}
                  {faceModelStatus === "ready" && (
                    <span className="flex items-center gap-1"><CheckCircle size={10} weight="fill" /> face-api.js 128-d ready</span>
                  )}
                  {faceModelStatus === "error" && <span style={{ color: "var(--danger, #dc3545)" }}>Model load failed — descriptor will be skipped</span>}
                  {lastDescriptor?.length === 128 && (
                    <span className="font-mono">· dim 128 · |x| {descriptorStats(lastDescriptor)?.norm}</span>
                  )}
                </div>
              </div>
            )}

            {/* Aadhaar last-4 (optional second factor) */}
            <div>
              <label className="label-micro block mb-1.5 flex items-center gap-1.5">
                <IdentificationCard size={12} weight="fill" /> Aadhaar last 4 <span className="text-[10px]" style={{ color: "var(--ink-3)" }}>(only if enrolled)</span>
              </label>
              <input
                type="text" inputMode="numeric" pattern="\d{4}" maxLength={4}
                value={aadhaar}
                onChange={(e) => setAadhaar(e.target.value.replace(/\D/g, "").slice(0, 4))}
                className="input-field font-mono" placeholder="XXXX"
                data-testid="login-aadhaar"
              />
            </div>

            {err && (
              <div className="flex items-start gap-2 px-3 py-2 rounded-md text-sm" style={{ background: "rgba(220,38,38,0.08)", color: "var(--critical)" }} data-testid="login-error">
                <Warning size={16} weight="fill" /> <span>{err}</span>
              </div>
            )}

            <div className="flex flex-col sm:flex-row gap-2 pt-2">
              <button onClick={() => submit(faceStep)} disabled={busy}
                      className="btn-primary flex-1 justify-center disabled:opacity-60" data-testid="login-submit">
                {busy ? "Signing in..." : faceStep ? "Capture + Sign In" : "Sign In"}
              </button>
              {!faceStep ? (
                <button onClick={openCamera} className="btn-secondary justify-center" data-testid="login-face-btn">
                  <Camera size={16} /> Face
                </button>
              ) : (
                <button onClick={closeCamera} className="btn-secondary justify-center" data-testid="login-face-cancel">
                  Cancel
                </button>
              )}
            </div>

            <div className="text-xs pt-6 border-t" style={{ color: "var(--ink-3)", borderColor: "var(--border)" }}>
              <div className="label-micro mb-2">Demo accounts</div>
              <div className="space-y-1 font-mono text-[11px]">
                <div>admin@neuroalert.in / Admin@NeuroAlert2026</div>
                <div>dr.mehta@neuroalert.in / Consultant@2026 (consultant)</div>
                <div>nurse.sneha@neuroalert.in / Nurse@2026 (nurse)</div>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
