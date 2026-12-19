import { BrowserQRCodeReader } from "@zxing/browser";
import type { IScannerControls } from "@zxing/browser";
import { useEffect, useRef, useState } from "react";

interface MissionBatchScannerProps {
  onDecoded: (value: string) => void;
  onCancel: () => void;
}

export function MissionBatchScanner({ onDecoded, onCancel }: MissionBatchScannerProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const controlsRef = useRef<IScannerControls | null>(null);
  const onDecodedRef = useRef(onDecoded);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    onDecodedRef.current = onDecoded;
  }, [onDecoded]);

  useEffect(() => {
    let disposed = false;
    let scanned = false;
    const reader = new BrowserQRCodeReader();
    reader.decodeFromVideoDevice(undefined, videoRef.current ?? undefined, (result, _scanError, controls) => {
      if (!result || scanned) return;
      scanned = true;
      controls.stop();
      onDecodedRef.current(result.getText());
    }).then((controls) => {
      if (disposed || scanned) controls.stop();
      else controlsRef.current = controls;
    }).catch((cause: unknown) => {
      if (!disposed) setError(cause instanceof Error ? cause.message : "The camera could not be opened.");
    });
    return () => {
      disposed = true;
      controlsRef.current?.stop();
      controlsRef.current = null;
    };
  }, []);

  return (
    <div className="mission-qr-scanner">
      <video aria-label="Camera preview for scanning a mission batch QR label" autoPlay muted playsInline ref={videoRef} />
      <p>Point the camera at a VAAYA batch QR. The scan runs in this browser; video is not uploaded.</p>
      {error && <p className="service-message service-message--error" role="alert">{error} You can enter the printed label code below.</p>}
      <button className="button button--quiet" onClick={onCancel} type="button">Close camera</button>
    </div>
  );
}
