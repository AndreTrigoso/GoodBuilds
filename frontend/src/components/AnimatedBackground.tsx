import { useEffect, useState } from "react";

interface AnimatedBackgroundProps {
  enabled: boolean;
}

/**
 * Full-screen fixed animated background using `/bg-zed.gif` with dark readability
 * gradient + subtle blur overlay. Cleanly falls back to solid `#0B0F19` if the GIF
 * is disabled or not yet present in `frontend/public/bg-zed.gif`.
 */
export function AnimatedBackground({ enabled }: AnimatedBackgroundProps) {
  const [gifAvailable, setGifAvailable] = useState(false);

  useEffect(() => {
    let active = true;
    const probe = new Image();
    probe.onload = () => {
      if (active) setGifAvailable(true);
    };
    probe.onerror = () => {
      if (active) setGifAvailable(false);
    };
    probe.src = "/bg-zed.gif";
    return () => {
      active = false;
    };
  }, []);

  if (!enabled || !gifAvailable) {
    return (
      <>
        <div
          aria-hidden="true"
          className="pointer-events-none fixed inset-0 -z-10 bg-[#0B0F19]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none fixed inset-x-0 top-0 -z-10 h-72 bg-[radial-gradient(ellipse_at_top,_rgba(6,182,212,0.10),_transparent_65%)]"
        />
      </>
    );
  }

  return (
    <>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-10 bg-cover bg-center bg-no-repeat"
        style={{ backgroundImage: "url('/bg-zed.gif')" }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-10 bg-gradient-to-b from-[#0B0F19]/80 via-[#0B0F19]/88 to-[#0B0F19]/95 backdrop-blur-[2px]"
      />
    </>
  );
}
