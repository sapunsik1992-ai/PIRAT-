import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";

export const size = {
  width: 64,
  height: 64,
};

export const contentType = "image/png";

export default async function Icon() {
  const logo = await readFile(
    join(process.cwd(), "public", "assets", "pirat-logo.jpg"),
  );
  const logoSource = `data:image/jpeg;base64,${logo.toString("base64")}`;

  return new ImageResponse(
    (
      <div
        style={{
          display: "flex",
          width: "100%",
          height: "100%",
          padding: 4,
          borderRadius: 16,
          background: "linear-gradient(145deg, #22d3ee, #164e8a 48%, #080f20)",
          boxShadow: "0 0 18px rgba(34, 211, 238, 0.45)",
        }}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={logoSource}
          alt="Pirat"
          style={{
            width: "100%",
            height: "100%",
            borderRadius: 13,
            objectFit: "cover",
            objectPosition: "center",
          }}
        />
      </div>
    ),
    size,
  );
}