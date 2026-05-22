/**
 * face-api.js wrapper: lazy-loads models from local /face-models with CDN fallback,
 * extracts a 128-d face descriptor from a <video> element.
 *
 * Priority:
 *   1. same-origin /face-models (ships with the app — air-gapped safe)
 *   2. GitHub Pages CDN fallback (for dev or when same-origin blocks)
 */
import * as faceapi from "face-api.js";

const LOCAL_URL = "/face-models";
const CDN_URL = "https://justadudewhohacks.github.io/face-api.js/models";

let modelsPromise = null;
export function loadFaceModels() {
  if (!modelsPromise) {
    modelsPromise = (async () => {
      for (const base of [LOCAL_URL, CDN_URL]) {
        try {
          await Promise.all([
            faceapi.nets.tinyFaceDetector.loadFromUri(base),
            faceapi.nets.faceLandmark68Net.loadFromUri(base),
            faceapi.nets.faceRecognitionNet.loadFromUri(base),
          ]);
          // eslint-disable-next-line no-console
          console.info(`[face-api] models loaded from ${base}`);
          return base;
        } catch (err) {
          // eslint-disable-next-line no-console
          console.warn(`[face-api] load failed from ${base}:`, err?.message || err);
        }
      }
      throw new Error("face-api models could not be loaded from any source");
    })();
  }
  return modelsPromise;
}

export async function extractDescriptor(videoEl, { maxAttempts = 8 } = {}) {
  if (!videoEl) return null;
  await loadFaceModels();
  const opts = new faceapi.TinyFaceDetectorOptions({ inputSize: 320, scoreThreshold: 0.5 });
  for (let i = 0; i < maxAttempts; i++) {
    // eslint-disable-next-line no-await-in-loop
    const detection = await faceapi
      .detectSingleFace(videoEl, opts)
      .withFaceLandmarks()
      .withFaceDescriptor();
    if (detection?.descriptor) {
      return Array.from(detection.descriptor); // 128-d Float32Array → plain JSON array
    }
    // eslint-disable-next-line no-await-in-loop
    await new Promise((r) => setTimeout(r, 220));
  }
  return null;
}

export function descriptorStats(desc) {
  if (!desc?.length) return null;
  return { dim: desc.length, norm: Math.sqrt(desc.reduce((s, v) => s + v * v, 0)).toFixed(3) };
}
