import { Link } from "react-router";

export function TargetMark({ size = 26 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden="true">
      <circle cx="13" cy="13" r="12.5" fill="#fff" />
      <circle cx="13" cy="13" r="10.5" fill="#1a1a1a" />
      <circle cx="13" cy="13" r="8.3" fill="#1C9BD8" />
      <circle cx="13" cy="13" r="6" fill="#E5322D" />
      <circle cx="13" cy="13" r="3.6" fill="#FFD23F" />
      <circle cx="13" cy="13" r="1.2" fill="#1a1a1a" />
    </svg>
  );
}

export function Brand() {
  return (
    <Link to="/" className="brand">
      <TargetMark />VBF <small>Archery</small>
    </Link>
  );
}
