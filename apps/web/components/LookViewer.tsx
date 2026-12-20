"use client";

import type { ExportVersion } from "@tnc/shared";
import { ModelViewer3D } from "@/components/ModelViewer3D";

/**
 * TNC-40: 3D preview of an exported look, with AR and VR. Signed export URLs expire, so the parent
 * passes the newest ready export and nothing is cached here.
 */
export function LookViewer({ exp, name }: { exp: ExportVersion; name: string }) {
  if (!exp.glbUrl) return null;
  return <ModelViewer3D src={exp.glbUrl} iosSrc={exp.usdzUrl} alt={`3D model of ${name}`} testId="look-viewer" />;
}
