import { QRCodeSVG } from "qrcode.react";
import { missionBatchQrValue, type MissionBatch } from "../../lib/missions";

interface MissionBatchLabelProps {
  missionId: string;
  batch: MissionBatch;
}

function downloadLabel(batch: MissionBatch, missionId: string) {
  const svg = document.getElementById(`batch-qr-${batch.batch_id}`);
  if (!(svg instanceof SVGSVGElement)) return;
  const file = new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${batch.label_code}-${missionId.slice(0, 8)}.svg`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function MissionBatchLabel({ missionId, batch }: MissionBatchLabelProps) {
  return (
    <article className="mission-batch-label">
      <QRCodeSVG
        bgColor="#ffffff"
        fgColor="#173b34"
        id={`batch-qr-${batch.batch_id}`}
        level="M"
        marginSize={4}
        size={150}
        title={`QR label ${batch.label_code}`}
        value={missionBatchQrValue(missionId, batch.label_code)}
      />
      <strong>{batch.label_code}</strong>
      <span>{batch.material_category.replaceAll("_", " ")} · {batch.status.replaceAll("_", " ")}</span>
      {batch.label && <small>{batch.label}</small>}
      <button className="button button--quiet" onClick={() => downloadLabel(batch, missionId)} type="button">Download printable SVG</button>
    </article>
  );
}
