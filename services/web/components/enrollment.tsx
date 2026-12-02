"use client";
import { useEffect, useRef, useState } from "react";
import { Camera, Check } from "lucide-react";
import { api, type Employee } from "../lib/api";
import { Modal, Notice } from "./workspace-ui";

const poses = ["front", "left", "right", "up", "down"];
const directions = [
  "Look straight ahead",
  "Turn slightly left",
  "Turn slightly right",
  "Tilt your chin up",
  "Tilt your chin down",
];

export function Enrollment({
  employee,
  close,
  changed,
}: {
  employee?: Employee;
  close: () => void;
  changed: () => void;
}) {
  const [done, setDone] = useState(employee?.poses ?? []);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [stream, setStream] = useState<MediaStream>();
  const video = useRef<HTMLVideoElement>(null);
  const mounted = useRef(true);
  const activeStream = useRef<MediaStream | undefined>(undefined);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      activeStream.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);
  useEffect(() => {
    if (video.current && stream) video.current.srcObject = stream;
  }, [stream]);
  const step = poses.findIndex((p) => !done.includes(p));
  const complete = !!employee && step < 0;
  useEffect(() => {
    if (complete)
      activeStream.current?.getTracks().forEach((track) => track.stop());
  }, [complete]);
  async function camera() {
    setError("");
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 } },
        audio: false,
      });
      if (!mounted.current) {
        media.getTracks().forEach((track) => track.stop());
        return;
      }
      activeStream.current = media;
      setStream(media);
    } catch {
      setError("Camera unavailable. Allow camera access or upload a photo.");
    }
  }
  async function send(photo: Blob) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      if (photo.size > 4194304)
        throw new Error("Choose a JPEG or PNG under 4 MB.");
      if (employee) {
        const result = await api<{ quality: number; pose: string }>(
          `employees/${employee.id}/enroll/${poses[step]}`,
          { method: "POST", body: photo },
        );
        setDone([...done, result.pose]);
        setMessage(
          "Capture accepted · Quality " +
            Math.round(result.quality * 100) +
            "%",
        );
        changed();
      } else {
        const result = await api<{ name: string; similarity: number }>(
          "employees/identify",
          { method: "POST", body: photo },
        );
        setMessage(
          result.name + " · Similarity " + result.similarity.toFixed(2),
        );
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Capture failed.");
    } finally {
      setBusy(false);
    }
  }
  function capture() {
    const v = video.current;
    if (!v?.videoWidth) {
      setError("Wait until the preview is ready.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth;
    canvas.height = v.videoHeight;
    canvas.getContext("2d")?.drawImage(v, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (blob) void send(blob);
      },
      "image/jpeg",
      0.88,
    );
  }
  return (
    <Modal
      title={employee ? "Enroll " + employee.name : "Who is this?"}
      close={close}
    >
      {employee && (
        <>
          <div className="steps" aria-label={done.length + " of 5 captures"}>
            {poses.map((p) => (
              <span key={p} className={done.includes(p) ? "done" : ""}>
                {done.includes(p) && <Check size={14} />} {p}
              </span>
            ))}
          </div>
          <h3>{complete ? "Enrollment complete" : directions[step]}</h3>
        </>
      )}
      {!complete && (
        <div className="stack">
          {stream && (
            <video
              ref={video}
              autoPlay
              muted
              playsInline
              className="capture-video"
            />
          )}
          {employee && (
            <button
              className="action quiet"
              disabled={busy}
              onClick={stream ? capture : camera}
            >
              <Camera size={16} />
              {stream ? "Capture photo" : "Use camera"}
            </button>
          )}
          <label className="field">
            Upload a JPEG or PNG
            <input
              type="file"
              accept="image/jpeg,image/png"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void send(file);
              }}
            />
          </label>
        </div>
      )}
      {busy && <Notice>Checking image…</Notice>}
      {message && <Notice>{message}</Notice>}
      {error && <Notice error>{error}</Notice>}
    </Modal>
  );
}
